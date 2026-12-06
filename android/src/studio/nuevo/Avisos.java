package studio.nuevo;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.graphics.Bitmap;

/** Canales y ajustes de los avisos de Android. */
final class Avisos {
    // Canal mínimo: sin ícono en la barra ni sonido; Android exige una notificación para el servicio,
    // pero queda plegada al fondo. El de antes (importancia baja) se borra.
    static final String CANAL_SEGUIMIENTO = "seguimiento_oculto";
    // Canales con el tono propio (aviso_studio). El sonido de un canal no se puede cambiar después de crearlo,
    // por eso llevan sufijo y se borran los anteriores.
    static final String CANAL_RESULTADOS = "resultados_tono2";
    static final String CANAL_CONEXION = "conexion_tono2";
    static final String CANAL_ACTUALIZACIONES = "actualizaciones_tono2";
    private static final String[] CANALES_VIEJOS = {"resultados", "conexion", "actualizaciones",
            "resultados_tono", "conexion_tono", "actualizaciones_tono", "seguimiento", "progreso"};
    static final int ID_SERVICIO = 1;
    static final int ID_RESULTADO = 2;
    static final int ID_CONEXION = 3;
    static final int ID_ACTUALIZACION = 4;

    static final String AJUSTES = "avisos";

    static SharedPreferences ajustes(Context context) {
        return context.getApplicationContext().getSharedPreferences(AJUSTES, Context.MODE_PRIVATE);
    }

    static boolean activo(Context context, String clave) {
        SharedPreferences prefs = ajustes(context);
        boolean predeterminado = !"segundo_plano".equals(clave);
        return prefs.getBoolean(clave, predeterminado);
    }

    static boolean pausados(Context context) {
        return ajustes(context).getLong("pausa_hasta", 0) > System.currentTimeMillis();
    }

    static void crearCanales(Context context) {
        NotificationManager manager = context.getSystemService(NotificationManager.class);
        if (manager == null) return;
        NotificationChannel seguimiento = new NotificationChannel(CANAL_SEGUIMIENTO, "Seguimiento de la PC (oculto)",
                NotificationManager.IMPORTANCE_MIN);
        seguimiento.setDescription("Indicador mientras la app sigue las generaciones en segundo plano.");
        seguimiento.setShowBadge(false);
        seguimiento.setSound(null, null);
        seguimiento.enableVibration(false);
        seguimiento.setLockscreenVisibility(Notification.VISIBILITY_SECRET);
        NotificationChannel resultados = new NotificationChannel(CANAL_RESULTADOS, "Imágenes listas",
                NotificationManager.IMPORTANCE_DEFAULT);
        resultados.setDescription("Avisa cuando una imagen está lista o cuando la creación falla.");
        NotificationChannel conexion = new NotificationChannel(CANAL_CONEXION, "Conexión con la PC",
                NotificationManager.IMPORTANCE_DEFAULT);
        conexion.setDescription("Avisa si se pierde la conexión con la PC.");
        NotificationChannel actualizaciones = new NotificationChannel(CANAL_ACTUALIZACIONES, "Actualizaciones",
                NotificationManager.IMPORTANCE_DEFAULT);
        actualizaciones.setDescription("Nueva versión de la app publicada por la PC.");
        android.net.Uri tono = android.net.Uri.parse("android.resource://" + context.getPackageName() + "/raw/aviso_studio");
        android.media.AudioAttributes audio = new android.media.AudioAttributes.Builder()
                .setUsage(android.media.AudioAttributes.USAGE_NOTIFICATION)
                .setContentType(android.media.AudioAttributes.CONTENT_TYPE_SONIFICATION).build();
        for (NotificationChannel canal : new NotificationChannel[]{resultados, conexion, actualizaciones}) {
            canal.setSound(tono, audio);
            canal.enableVibration(true);
            canal.setVibrationPattern(new long[]{0, 90, 70, 90, 70, 160});
            canal.enableLights(true);
            canal.setLightColor(0xFF8B5CF6);
        }
        for (String viejo : CANALES_VIEJOS) manager.deleteNotificationChannel(viejo);
        manager.createNotificationChannel(seguimiento);
        manager.createNotificationChannel(resultados);
        manager.createNotificationChannel(conexion);
        manager.createNotificationChannel(actualizaciones);
    }

    static PendingIntent abrir(Context context, String destino) {
        Intent intent = new Intent(context, Inicio.class).setFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_SINGLE_TOP);
        if (destino != null) intent.putExtra("destino", destino);
        return PendingIntent.getActivity(context, destino == null ? 0 : destino.hashCode(), intent,
                PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT);
    }

    private static Bitmap logo;

    /** Ícono de la barra y del círculo: el emblema del logo (cuadro con montañas y brillo), monocromo como pide Android. */
    static int icono(Context context) {
        int id = context.getResources().getIdentifier("ic_notificacion", "drawable", context.getPackageName());
        return id != 0 ? id : android.R.drawable.ic_menu_gallery;
    }

    /** El logo a color, como imagen grande de los avisos flotantes. */
    static Bitmap logo(Context context) {
        if (logo == null) {
            int id = context.getResources().getIdentifier("ic_launcher_round", "mipmap", context.getPackageName());
            if (id != 0) logo = android.graphics.BitmapFactory.decodeResource(context.getResources(), id);
        }
        return logo;
    }

    static Notification.Builder base(Context context, String canal, String titulo, String texto) {
        Notification.Builder aviso = new Notification.Builder(context, canal)
                .setSmallIcon(icono(context))
                .setContentTitle(titulo)
                .setContentText(texto)
                .setColor(0xFF8B5CF6)
                .setContentIntent(abrir(context, null));
        if (!CANAL_SEGUIMIENTO.equals(canal) && logo(context) != null) aviso.setLargeIcon(logo(context));
        return aviso;
    }

    static void mostrar(Context context, int id, Notification aviso) {
        NotificationManager manager = context.getSystemService(NotificationManager.class);
        if (manager != null && manager.areNotificationsEnabled()) manager.notify(id, aviso);
    }

    static void quitar(Context context, int id) {
        NotificationManager manager = context.getSystemService(NotificationManager.class);
        if (manager != null) manager.cancel(id);
    }

    static void resultado(Context context, String texto, Bitmap imagen) {
        if (!activo(context, "resultados") || pausados(context)) return;
        Notification.Builder aviso = base(context, CANAL_RESULTADOS, "Imagen lista", texto)
                .setSmallIcon(icono(context))
                .setContentIntent(abrir(context, "crear"))
                .setAutoCancel(true);
        if (imagen != null) {
            aviso.setLargeIcon(imagen).setStyle(new Notification.BigPictureStyle().bigPicture(imagen)
                    .bigLargeIcon((android.graphics.drawable.Icon) null));
        }
        mostrar(context, ID_RESULTADO, aviso.build());
    }

    static void fallo(Context context, String texto) {
        if (!activo(context, "resultados") || pausados(context)) return;
        mostrar(context, ID_RESULTADO, base(context, CANAL_RESULTADOS, "No se pudo crear la imagen", texto)
                .setContentIntent(abrir(context, "crear"))
                .setAutoCancel(true).build());
    }
}
