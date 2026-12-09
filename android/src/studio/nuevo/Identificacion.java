package studio.nuevo;

import android.content.Context;
import android.os.Handler;
import android.os.Looper;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;
import java.util.UUID;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/**
 * Identificación de personajes desde fotos, fuera de la pantalla: corre en su propio hilo (no en el de la
 * actividad, que se apaga al cerrar la app) con el servicio de seguimiento en primer plano para que Android no
 * la congele. Todo queda en disco (files/identificacion): pendiente.json con cada foto (id, resultado o error)
 * y las fotos id.jpg. Si Android mata la app igual, al volver se retoma: la PC recuerda cada resultado por id.
 * Los reconocidos van a la cola automática desde acá; lo dudoso queda para preguntar en Entrenar.
 */
final class Identificacion {
    private Identificacion() { }

    private static final ExecutorService hilo = Executors.newSingleThreadExecutor(r -> {
        Thread t = new Thread(r, "identificacion");
        t.setDaemon(true);
        return t;
    });
    private static final Handler principal = new Handler(Looper.getMainLooper());
    private static volatile boolean enCurso;
    private static volatile String avance = "";
    private static volatile int total;

    static boolean enCurso() { return enCurso; }
    static String avance() { return avance; }
    static int total() { return total; }

    // Avance en vivo para Entrenar: fase de la foto en curso (0 leer, 1 envío/recibida, 2 etiquetadores,
    // 3 análisis, 4 galería, 5 internet y Danbooru, 6 lista), las etapas que cuenta la PC (las pide otro hilo
    // cada 1,2 s a /api/entrenar/identificacion?id=) y las del celular, con m:ss desde que empezó la foto.
    static final String[] FASES = {"Foto", "Envío", "Etiquetadores", "Análisis", "Galería", "Internet", "Listo"};
    private static final ExecutorService sondeo = Executors.newSingleThreadExecutor(r -> {
        Thread t = new Thread(r, "identificacion-avance");
        t.setDaemon(true);
        return t;
    });
    private static volatile int fase, fotoActual;
    private static volatile long inicioFoto, inicioTodo;
    private static volatile String idActual = "";
    private static volatile JSONArray pasosPc = new JSONArray();
    private static final List<String> pasosCel = java.util.Collections.synchronizedList(new ArrayList<>());
    private static final StringBuilder registroTodo = new StringBuilder();

    static int fase() { return fase; }
    static int fotoActual() { return fotoActual; }
    static long inicioFoto() { return inicioFoto; }
    static long inicioTodo() { return inicioTodo; }

    static String minutos(long segundos) {
        return (segundos / 60) + ":" + String.format(java.util.Locale.US, "%02d", segundos % 60);
    }

    private static long ahora() { return android.os.SystemClock.elapsedRealtime(); }

    private static void nota(String texto) {
        pasosCel.add(minutos((ahora() - inicioFoto) / 1000) + "  📱 " + texto);
    }

    /** El registro de la foto en curso (celular y PC, en orden), las últimas {@code maximo} líneas. */
    static String registro(int maximo) {
        ArrayList<String> lineas;
        synchronized (pasosCel) { lineas = new ArrayList<>(pasosCel); }
        JSONArray pc = pasosPc;
        for (int k = 0; k < pc.length(); k++) {
            JSONObject p = pc.optJSONObject(k);
            if (p != null) lineas.add(minutos((long) p.optDouble("s")) + "  💻 " + p.optString("texto"));
        }
        StringBuilder t = new StringBuilder();
        for (int k = Math.max(0, lineas.size() - maximo); k < lineas.size(); k++) {
            if (t.length() > 0) t.append('\n');
            t.append(lineas.get(k));
        }
        return t.toString();
    }

    /** Lo que contó la PC de una foto (etapas y fase): avisa a Entrenar solo si hubo algo nuevo. */
    private static void actualizar(Context c, JSONObject r) {
        JSONArray p = r.optJSONArray("pasos");
        boolean nuevo = false;
        if (p != null && p.length() > pasosPc.length()) {
            pasosPc = p;
            avance = p.optJSONObject(p.length() - 1).optString("texto", avance);
            nuevo = true;
        }
        int f = r.optInt("fase", fase);
        if (f > fase) { fase = f; nuevo = true; }
        if (nuevo) avisarCambio(c);
    }

