package studio.nuevo;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;

/** Retoma el seguimiento en segundo plano al encender el teléfono o después de actualizar la app. */
public final class Arranque extends BroadcastReceiver {
    @Override public void onReceive(Context context, Intent intent) {
        String accion = intent.getAction();
        if (Intent.ACTION_BOOT_COMPLETED.equals(accion) || Intent.ACTION_MY_PACKAGE_REPLACED.equals(accion)) {
            Avisos.crearCanales(context);
            Seguimiento.ajustar(context);
            Revision.programar(context);
            if (Intent.ACTION_MY_PACKAGE_REPLACED.equals(accion)) Actualizador.avisarActualizada(context);
        }
    }
}
