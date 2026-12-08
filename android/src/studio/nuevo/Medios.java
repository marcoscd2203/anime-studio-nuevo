package studio.nuevo;

import android.app.WallpaperManager;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.ContentResolver;
import android.content.ContentUris;
import android.content.ContentValues;
import android.content.Context;
import android.content.Intent;
import android.database.Cursor;
import android.net.Uri;
import android.os.Environment;
import android.provider.MediaStore;

import java.io.ByteArrayInputStream;
import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.util.ArrayList;
import java.util.Locale;

/** Guardar en la galería del teléfono, compartir con otras apps y poner como fondo. */
final class Medios {
    static final String CARPETA = Environment.DIRECTORY_PICTURES + "/Kizuna Image Forge";

    static final class Imagen {
        final String nombre;
        final byte[] datos;

        Imagen(String nombre, byte[] datos) {
            this.nombre = nombre.replaceAll("[\\\\/:*?\"<>|]", "_");
            this.datos = datos;
        }

        String tipo() {
            String nombre = this.nombre.toLowerCase(Locale.ROOT);
            if (nombre.endsWith(".jpg") || nombre.endsWith(".jpeg")) return "image/jpeg";
            if (nombre.endsWith(".webp")) return "image/webp";
            return "image/png";
        }
    }

    private Medios() { }

    /** La misma imagen (mismo nombre y mismos bytes) ya guardada en Imágenes › Kizuna Image Forge, o null. */
    static Uri yaGuardada(Context context, Imagen imagen) {
        ContentResolver resolver = context.getContentResolver();
        Uri tabla = MediaStore.Images.Media.getContentUri(MediaStore.VOLUME_EXTERNAL_PRIMARY);
        String[] columnas = {MediaStore.Images.Media._ID, MediaStore.Images.Media.SIZE};
        try (Cursor fila = resolver.query(tabla, columnas, MediaStore.Images.Media.DISPLAY_NAME + "=? AND "
                + MediaStore.Images.Media.RELATIVE_PATH + "=?", new String[]{imagen.nombre, CARPETA + "/"}, null)) {
            while (fila != null && fila.moveToNext()) {
                if (fila.getLong(1) != imagen.datos.length) continue;
                Uri uri = ContentUris.withAppendedId(tabla, fila.getLong(0));
                if (iguales(resolver, uri, imagen.datos)) return uri;
            }
        } catch (RuntimeException ignorada) { }
        return null;
    }

    private static boolean iguales(ContentResolver resolver, Uri uri, byte[] datos) {
        try (InputStream entrada = resolver.openInputStream(uri)) {
            if (entrada == null) return false;
            byte[] bloque = new byte[64 * 1024];
            int hecho = 0;
            for (int leidos; (leidos = entrada.read(bloque)) > 0; hecho += leidos) {
                if (hecho + leidos > datos.length) return false;
                for (int i = 0; i < leidos; i++) if (bloque[i] != datos[hecho + i]) return false;
            }
            return hecho == datos.length;
        } catch (IOException | RuntimeException error) {
            return false;
        }
    }

    /** «Hacer una copia»: el mismo archivo con «-copia» (o «-copia-2», «-copia-3»…) antes de la extensión. */
    static Imagen copia(Context context, Imagen imagen) {
        int punto = imagen.nombre.lastIndexOf('.');
        String base = punto > 0 ? imagen.nombre.substring(0, punto) : imagen.nombre;
        String extension = punto > 0 ? imagen.nombre.substring(punto) : "";
        ContentResolver resolver = context.getContentResolver();
        Uri tabla = MediaStore.Images.Media.getContentUri(MediaStore.VOLUME_EXTERNAL_PRIMARY);
        for (int n = 1; ; n++) {
            String nombre = base + (n == 1 ? "-copia" : "-copia-" + n) + extension;
            try (Cursor fila = resolver.query(tabla, new String[]{MediaStore.Images.Media._ID},
                    MediaStore.Images.Media.DISPLAY_NAME + "=? AND " + MediaStore.Images.Media.RELATIVE_PATH + "=?",
                    new String[]{nombre, CARPETA + "/"}, null)) {
                if (fila == null || !fila.moveToFirst() || n >= 999) return new Imagen(nombre, imagen.datos);
            } catch (RuntimeException ignorada) {
                return new Imagen(nombre, imagen.datos);
            }
        }
    }

    static void borrar(Context context, Uri uri) {
        try { context.getContentResolver().delete(uri, null, null); }
        catch (RuntimeException ignorada) { }
    }

