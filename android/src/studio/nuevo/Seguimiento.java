package studio.nuevo;

import android.app.Notification;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ServiceInfo;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.os.IBinder;

import org.json.JSONObject;

/** Servicio en primer plano que sigue la generación en la PC y avisa del resultado o de la pérdida de conexión. */
public final class Seguimiento extends Service {
    static final String TRABAJO = "studio.nuevo.TRABAJO";
    static final String PERSISTENTE = "studio.nuevo.PERSISTENTE";
    static final String DETENER = "studio.nuevo.DETENER";

    private volatile boolean activo;
    private volatile boolean esperandoTrabajo;
    private volatile long esperaHasta;
    private Thread hilo;

    static void trabajo(Context context) {
        iniciar(context, TRABAJO);
    }

    static void ajustar(Context context) {
        if (Avisos.activo(context, "segundo_plano") && new Conexion(context).vinculada()) iniciar(context, PERSISTENTE);
        else if (corriendo) context.startService(new Intent(context, Seguimiento.class).setAction(DETENER));
    }

    private static volatile boolean corriendo;

    private static void iniciar(Context context, String accion) {
        try {
            context.startForegroundService(new Intent(context, Seguimiento.class).setAction(accion));
        } catch (RuntimeException negado) {
            // Android puede negar el inicio desde segundo plano; la app lo vuelve a intentar al abrirse.
        }
    }

    @Override public IBinder onBind(Intent intent) { return null; }

    @Override public int onStartCommand(Intent intent, int flags, int startId) {
        String accion = intent == null ? PERSISTENTE : intent.getAction();
        Avisos.crearCanales(this);
        mostrarIndicador("Conectado con la PC");
        if (DETENER.equals(accion)) {
            terminar();
            return START_NOT_STICKY;
        }
        if (TRABAJO.equals(accion)) {
            esperandoTrabajo = true;
            esperaHasta = System.currentTimeMillis() + 20_000;
            if (hilo != null) hilo.interrupt();   // despierta la espera larga de reposo
        }
        corriendo = true;
        if (!activo) {
            activo = true;
            hilo = new Thread(this::seguir, "seguimiento");
            hilo.start();
        }
        return Avisos.activo(this, "segundo_plano") ? START_STICKY : START_NOT_STICKY;
    }

    private void mostrarIndicador(String texto) {
        // Indicador oculto: siempre el mismo texto, sin progreso ni cambios que lo vuelvan a mostrar.
        Notification.Builder aviso = Avisos.base(this, Avisos.CANAL_SEGUIMIENTO, "Kizuna Image Forge", "Seguimiento en segundo plano")
                .setOngoing(true).setOnlyAlertOnce(true).setShowWhen(false)
                .setVisibility(Notification.VISIBILITY_SECRET).setCategory(Notification.CATEGORY_SERVICE);
        startForeground(Avisos.ID_SERVICIO, aviso.build(), ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC);
    }

