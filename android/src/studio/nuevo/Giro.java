package studio.nuevo;

import android.animation.ValueAnimator;
import android.graphics.Canvas;
import android.graphics.ColorFilter;
import android.graphics.Paint;
import android.graphics.PixelFormat;
import android.graphics.RectF;
import android.graphics.drawable.Drawable;
import android.view.animation.LinearInterpolator;

/**
 * Anillo animado que rodea el botón de encendido mientras el motor cambia de estado.
 * Encendiendo: arco que gira a la derecha y se estira y encoge (como cargando).
 * Apagando: arco que gira a la izquierda y se va vaciando (como drenándose).
 */
final class Giro extends Drawable {
    private final Paint pista = new Paint(Paint.ANTI_ALIAS_FLAG), arco = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final RectF r = new RectF();
    private final float grosor;
    private ValueAnimator reloj;
    private boolean apagando;
    private float t;

    Giro(float grosor) {
        this.grosor = grosor;
        for (Paint p : new Paint[]{pista, arco}) { p.setStyle(Paint.Style.STROKE); p.setStrokeWidth(grosor); p.setStrokeCap(Paint.Cap.ROUND); }
    }

    /** modo: "iniciando", "apagando" o cualquier otro para detenerlo. */
    void modo(String modo, int color) {
        boolean activo = "iniciando".equals(modo) || "apagando".equals(modo);
        apagando = "apagando".equals(modo);
        arco.setColor(color);
        pista.setColor(color);
        pista.setAlpha(45);
        if (!activo) {
            if (reloj != null) { reloj.cancel(); reloj = null; }
            invalidateSelf();
            return;
        }
        if (reloj == null) {
            reloj = ValueAnimator.ofFloat(0f, 1f);
            reloj.setDuration(2400);
            reloj.setRepeatCount(ValueAnimator.INFINITE);
            reloj.setInterpolator(new LinearInterpolator());
            reloj.addUpdateListener(a -> { t = (float) a.getAnimatedValue(); invalidateSelf(); });
            reloj.start();
        }
    }

    @Override public void draw(Canvas c) {
        if (reloj == null) return;
        r.set(getBounds());
        r.inset(grosor / 2f, grosor / 2f);
        c.drawOval(r, pista);
        float inicio, barrido;
        if (apagando) {
            // dos vueltas a la izquierda por ciclo; el arco pasa de casi lleno a casi vacío
            inicio = -90 - t * 720;
            barrido = 330 * (1 - t) + 14;
            arco.setAlpha((int) (255 * (0.45f + 0.55f * (1 - t))));
        } else {
            // tres vueltas a la derecha por ciclo; el arco respira entre corto y largo
            inicio = -90 + t * 1080;
            barrido = 40 + 230 * (0.5f - 0.5f * (float) Math.cos(t * Math.PI * 4));
            arco.setAlpha(255);
        }
        c.drawArc(r, inicio, barrido, false, arco);
    }

    @Override public void setAlpha(int alpha) {}
    @Override public void setColorFilter(ColorFilter cf) {}
    @Override public int getOpacity() { return PixelFormat.TRANSLUCENT; }
}
