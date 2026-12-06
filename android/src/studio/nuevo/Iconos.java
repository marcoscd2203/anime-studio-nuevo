package studio.nuevo;

import android.graphics.Canvas;
import android.graphics.ColorFilter;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.PixelFormat;
import android.graphics.RectF;
import android.graphics.drawable.Drawable;

/** Íconos de línea de la 1.45 (SVG de 24 × 24, trazo 1,8 y puntas redondas) dibujados con Path. */
final class Iconos extends Drawable {
    private final String nombre;
    private final Paint p = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Path c = new Path();
    private final int tam;

    Iconos(String nombre, int color, int tamPx, float trazo) {
        this.nombre = nombre;
        this.tam = tamPx;
        p.setColor(color);
        p.setStyle(Paint.Style.STROKE);
        p.setStrokeWidth(trazo);
        p.setStrokeCap(Paint.Cap.ROUND);
        p.setStrokeJoin(Paint.Join.ROUND);
        armar();
    }

    void color(int color) { p.setColor(color); invalidateSelf(); }

    /** Relleno (estrella de favorito marcada). */
    void rellenar(boolean si) { p.setStyle(si ? Paint.Style.FILL_AND_STROKE : Paint.Style.STROKE); invalidateSelf(); }

    @Override public int getIntrinsicWidth() { return tam; }
    @Override public int getIntrinsicHeight() { return tam; }

    private void l(float x1, float y1, float x2, float y2) { c.moveTo(x1, y1); c.lineTo(x2, y2); }
    private void o(float x, float y, float r) { c.addCircle(x, y, r, Path.Direction.CW); }
    private void arco(float cx, float cy, float r, float desde, float barrido) {
        c.arcTo(new RectF(cx - r, cy - r, cx + r, cy + r), desde, barrido, false);
    }
    private void poli(float... xy) {
        c.moveTo(xy[0], xy[1]);
        for (int i = 2; i < xy.length; i += 2) c.lineTo(xy[i], xy[i + 1]);
    }

    private void armar() {
        switch (nombre) {
            case "ver": o(11, 11, 6.5f); l(20, 20, 15.8f, 15.8f); l(11, 8.5f, 11, 13.5f); l(8.5f, 11, 13.5f, 11); break;
            case "repetir":
                c.moveTo(4, 12); arco(12, 12, 8, 180, -314.5f); c.lineTo(4, 8.5f);
                poli(4, 4, 4, 8.5f, 8.5f, 8.5f); break;
            case "variacion":
                poli(12, 3, 13.8f, 8.2f, 19, 10, 13.8f, 11.8f, 12, 17, 10.2f, 11.8f, 5, 10, 10.2f, 8.2f); c.close();
                poli(19, 15, 19.8f, 17.2f, 22, 18, 19.8f, 18.8f, 19, 21, 18.2f, 18.8f, 16, 18, 18.2f, 17.2f); c.close(); break;
            case "nuevo": l(12, 5, 12, 19); l(5, 12, 19, 12); break;
            case "guardar": l(12, 4, 12, 15); poli(7.5f, 10.5f, 12, 15, 16.5f, 10.5f); l(5, 20, 19, 20); break;
            case "compartir":
                o(18, 5.5f, 2.5f); o(6, 12, 2.5f); o(18, 18.5f, 2.5f);
                l(8.2f, 10.8f, 15.8f, 6.7f); l(8.2f, 13.2f, 15.8f, 17.3f); break;
            case "info": o(12, 12, 9); l(12, 11, 12, 17); l(12, 7.5f, 12, 8); break;
            case "usar":
                l(4, 7, 13, 7); l(17, 7, 20, 7); l(4, 17, 7, 17); l(11, 17, 20, 17); o(15, 7, 2); o(9, 17, 2); break;
            case "fondo":
                c.addRoundRect(new RectF(6, 2.5f, 18, 21.5f), 2.5f, 2.5f, Path.Direction.CW);
                poli(6, 15, 9.5f, 11.5f, 12.5f, 14.5f, 14.5f, 12.5f, 18, 16); o(14.5f, 7.5f, 1.3f); break;
            case "mas": o(5, 12, 1.4f); o(12, 12, 1.4f); o(19, 12, 1.4f); break;
            case "cerrar": l(6.5f, 6.5f, 17.5f, 17.5f); l(17.5f, 6.5f, 6.5f, 17.5f); break;
            case "izquierda": poli(14.5f, 5.5f, 8, 12, 14.5f, 18.5f); break;
            case "derecha": poli(9.5f, 5.5f, 16, 12, 9.5f, 18.5f); break;
            case "estrella":
                for (int i = 0; i < 10; i++) {
                    double a = Math.toRadians(-90 + i * 36);
                    float r = i % 2 == 0 ? 9.3f : 4.1f, x = 12 + (float) Math.cos(a) * r, y = 12.8f + (float) Math.sin(a) * r;
                    if (i == 0) c.moveTo(x, y); else c.lineTo(x, y);
                }
                c.close(); break;
            case "copiar":
                c.addRoundRect(new RectF(8.5f, 8.5f, 20, 20), 2.5f, 2.5f, Path.Direction.CW);
                poli(15.5f, 8.5f, 15.5f, 4, 4, 4, 4, 15.5f, 8.5f, 15.5f); break;
            case "presentacion": poli(8, 5, 19, 12, 8, 19); c.close(); break;
            case "papelera":
                l(4, 7, 20, 7); poli(9.5f, 7, 9.5f, 4.2f, 14.5f, 4.2f, 14.5f, 7); poli(6, 7, 7, 20, 17, 20, 18, 7);
                l(10, 11, 10, 16); l(14, 11, 14, 16); break;
            case "encendido":
                l(12, 3, 12, 12);
                c.moveTo(6.3f, 7.5f); arco(12, 13.11f, 8, -135.5f, -269f); break;
            default: break;
        }
    }

    @Override public void draw(Canvas canvas) {
        android.graphics.Rect b = getBounds();
        float escala = Math.min(b.width(), b.height()) / 24f;
        canvas.save();
        canvas.translate(b.left + (b.width() - 24 * escala) / 2f, b.top + (b.height() - 24 * escala) / 2f);
        canvas.scale(escala, escala);
        float ancho = p.getStrokeWidth();
        p.setStrokeWidth(ancho / escala);
        canvas.drawPath(c, p);
        p.setStrokeWidth(ancho);
        canvas.restore();
    }

    @Override public void setAlpha(int a) { p.setAlpha(a); }
    @Override public void setColorFilter(ColorFilter f) { p.setColorFilter(f); }
    @Override public int getOpacity() { return PixelFormat.TRANSLUCENT; }
}
