package studio.nuevo;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.LinearGradient;
import android.graphics.Matrix;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.RadialGradient;
import android.graphics.RectF;
import android.graphics.Shader;
import android.graphics.SweepGradient;
import android.os.SystemClock;
import android.view.View;

import java.util.Random;

/**
 * Capa que se ve mientras se genera (.capa-generando de la web): aurora, órbita neón, partículas,
 * minimalista o sin animación; estrellas, halo, núcleo, brillo diagonal y la píldora con su barra.
 */
final class CapaGenerando extends View {
    private final float d;
    private final Paint p = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint borde = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint texto = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Path recorte = new Path(), interior = new Path();
    private final RectF tramo = new RectF();
    private final RectF caja = new RectF();
    private final Matrix m = new Matrix();
    private final long inicio = SystemClock.uptimeMillis();
    private final float[][] estrellas = new float[16][5];
    private final float[][] particulas = new float[46][6];
    private String estilo = "aurora";
    private String titulo = "Generando";
    private float avance = -1;
    private float avanceMostrado = -1;
    private SweepGradient conico, halo;
    private RadialGradient[] manchas;
    private RadialGradient nucleo, centroOrbita, fondoParticulas;
    private LinearGradient barra, brillo;

    CapaGenerando(Context c) {
        super(c);
        d = getResources().getDisplayMetrics().density;
        texto.setColor(Color.rgb(0xf4, 0xf2, 0xff));
        texto.setTextSize(android.util.TypedValue.applyDimension(android.util.TypedValue.COMPLEX_UNIT_SP, 14.5f, getResources().getDisplayMetrics()));
        texto.setTypeface(Estilo.FUERTE);
        texto.setTextAlign(Paint.Align.CENTER);
        borde.setStyle(Paint.Style.STROKE);
        Random r = new Random();
        for (float[] e : estrellas) {
            e[0] = 0.04f + r.nextFloat() * 0.92f; e[1] = 0.04f + r.nextFloat() * 0.74f;
            e[2] = (5 + r.nextFloat() * 9) * d; e[3] = 1800 + r.nextFloat() * 2400; e[4] = r.nextFloat() * 4000;
        }
        for (float[] q : particulas) {
            double a = r.nextFloat() * Math.PI * 2; float dist = 0.45f + r.nextFloat() * 0.55f;
            q[0] = (float) Math.cos(a) * dist * 0.5f; q[1] = (float) Math.sin(a) * dist * 0.5f;
            q[2] = r.nextInt(3); q[3] = 1600 + r.nextFloat() * 1800; q[4] = r.nextFloat() * 3000;
        }
    }

    void estilo(String e) { estilo = e == null ? "aurora" : e; invalidate(); }

    /** Título de la píldora y avance 0..1 del lote (negativo: barra indeterminada). */
    void estado(String t, float a) {
        titulo = t;
        avance = a;
        if (a < 0) avanceMostrado = -1;
        invalidate();
    }

