package studio.nuevo;

import android.content.ContentProvider;
import android.content.ContentValues;
import android.database.Cursor;
import android.database.MatrixCursor;
import android.net.Uri;
import android.os.ParcelFileDescriptor;
import android.provider.OpenableColumns;

import java.io.File;
import java.io.FileNotFoundException;
import java.util.Locale;

/** Entrega a otras apps, solo lectura, las imágenes preparadas para compartir en la caché privada. */
public final class Archivos extends ContentProvider {
    static final String AUTORIDAD = "studio.nuevo.archivos";
    static final String CARPETA = "compartir";

    static Uri uri(String nombre) {
        return new Uri.Builder().scheme("content").authority(AUTORIDAD).appendPath(nombre).build();
    }

    private File archivo(Uri uri) throws FileNotFoundException {
        String nombre = uri.getLastPathSegment();
        if (nombre == null || nombre.contains("/") || nombre.startsWith(".")) throw new FileNotFoundException();
        File archivo = new File(new File(getContext().getCacheDir(), CARPETA), nombre);
        if (!archivo.isFile()) throw new FileNotFoundException();
        return archivo;
    }

    @Override public boolean onCreate() { return true; }

    @Override public ParcelFileDescriptor openFile(Uri uri, String modo) throws FileNotFoundException {
        if (!"r".equals(modo)) throw new SecurityException("Solo lectura.");
        return ParcelFileDescriptor.open(archivo(uri), ParcelFileDescriptor.MODE_READ_ONLY);
    }

    @Override public Cursor query(Uri uri, String[] columnas, String seleccion, String[] argumentos, String orden) {
        File archivo;
        try {
            archivo = archivo(uri);
        } catch (FileNotFoundException error) {
            return null;
        }
        String[] nombres = columnas == null ? new String[]{OpenableColumns.DISPLAY_NAME, OpenableColumns.SIZE} : columnas;
        MatrixCursor cursor = new MatrixCursor(nombres, 1);
        Object[] fila = new Object[nombres.length];
        for (int i = 0; i < nombres.length; i++) {
            if (OpenableColumns.DISPLAY_NAME.equals(nombres[i])) fila[i] = archivo.getName();
            else if (OpenableColumns.SIZE.equals(nombres[i])) fila[i] = archivo.length();
        }
        cursor.addRow(fila);
        return cursor;
    }

    @Override public String getType(Uri uri) {
        String nombre = String.valueOf(uri.getLastPathSegment()).toLowerCase(Locale.ROOT);
        if (nombre.endsWith(".jpg") || nombre.endsWith(".jpeg")) return "image/jpeg";
        if (nombre.endsWith(".webp")) return "image/webp";
        if (nombre.endsWith(".apk")) return "application/vnd.android.package-archive";
        return "image/png";
    }

    @Override public Uri insert(Uri uri, ContentValues valores) { throw new UnsupportedOperationException(); }

    @Override public int delete(Uri uri, String seleccion, String[] argumentos) { throw new UnsupportedOperationException(); }

    @Override public int update(Uri uri, ContentValues valores, String seleccion, String[] argumentos) {
        throw new UnsupportedOperationException();
    }
}