    static Uri guardar(Context context, Imagen imagen) throws IOException {
        ContentResolver resolver = context.getContentResolver();
        ContentValues valores = new ContentValues();
        valores.put(MediaStore.Images.Media.DISPLAY_NAME, imagen.nombre);
        valores.put(MediaStore.Images.Media.MIME_TYPE, imagen.tipo());
        valores.put(MediaStore.Images.Media.RELATIVE_PATH, CARPETA);
        valores.put(MediaStore.Images.Media.IS_PENDING, 1);
        Uri uri = resolver.insert(MediaStore.Images.Media.getContentUri(MediaStore.VOLUME_EXTERNAL_PRIMARY), valores);
        if (uri == null) throw new IOException("Android no permitió guardar la imagen.");
        try (OutputStream salida = resolver.openOutputStream(uri)) {
            if (salida == null) throw new IOException("Android no permitió guardar la imagen.");
            salida.write(imagen.datos);
        } catch (IOException error) {
            resolver.delete(uri, null, null);
            throw error;
        }
        valores.clear();
        valores.put(MediaStore.Images.Media.IS_PENDING, 0);
        resolver.update(uri, valores, null, null);
        return uri;
    }

    /** Pone la imagen en el portapapeles como contenido (content://), lista para pegar en otras apps. */
    static void copiar(Context context, Imagen imagen) throws IOException {
        Uri uri = preparar(context, new Imagen[]{imagen}).get(0);
        ClipboardManager portapapeles = (ClipboardManager) context.getSystemService(Context.CLIPBOARD_SERVICE);
        if (portapapeles == null) throw new IOException("Este teléfono no tiene portapapeles disponible.");
        portapapeles.setPrimaryClip(ClipData.newUri(context.getContentResolver(), imagen.nombre, uri));
    }

    /** Copia las imágenes a la caché privada y arma el selector para compartir con permiso de lectura. */
    static Intent compartir(Context context, Imagen[] imagenes) throws IOException {
        ArrayList<Uri> uris = preparar(context, imagenes);
        String tipo = null;
        for (Imagen imagen : imagenes) tipo = tipo == null || tipo.equals(imagen.tipo()) ? imagen.tipo() : "image/*";
        Intent intent;
        if (uris.size() == 1) {
            intent = new Intent(Intent.ACTION_SEND).putExtra(Intent.EXTRA_STREAM, uris.get(0));
        } else {
            intent = new Intent(Intent.ACTION_SEND_MULTIPLE).putParcelableArrayListExtra(Intent.EXTRA_STREAM, uris);
        }
        intent.setType(tipo);
        ClipData clip = ClipData.newRawUri(imagenes[0].nombre, uris.get(0));
        for (int i = 1; i < uris.size(); i++) clip.addItem(new ClipData.Item(uris.get(i)));
        intent.setClipData(clip);
        intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
        return Intent.createChooser(intent, "Compartir").addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
    }

    /** Escribe las imágenes en la caché privada (borra las anteriores) y devuelve sus content://. */
    private static ArrayList<Uri> preparar(Context context, Imagen[] imagenes) throws IOException {
        File carpeta = new File(context.getCacheDir(), Archivos.CARPETA);
        File[] viejos = carpeta.listFiles();
        if (viejos != null) for (File viejo : viejos) viejo.delete();
        if (!carpeta.isDirectory() && !carpeta.mkdirs()) throw new IOException("No se pudo preparar la imagen.");
        ArrayList<Uri> uris = new ArrayList<>();
        for (Imagen imagen : imagenes) {
            try (FileOutputStream salida = new FileOutputStream(new File(carpeta, imagen.nombre))) {
                salida.write(imagen.datos);
            }
            uris.add(Archivos.uri(imagen.nombre));
        }
        return uris;
    }

    /** destino: «inicio», «bloqueo» o «ambos». */
    static void fondo(Context context, byte[] datos, String destino) throws IOException {
        WallpaperManager manager = WallpaperManager.getInstance(context);
        int pantallas = "inicio".equals(destino) ? WallpaperManager.FLAG_SYSTEM
                : "bloqueo".equals(destino) ? WallpaperManager.FLAG_LOCK
                : WallpaperManager.FLAG_SYSTEM | WallpaperManager.FLAG_LOCK;
        if (!manager.isWallpaperSupported() || !manager.isSetWallpaperAllowed()) {
            throw new IOException("Este teléfono no permite cambiar el fondo desde apps.");
        }
        manager.setStream(new ByteArrayInputStream(datos), null, true, pantallas);
    }
}