    /** Mientras el pedido de la foto espera, otro hilo pregunta a la PC cada 1,2 s por dónde va. */
    private static void seguir(Context c, String id) {
        sondeo.execute(() -> {
            Conexion conexion = new Conexion(c);
            while (id.equals(idActual)) {
                try {
                    actualizar(c, json(conexion.pedir("/api/entrenar/identificacion?id=" + id, null, null, 4_000_000, 15_000)));
                } catch (IOException | RuntimeException ignorada) { }
                dormir(1200);
            }
        });
    }

    static File carpeta(Context c) {
        File carpeta = new File(c.getApplicationContext().getFilesDir(), "identificacion");
        carpeta.mkdirs();
        return carpeta;
    }

    static byte[] foto(Context c, String id) { return leer(new File(carpeta(c), id + ".jpg")); }

    /** Fotos ya reducidas a JPEG: se guardan y se identifican en fila. */
    static void empezar(Context contexto, List<byte[]> jpegs, int cantidad) {
        Context c = contexto.getApplicationContext();
        synchronized (Identificacion.class) {
            if (enCurso) return;
            enCurso = true;
        }
        borrarTodo(c);
        JSONArray fotos = new JSONArray();
        for (byte[] jpeg : jpegs) {
            String id = UUID.randomUUID().toString().replace("-", "");
            try (FileOutputStream salida = new FileOutputStream(new File(carpeta(c), id + ".jpg"))) {
                salida.write(jpeg);
            } catch (IOException ignorada) { }
            fotos.put(EstudioNativo.obj("id", id));
        }
        JSONObject datos = EstudioNativo.obj("clave", UUID.randomUUID().toString(), "cantidad", cantidad, "fotos", fotos,
                "terminado", false, "encolados", new JSONArray());
        guardar(c, datos);
        correr(c, datos);
    }

    /** Al abrir la app o Entrenar: una identificación cortada (Android cerró la app) sigue donde quedó. */
    static boolean retomar(Context contexto) {
        Context c = contexto.getApplicationContext();
        JSONObject datos = leerDatos(c);
        if (datos == null || datos.optBoolean("terminado")) return false;
        synchronized (Identificacion.class) {
            if (enCurso) return false;
            enCurso = true;
        }
        correr(c, datos);
        return true;
    }

    /** Lo que terminó y todavía no se resolvió (hay que elegir el personaje o mostrarlo), o null. */
    static JSONObject terminada(Context c) {
        if (enCurso) return null;
        JSONObject datos = leerDatos(c.getApplicationContext());
        return datos != null && datos.optBoolean("terminado") ? datos : null;
    }

    /** ¿Hay algo para mostrar en Entrenar? Identificando o un resultado que el usuario todavía no cerró. */
    static boolean pendiente(Context c) {
        return enCurso || leerDatos(c.getApplicationContext()) != null;
    }

    /** Un personaje que se mandó a la cola desde Entrenar: queda anotado para no mandarlo de nuevo al volver. */
    static void encolado(Context contexto, String consulta) {
        Context c = contexto.getApplicationContext();
        JSONObject datos = leerDatos(c);
        if (datos == null || enCurso) return;
        JSONArray encolados = datos.optJSONArray("encolados");
        if (encolados == null) encolados = new JSONArray();
        if (contiene(encolados, consulta)) return;
        encolados.put(consulta);
        try { datos.put("encolados", encolados); } catch (JSONException ignorada) { }
        guardar(c, datos);
    }

    /** El usuario eligió, escribió el nombre, descartó u ocultó el resultado: se borra todo y se quita el aviso. */
    static void resolver(Context c) {
        if (enCurso) return;
        borrarTodo(c.getApplicationContext());
        Avisos.quitar(c, Avisos.ID_IDENTIFICAR);
    }

    private static void correr(Context c, JSONObject datos) {
        JSONArray fotos = datos.optJSONArray("fotos");
        total = fotos == null ? 0 : fotos.length();
        avance = total == 1 ? "Identificando en la PC y en internet a la vez… (15 a 40 s; "
                + "la primera vez la PC baja los etiquetadores, unos 1,2 GB). Podés cerrar la app: te aviso."
                : "Identificando " + total + " fotos en la PC y en internet… Podés cerrar la app: te aviso.";
        inicioTodo = inicioFoto = ahora();
        fotoActual = 0;
        fase = 0;
        pasosPc = new JSONArray();
        pasosCel.clear();
        synchronized (registroTodo) { registroTodo.setLength(0); }
        Seguimiento.identificacion(c);   // primer plano: Android no corta la red ni congela el hilo
        avisarCambio(c);
        hilo.execute(() -> {
            try {
                trabajar(c, datos);
            } catch (RuntimeException error) {
                try { datos.put("terminado", true); } catch (JSONException ignorada) { }
                guardar(c, datos);
            } finally {
                enCurso = false;
                avisarCambio(c);
            }
        });
    }

