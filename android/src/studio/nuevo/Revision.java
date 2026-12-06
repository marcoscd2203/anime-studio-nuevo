package studio.nuevo;

import android.app.job.JobInfo;
import android.app.job.JobParameters;
import android.app.job.JobScheduler;
import android.app.job.JobService;
import android.content.ComponentName;
import android.content.Context;

/** Revisión periódica de actualizaciones: avisa de cada versión nueva que publique la PC, con la app cerrada. */
public final class Revision extends JobService {
    private static final int ID = 135;
    private static final long CADA = 30 * 60 * 1000L;

    static void programar(Context context) {
        JobScheduler planificador = context.getSystemService(JobScheduler.class);
        if (planificador == null || planificador.getPendingJob(ID) != null) return;
        JobInfo tarea = new JobInfo.Builder(ID, new ComponentName(context, Revision.class))
                .setRequiredNetworkType(JobInfo.NETWORK_TYPE_ANY)
                .setRequiresBatteryNotLow(true)
                .setPeriodic(CADA)
                .setPersisted(true)
                .build();
        try {
            planificador.schedule(tarea);
        } catch (RuntimeException ignorada) { }
    }

    @Override public boolean onStartJob(JobParameters parametros) {
        Context app = getApplicationContext();
        new Thread(() -> {
            try {
                Conexion conexion = new Conexion(app);
                String ruta = conexion.vinculada() ? conexion.elegirRuta() : null;
                if (ruta != null && ruta.startsWith("http")) Actualizador.revisar(app, false);
            } finally {
                jobFinished(parametros, false);
            }
        }, "revision").start();
        return true;
    }

    @Override public boolean onStopJob(JobParameters parametros) { return true; }
}