    private void seguir() {
        Conexion conexion = new Conexion(this);
        String avisado = getSharedPreferences("seguimiento", MODE_PRIVATE).getString("avisado", "");
        String ultimoTexto = "";
        long apkRevisada = 0;
        int fallos = 0;
        boolean perdidaAvisada = false;
        boolean estuvoConectada = false;   // solo se avisa de un corte si antes hubo conexión
        while (activo) {
            boolean persistente = Avisos.activo(this, "segundo_plano");
            boolean ocupado = false;
            try {
                JSONObject estado = conexion.pedirJson("/api/estado");
                fallos = 0;
                estuvoConectada = true;
                if (perdidaAvisada) {
                    Avisos.quitar(this, Avisos.ID_CONEXION);
                    perdidaAvisada = false;
                }
                // La PC publicó otra APK: avisa (una vez por versión) o la instala si está habilitado.
                long apk = estado.optLong("apk_codigo");
                if (apk > Actualizador.codigoActual(this) && apk != apkRevisada) {
                    apkRevisada = apk;
                    Actualizador.revisar(this, false);
                }
                JSONObject trabajo = estado.optJSONObject("trabajo");
                String fase = trabajo == null ? "libre" : trabajo.optString("estado", "libre");
                ocupado = "en_cola".equals(fase) || "generando".equals(fase) || "cancelando".equals(fase);
                Actualizador.estadoPC(this, ocupado);
                String texto = !estado.optBoolean("motor") ? (estado.optBoolean("solo_puente")
                        ? "PC conectada · programa cerrado" : "PC conectada · motor apagado")
                        : "generando".equals(fase) ? "Generando en la PC…"
                        : "en_cola".equals(fase) ? "En cola en la PC…"
                        : "cancelando".equals(fase) ? "Cancelando…" : "Conectado con la PC";
                ultimoTexto = texto;
                if (ocupado) esperandoTrabajo = false;
                String id = trabajo == null ? "" : trabajo.optString("id", "");
                if ("completada".equals(fase) && !id.isEmpty() && !id.equals(avisado)) {
                    avisado = id;
                    getSharedPreferences("seguimiento", MODE_PRIVATE).edit().putString("avisado", id).apply();
                    esperandoTrabajo = false;
                    if (!Inicio.visible) avisarResultado(conexion, trabajo);
                } else if ("error".equals(fase) && !id.isEmpty() && !id.equals(avisado)) {
                    avisado = id;
                    getSharedPreferences("seguimiento", MODE_PRIVATE).edit().putString("avisado", id).apply();
                    esperandoTrabajo = false;
                    if (!Inicio.visible) Avisos.fallo(this, "La PC no pudo terminar la generación. Abrí la app para reintentar.");
                }
            } catch (Exception error) {
                fallos++;
                if (error instanceof Conexion.RespuestaError && ((Conexion.RespuestaError) error).estado == 401) {
                    break;
                }
                if (fallos == 2) {
                    String ruta = conexion.elegirRuta();
                    if (ruta != null && ruta.startsWith("http")) fallos = 0;
                }
                // Se avisa una sola vez por corte; al volver la conexión el aviso se quita solo.
                if (fallos >= 3 && estuvoConectada && !perdidaAvisada && !Inicio.visible && Avisos.activo(this, "conexion")
                        && !Avisos.pausados(this)) {
                    Avisos.mostrar(this, Avisos.ID_CONEXION, Avisos.base(this, Avisos.CANAL_CONEXION,
                            "Sin conexión con la PC", "Revisá que Kizuna Image Forge siga abierto en la PC y el Wi‑Fi.")
                            .setAutoCancel(true).build());
                    perdidaAvisada = true;
                }
                if (fallos >= 3) ultimoTexto = "Buscando la PC…";
            }
            boolean esperando = esperandoTrabajo && System.currentTimeMillis() < esperaHasta;
            if (!persistente && !ocupado && !esperando) break;
            if (!persistente && fallos >= 20) break;
            dormir(intervalo(ocupado || esperando, fallos));
        }
        terminar();
    }

    private void avisarResultado(Conexion conexion, JSONObject trabajo) {
        Bitmap imagen = null;
        try {
            byte[] datos = conexion.pedir("/api/imagen?t=vista", null, null, 25_000_000);
            BitmapFactory.Options opciones = new BitmapFactory.Options();
            opciones.inJustDecodeBounds = true;
            BitmapFactory.decodeByteArray(datos, 0, datos.length, opciones);
            int escala = 1;
            while (opciones.outWidth / (escala * 2) >= 720) escala *= 2;
            opciones = new BitmapFactory.Options();
            opciones.inSampleSize = escala;
            imagen = BitmapFactory.decodeByteArray(datos, 0, datos.length, opciones);
        } catch (Exception ignorada) { }
        String texto = "Semilla " + trabajo.optLong("semilla") + " · " + trabajo.optInt("ancho") + " × " + trabajo.optInt("alto");
        Avisos.resultado(this, texto, imagen);
    }

    /** Batería: rápido solo mientras se genera; en reposo casi no consulta, y con la pantalla apagada aún menos. */
    private long intervalo(boolean ocupado, int fallos) {
        if (ocupado) return 3_000;
        android.os.PowerManager energia = getSystemService(android.os.PowerManager.class);
        boolean pantalla = energia == null || energia.isInteractive();
        long base = pantalla ? 60_000 : 300_000;
        if (energia != null && energia.isPowerSaveMode()) base *= 2;
        // Sin respuesta de la PC: espera cada vez más (hasta 10 min) en vez de insistir.
        return fallos >= 3 ? Math.min(600_000, base * (1L << Math.min(3, fallos - 2))) : base;
    }

    private void dormir(long ms) {
        try {
            Thread.sleep(ms);
        } catch (InterruptedException despertado) {
            // Lo despierta una generación nueva: sigue el bucle enseguida (no se vuelve a marcar la interrupción).
        }
    }

    private void terminar() {
        activo = false;
        corriendo = false;
        stopForeground(STOP_FOREGROUND_REMOVE);
        stopSelf();
    }

    /** API 35+: el servicio de sincronización tiene un límite diario; al llegar, se cierra ordenado. */
    @Override public void onTimeout(int startId, int tipo) {
        terminar();
    }

    @Override public void onDestroy() {
        activo = false;
        corriendo = false;
        if (hilo != null) hilo.interrupt();
        super.onDestroy();
    }
}
