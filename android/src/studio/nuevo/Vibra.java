package studio.nuevo;

import android.content.Context;
import android.os.VibrationEffect;
import android.os.Vibrator;
import android.view.HapticFeedbackConstants;
import android.view.View;

/**
 * Vibración háptica de la interfaz: al cambiar de pestaña o de menú, al tocar el logo y al tocar Generar.
 * Va directo al vibrador con los efectos del sistema (clic, toque, clic fuerte): performHapticFeedback con
 * CLOCK_TICK casi no se sentía y se apagaba con la «respuesta táctil» del sistema desactivada.
 */
final class Vibra {
    private Vibra() { }

    /** Cambio de pestaña, logo, opción de menú: un clic nítido. */
    static void clic(View v) { efecto(v, VibrationEffect.EFFECT_CLICK, HapticFeedbackConstants.VIRTUAL_KEY); }

    /** Opción dentro de una hoja o menú: un toque más suave. */
    static void toque(View v) { efecto(v, VibrationEffect.EFFECT_TICK, HapticFeedbackConstants.KEYBOARD_TAP); }

    /** Generar: un clic fuerte, para sentir que salió. */
    static void fuerte(View v) { efecto(v, VibrationEffect.EFFECT_HEAVY_CLICK, HapticFeedbackConstants.LONG_PRESS); }

    private static void efecto(View v, int efecto, int respaldo) {
        if (v == null) return;
        try {
            Vibrator vibrador = (Vibrator) v.getContext().getSystemService(Context.VIBRATOR_SERVICE);
            if (vibrador != null && vibrador.hasVibrator()) {
                vibrador.vibrate(VibrationEffect.createPredefined(efecto));
                return;
            }
        } catch (RuntimeException ignorada) { }   // sin permiso o sin vibrador: el respaldo del sistema
        v.performHapticFeedback(respaldo);
    }
}