    private static void trabajar(Context c, JSONObject datos) {
        Conexion conexion = new Conexion(c);
        JSONArray fotos = datos.optJSONArray("fotos");
        for (int i = 0; fotos != null && i < fotos.length(); i++) {
            JSONObject foto = fotos.optJSONObject(i);
            if (foto == null || foto.has("r") || foto.has("error")) continue;
            if (fotos.length() > 1) {
                avance = "Identificando la foto " + (i + 1) + " de " + fotos.length() + " en la PC y en internet… "
                        + "Podés cerrar la app: te aviso.";
                avisarCambio(c);
            }
            String id = foto.optString("id");
            fotoActual = i;
            inicioFoto = ahora();
            fase = 1;
            pasosPc = new JSONArray();
            pasosCel.clear();
            byte[] jpeg = foto(c, id);
            nota(jpeg == null ? "No se pudo leer la foto" : "Enviando la foto a la PC (" + Math.max(1, jpeg.length / 1024) + " KB)…");
            avisarCambio(c);
            idActual = id;
            seguir(c, id);
            try {
                JSONObject r = identificar(c, conexion, id);
                foto.put("r", r);
            } catch (Exception error) {
                String motivo = error.getMessage() == null ? "no se pudo identificar" : error.getMessage();
                nota("✗ " + motivo);
                try { foto.put("error", motivo); }
                catch (JSONException ignorada) { }
            } finally {
                idActual = "";
            }
            // las últimas etapas (el «Listo» de la PC) y el registro de esta foto para «Cómo se identificó»
            try {
                actualizar(c, json(conexion.pedir("/api/entrenar/identificacion?id=" + id, null, null, 4_000_000, 15_000)));
            } catch (IOException | RuntimeException ignorada) { }
            fase = 6;
            synchronized (registroTodo) {
                if (fotos.length() > 1) registroTodo.append(registroTodo.length() > 0 ? "\n" : "")
                        .append("— Foto ").append(i + 1).append(" de ").append(fotos.length()).append(" —");
                registroTodo.append(registroTodo.length() > 0 ? "\n" : "").append(registro(60));
                try {
                    datos.put("registro", registroTodo.toString());
                    datos.put("segundos", (ahora() - inicioTodo) / 1000);
                } catch (JSONException ignorada) { }
            }
            avisarCambio(c);
            guardar(c, datos);
        }
        // Los reconocidos van a la cola ya: no esperan a que se abra la app.
        boolean[] dudas = {false};
        JSONArray encolados = datos.optJSONArray("encolados");
        if (encolados == null) encolados = new JSONArray();
        for (String consulta : reconocidos(fotos, dudas)) {
            if (contiene(encolados, consulta)) continue;
            try {
                byte[] cuerpo = EstudioNativo.obj("consulta", consulta, "cantidad", datos.optInt("cantidad", 40), "retrato", "")
                        .toString().getBytes(StandardCharsets.UTF_8);
                conexion.pedir("/api/entrenar/auto", cuerpo, "application/json; charset=utf-8", 4_000_000, 30_000);
                encolados.put(consulta);
            } catch (IOException error) {
                dudas[0] = true;   // no llegó a la cola: queda para elegirlo a mano
            }
        }
        try {
            datos.put("encolados", encolados);
            datos.put("dudas", dudas[0]);
            datos.put("terminado", true);
        } catch (JSONException ignorada) { }
        guardar(c, datos);
    }

    /** Manda la foto; si la conexión se corta, la PC la sigue y se le pregunta por id hasta que la tenga. */
    private static JSONObject identificar(Context c, Conexion conexion, String id) throws IOException {
        byte[] jpeg = foto(c, id);
        boolean mandada = false;
        for (int intento = 0; intento < 300; intento++) {
            if (!mandada) {
                if (jpeg == null) throw new IOException("no se pudo leer la foto");
                try {
                    mandada = true;
                    return json(conexion.pedir("/api/entrenar/identificar?id=" + id, jpeg, "image/jpeg", 4_000_000, 900_000));
                } catch (Conexion.RespuestaError error) {
                    throw error;   // la PC respondió con un error: no se reintenta
                } catch (IOException cortada) {
                    dormir(4000);
                    continue;
                }
            }
            JSONObject r;
            try {
                r = json(conexion.pedir("/api/entrenar/identificacion?id=" + id, null, null, 4_000_000, 15_000));
            } catch (IOException sinPc) {
                dormir(4000);
                continue;
            }
            actualizar(c, r);
            String estado = r.optString("estado");
            if ("listo".equals(estado) && r.optJSONObject("resultado") != null) return r.optJSONObject("resultado");
            if ("error".equals(estado)) throw new IOException(r.optString("error", "no se pudo identificar"));
            if ("desconocido".equals(estado)) { mandada = false; continue; }   // la PC no la recibió: otra vez
            dormir(4000);
        }
        throw new IOException("la PC no respondió");
    }