    @Override protected void onSizeChanged(int w, int h, int ow, int oh) {
        float cx = w / 2f, cy = h / 2f;
        conico = new SweepGradient(0, 0, new int[]{Estilo.VIOLETA, Estilo.CIAN, Estilo.ROSA, Estilo.VIOLETA}, null);
        halo = new SweepGradient(0, 0, new int[]{0x00a78bfa, 0xd9a78bfa, 0x00a78bfa, 0xbfec4899, 0x00ec4899, 0xbf22d3ee, 0x0022d3ee},
                new float[]{0f, .18f, .32f, .52f, .66f, .84f, 1f});
        int[] colores = {Estilo.VIOLETA, Estilo.ROSA, Estilo.CIAN, Color.rgb(0x63, 0x66, 0xf1)};
        manchas = new RadialGradient[4];
        for (int i = 0; i < 4; i++) manchas[i] = new RadialGradient(0, 0, 1, new int[]{colores[i], Estilo.alfa(colores[i], .45f), Color.TRANSPARENT},
                new float[]{0f, .45f, 1f}, Shader.TileMode.CLAMP);
        nucleo = new RadialGradient(0, 0, 1, new int[]{Color.argb(230, 255, 255, 255), Color.argb(230, 255, 255, 255),
                Color.argb(140, 196, 167, 255), Color.argb(46, 139, 92, 246), Color.TRANSPARENT},
                new float[]{0f, .06f, .22f, .48f, .7f}, Shader.TileMode.CLAMP);
        centroOrbita = new RadialGradient(0, 0, 1, new int[]{Color.argb(166, 139, 92, 246), Color.argb(46, 236, 72, 153), Color.TRANSPARENT},
                new float[]{0f, .45f, .7f}, Shader.TileMode.CLAMP);
        fondoParticulas = new RadialGradient(cx, cy, Math.max(w, h) * 0.45f, new int[]{Color.argb(90, 167, 139, 250), Color.TRANSPARENT},
                null, Shader.TileMode.CLAMP);
        barra = new LinearGradient(0, 0, 1, 0, new int[]{Estilo.VIOLETA, Estilo.CIAN, Estilo.ROSA}, null, Shader.TileMode.CLAMP);
        brillo = new LinearGradient(0, 0, 1, 0, new int[]{0x00ffffff, 0x1cffffff, 0x00ffffff}, null, Shader.TileMode.CLAMP);
        recorte.reset();
        recorte.addRoundRect(new RectF(0, 0, w, h), 22 * d, 22 * d, Path.Direction.CW);
        interior.reset();
        interior.addRoundRect(new RectF(2 * d, 2 * d, w - 2 * d, h - 2 * d), 20 * d, 20 * d, Path.Direction.CW);
    }

    @Override protected void onDraw(Canvas canvas) {
        float w = getWidth(), h = getHeight();
        if (w <= 0 || h <= 0 || conico == null) return;
        long t = SystemClock.uptimeMillis() - inicio;
        boolean color = "aurora".equals(estilo) || "orbita".equals(estilo) || "particulas".equals(estilo);
        canvas.save();
        canvas.clipPath(recorte);
        p.setShader(null);
        if (color) {
            // Borde cónico que gira (rotar 4 s) y el interior oscuro.
            canvas.save();
            canvas.translate(w / 2, h / 2);
            canvas.rotate((t % 4000) / 4000f * 360);
            p.setShader(conico);
            float r = (float) Math.hypot(w, h);
            canvas.drawRect(-r, -r, r, r, p);
            canvas.restore();
            p.setShader(null);
            p.setColor(Color.rgb(0x0a, 0x09, 0x14));
            caja.set(2 * d, 2 * d, w - 2 * d, h - 2 * d);
            canvas.drawRoundRect(caja, 20 * d, 20 * d, p);
            canvas.save();
            recorteInterior(canvas, w, h);
        } else {
            p.setColor("minimal".equals(estilo) ? Color.rgb(0x1c, 0x1c, 0x2a) : Color.rgb(0x0a, 0x09, 0x14));
            canvas.drawRect(0, 0, w, h, p);
            canvas.save();
        }
        if ("aurora".equals(estilo)) aurora(canvas, w, h, t);
        else if ("orbita".equals(estilo)) orbita(canvas, w, h, t);
        else if ("particulas".equals(estilo)) particulas(canvas, w, h, t);
        if (color) estrellas(canvas, w, h, t);
        if ("aurora".equals(estilo)) haloYNucleo(canvas, w, h, t);
        if (!"ninguna".equals(estilo)) brillo(canvas, w, h, t);
        canvas.restore();
        pildora(canvas, w, h, t);
        canvas.restore();
        if (!color) {
            borde.setColor(Estilo.BORDE);
            borde.setStrokeWidth(d);
            caja.set(d / 2, d / 2, w - d / 2, h - d / 2);
            canvas.drawRoundRect(caja, 22 * d, 22 * d, borde);
        }
        if (!isShown()) return;
        if (!"ninguna".equals(estilo) || avance >= 0 && Math.abs(avanceMostrado - avance) > 0.002f) postInvalidateOnAnimation();
        else postInvalidateDelayed(400);
    }

    private void recorteInterior(Canvas canvas, float w, float h) {
        canvas.clipPath(interior); // armado en onSizeChanged: antes se creaba un Path por cuadro (tirones)
    }

    private static float vaiven(long t, float periodo) {
        float f = (t % (long) (periodo * 2)) / periodo;
        float x = f <= 1 ? f : 2 - f;
        return (float) (0.5 - 0.5 * Math.cos(Math.PI * x));
    }

    private void mancha(Canvas canvas, int i, float x, float y, float tam, float opacidad) {
        canvas.save();
        canvas.translate(x + tam / 2, y + tam / 2);
        canvas.scale(tam / 2, tam / 2);
        p.setShader(manchas[i]);
        p.setAlpha(Math.round(255 * opacidad));
        canvas.drawCircle(0, 0, 1, p);
        canvas.restore();
        p.setAlpha(255);
    }

    private void aurora(Canvas canvas, float w, float h, long t) {
        float tam = Math.max(w, h) * 0.7f;
        float k1 = vaiven(t, 9000), k2 = vaiven(t, 11000), k3 = vaiven(t, 8000), k4 = 1 - vaiven(t, 12000);
        drift(canvas, 0, -0.1f * w, 0, tam, 0.35f * k1, 0.45f * k1, 1 + 0.25f * k1, .75f);
        drift(canvas, 1, w * 1.15f - tam, h * .25f, tam, -0.45f * k2, -0.3f * k2, 1 - 0.2f * k2, .75f);
        drift(canvas, 2, 0.1f * w, h * 1.1f - tam, tam, 0.4f * k3, -0.5f * k3, 1 + 0.3f * k3, .55f);
        drift(canvas, 3, w * 0.95f - tam, h * 0.9f - tam, tam, 0.35f * k4, 0.45f * k4, 1 + 0.25f * k4, .5f);
    }

    private void drift(Canvas canvas, int i, float x, float y, float tam, float dx, float dy, float escala, float op) {
        float s = tam * escala;
        mancha(canvas, i, x + dx * tam - (s - tam) / 2, y + dy * tam - (s - tam) / 2, s, op);
    }

    private void haloYNucleo(Canvas canvas, float w, float h, long t) {
        float cx = w / 2, cy = h / 2 - 40 * d;
        float lado = Math.min(0.64f * w, 0.64f * h - 50 * d) / 2;
        if (lado > 0) {
            canvas.save();
            canvas.translate(cx, cy);
            canvas.rotate((t % 5500) / 5500f * 360);
            borde.setShader(halo);
            borde.setStrokeWidth(lado * 0.09f);
            canvas.drawCircle(0, 0, lado * 0.915f, borde);
            borde.setShader(null);
            canvas.restore();
        }
        float r = Math.min(0.30f * w, 0.30f * h - 24 * d) / 2;
        if (r > 0) {
            float k = vaiven(t, 1400);
            canvas.save();
            canvas.translate(cx, cy);
            float s = r * (0.82f + 0.30f * k);
            canvas.scale(s, s);
            p.setShader(nucleo);
            p.setAlpha(Math.round(255 * (0.7f + 0.3f * k)));
            canvas.drawCircle(0, 0, 1, p);
            p.setAlpha(255);
            canvas.restore();
        }
    }