    private static JSONObject json(byte[] bytes) throws IOException {
        try { return new JSONObject(new String(bytes, StandardCharsets.UTF_8)); }
        catch (JSONException error) { throw new IOException("respuesta inesperada de la PC"); }
    }

    private static void dormir(long ms) {
        try { Thread.sleep(ms); } catch (InterruptedException e) { Thread.currentThread().interrupt(); }
    }

    /** ¿Lo reconoció seguro? Una foto con un personaje solo vale si la PC está segura; varias fotos o varios
     *  personajes, también con más de 50 % (el mismo criterio que deja tildada la fila en Entrenar). */
    static List<String> reconocidos(JSONArray fotos, boolean[] dudas) {
        ArrayList<String> seguros = new ArrayList<>();
        int n = fotos == null ? 0 : fotos.length();
        for (int i = 0; i < n; i++) {
            JSONObject r = fotos.optJSONObject(i) == null ? null : fotos.optJSONObject(i).optJSONObject("r");
            if (r == null) { dudas[0] = true; continue; }
            JSONArray figuras = r.optJSONArray("figuras");
            boolean varias = figuras != null && figuras.length() > 1;
            if (!varias) {
                figuras = new JSONArray();
                figuras.put(EstudioNativo.obj("personajes", r.optJSONArray("personajes"), "seguro", r.optBoolean("seguro")));
            }
            boolean flojo = varias || n > 1;
            for (int k = 0; k < figuras.length(); k++) {
                JSONObject fig = figuras.optJSONObject(k);
                JSONArray ps = fig == null ? null : fig.optJSONArray("personajes");
                JSONObject p = ps == null ? null : ps.optJSONObject(0);
                if (p == null) { dudas[0] = true; continue; }
                String consulta = consulta(p);
                if (fig.optBoolean("seguro") || (flojo && p.optDouble("prob") >= 0.5)) {
                    if (!seguros.contains(consulta)) seguros.add(consulta);
                } else dudas[0] = true;
            }
        }
        return seguros;
    }

    static String consulta(JSONObject p) {
        String serie = p.optString("serie");
        return serie.isEmpty() ? p.optString("nombre") : p.optString("nombre") + " (" + serie + ")";
    }

    static boolean contiene(JSONArray lista, String valor) {
        for (int i = 0; lista != null && i < lista.length(); i++) if (valor.equals(lista.optString(i))) return true;
        return false;
    }

    private static void avisarCambio(Context c) {
        principal.post(() -> PantallaEntrenar.identificacionCambio(c));
    }

    private static JSONObject leerDatos(Context c) {
        byte[] texto = leer(new File(carpeta(c), "pendiente.json"));
        if (texto == null) return null;
        try {
            JSONObject datos = new JSONObject(new String(texto, StandardCharsets.UTF_8));
            JSONArray fotos = datos.optJSONArray("fotos");
            return fotos == null || fotos.length() == 0 ? null : datos;
        } catch (JSONException x) { return null; }
    }

    private static synchronized void guardar(Context c, JSONObject datos) {
        File destino = new File(carpeta(c), "pendiente.json");
        File temporal = new File(carpeta(c), "pendiente.json.tmp");
        try (FileOutputStream salida = new FileOutputStream(temporal)) {
            salida.write(datos.toString().getBytes(StandardCharsets.UTF_8));
        } catch (IOException ignorada) { return; }
        if (!temporal.renameTo(destino)) { destino.delete(); temporal.renameTo(destino); }
    }

    private static void borrarTodo(Context c) {
        File[] archivos = carpeta(c).listFiles();
        if (archivos != null) for (File f : archivos) f.delete();
    }

    private static byte[] leer(File archivo) {
        try { return java.nio.file.Files.readAllBytes(archivo.toPath()); }
        catch (IOException | RuntimeException x) { return null; }
    }
}