    private void orbita(Canvas canvas, float w, float h, long t) {
        float cx = w / 2, cy = h / 2 - 40 * d;
        float r46 = Math.min(0.46f * w, 0.46f * h - 40 * d) / 2;
        float k = vaiven(t, 1200);
        canvas.save();
        canvas.translate(cx, cy);
        float s = r46 * (1 + 0.15f * k);
        canvas.scale(s, s);
        p.setShader(centroOrbita);
        p.setAlpha(Math.round(255 * (1 - 0.3f * k)));
        canvas.drawCircle(0, 0, 1, p);
        p.setAlpha(255);
        canvas.restore();
        arcos(canvas, cx, cy, Math.min(0.30f * w, 0.30f * h - 26 * d) / 2, 3 * d, (t % 1400) / 1400f * 360,
                new int[]{Color.rgb(0xc4, 0xa7, 0xff), Estilo.CIAN}, new float[]{-135, -45}, Estilo.VIOLETA);
        arcos(canvas, cx, cy, r46, 2 * d, -(t % 2200) / 2200f * 360,
                new int[]{Estilo.ROSA, Estilo.VIOLETA}, new float[]{45, 135}, Estilo.ROSA);
        arcos(canvas, cx, cy, Math.min(0.62f * w, 0.62f * h - 54 * d) / 2, d, (t % 3600) / 3600f * 360,
                new int[]{Color.argb(178, 103, 232, 249)}, new float[]{-135}, 0);
    }

    private void arcos(Canvas canvas, float cx, float cy, float r, float ancho, float giro, int[] colores, float[] desde, int sombra) {
        if (r <= 0) return;
        canvas.save();
        canvas.translate(cx, cy);
        canvas.rotate(giro);
        borde.setStrokeWidth(ancho);
        borde.setStrokeCap(Paint.Cap.ROUND);
        if (sombra != 0) borde.setShadowLayer(6 * d, 0, 0, sombra);
        caja.set(-r, -r, r, r);
        for (int i = 0; i < colores.length; i++) {
            borde.setColor(colores[i]);
            canvas.drawArc(caja, desde[i], 90, false, borde);
        }
        borde.clearShadowLayer();
        borde.setStrokeCap(Paint.Cap.BUTT);
        canvas.restore();
    }

    private void particulas(Canvas canvas, float w, float h, long t) {
        p.setShader(fondoParticulas);
        canvas.drawRect(0, 0, w, h, p);
        p.setShader(null);
        int[] colores = {Color.rgb(0xc4, 0xa7, 0xff), Color.rgb(0x67, 0xe8, 0xf9), Color.rgb(0xf4, 0x72, 0xb6)};
        float cx = w / 2, cy = h / 2;
        for (float[] q : particulas) {
            float f = ((t + q[4]) % (long) q[3]) / q[3];
            float op = f < 0.25f ? f / 0.25f : 1 - (f - 0.25f) / 0.75f;
            float x = cx + q[0] * w * (1 - f), y = cy + q[1] * h * (1 - f);
            float tam = 1.5f * d * (0.6f + 0.8f * f);
            int col = colores[(int) q[2]];
            p.setColor(Estilo.alfa(col, 0.35f * op));
            canvas.drawCircle(x, y, tam * 2.6f, p);
            p.setColor(Estilo.alfa(col, op));
            canvas.drawCircle(x, y, tam, p);
        }
        float k = vaiven(t, 800);
        float r = 4 * d * (1 + 0.6f * k);
        p.setColor(Color.argb(70, 196, 167, 255));
        canvas.drawCircle(cx, cy, r * 3.2f, p);
        p.setColor(Color.argb(140, 196, 167, 255));
        canvas.drawCircle(cx, cy, r * 1.8f, p);
        p.setColor(Color.WHITE);
        canvas.drawCircle(cx, cy, r, p);
    }

    private void estrellas(Canvas canvas, float w, float h, long t) {
        p.setShader(null);
        for (float[] e : estrellas) {
            float f = ((t + e[4]) % (long) e[3]) / e[3];
            float k = (float) (0.5 - 0.5 * Math.cos(f * 2 * Math.PI));
            if (k < 0.02f) continue;
            float x = e[0] * w, y = e[1] * h, tam = e[2] * (0.2f + 0.8f * k) / 2;
            canvas.save();
            canvas.translate(x, y);
            canvas.rotate(45 * k);
            p.setColor(Color.argb(Math.round(242 * k), 255, 255, 255));
            canvas.drawCircle(0, 0, tam * 0.32f, p);
            canvas.drawRect(-tam, -0.7f * d, tam, 0.7f * d, p);
            canvas.drawRect(-0.7f * d, -tam, 0.7f * d, tam, p);
            canvas.restore();
        }
    }

    private void brillo(Canvas canvas, float w, float h, long t) {
        float f = (t % 2800) / 2800f;
        f = cubica(f);
        float ancho = w * 0.6f;
        float x = -1.2f * ancho + f * (2.9f * ancho + 1.2f * ancho);
        canvas.save();
        canvas.translate(x, 0);
        canvas.skew((float) Math.tan(Math.toRadians(18)), 0);
        m.setScale(ancho, 1);
        brillo.setLocalMatrix(m);
        p.setShader(brillo);
        canvas.drawRect(-h * 0.4f, -h * 0.1f, ancho, h * 1.1f, p);
        p.setShader(null);
        canvas.restore();
    }

    private static float cubica(float x) { return x < 0.5f ? 4 * x * x * x : 1 - (float) Math.pow(-2 * x + 2, 3) / 2; }

    private void pildora(Canvas canvas, float w, float h, long t) {
        float m14 = 14 * d;
        float alto = 10 * d + texto.getTextSize() * 1.2f + 9 * d + 5 * d + 12 * d;
        caja.set(m14, h - m14 - alto, w - m14, h - m14);
        p.setShader(null);
        p.setColor(Color.argb(209, 8, 8, 16));
        canvas.drawRoundRect(caja, 16 * d, 16 * d, p);
        borde.setColor(Color.argb(26, 255, 255, 255));
        borde.setStrokeWidth(d);
        canvas.drawRoundRect(caja, 16 * d, 16 * d, borde);
        float base = caja.top + 10 * d - texto.ascent();
        boolean quieto = "ninguna".equals(estilo);
        float anchoTexto = texto.measureText(titulo), anchoPuntos = quieto ? 0 : 3 * 7 * d;
        float x0 = w / 2 - (anchoTexto + anchoPuntos) / 2;
        texto.setTextAlign(Paint.Align.LEFT);
        canvas.drawText(titulo, x0, base, texto);
        if (!quieto) {
            for (int i = 0; i < 3; i++) {
                float f = ((t + 1200 - i * 150) % 1200) / 1200f;
                float k = f < 0.3f ? f / 0.3f : f < 0.6f ? 1 - (f - 0.3f) / 0.3f : 0;
                p.setColor(Estilo.alfa(texto.getColor(), 0.25f + 0.75f * k));
                canvas.drawCircle(x0 + anchoTexto + 5 * d + i * 7 * d, base - 4 * d - 3 * d * k, 2 * d, p);
            }
        }
        float by = base + texto.descent() + 9 * d;
        caja.set(caja.left + 14 * d, by, caja.right - 14 * d, by + 5 * d);
        p.setColor(Color.argb(26, 255, 255, 255));
        canvas.drawRoundRect(caja, 3 * d, 3 * d, p);
        float ancho = caja.width();
        float x1, x2;
        if (avance >= 0) {
            avanceMostrado = avanceMostrado < 0 ? avance : avanceMostrado + (avance - avanceMostrado) * 0.12f;
            x1 = caja.left; x2 = caja.left + ancho * Math.max(0.06f, Math.min(1, avanceMostrado));
        } else {
            float f = vaiven(t, 1600);
            x1 = caja.left + f * ancho * 0.65f; x2 = x1 + ancho * 0.35f;
        }
        m.setScale(ancho, 1);
        m.postTranslate(caja.left, 0);
        barra.setLocalMatrix(m);
        p.setShader(barra);
        tramo.set(x1, caja.top, x2, caja.bottom);
        canvas.drawRoundRect(tramo, 3 * d, 3 * d, p);
        p.setShader(null);
    }
}
