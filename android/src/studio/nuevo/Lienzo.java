package studio.nuevo;

import android.animation.ValueAnimator;
import android.content.Context;
import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.LinearGradient;
import android.graphics.Outline;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.RadialGradient;
import android.graphics.RectF;
import android.graphics.Shader;
import android.view.Gravity;
import android.view.MotionEvent;
import android.view.View;
import android.view.ViewOutlineProvider;
import android.view.animation.PathInterpolator;
import android.widget.FrameLayout;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.TextView;

import java.util.function.Consumer;

/**
 * Lienzo de Crear (#lienzo): mantiene la proporción del trabajo, apila el recuadro vacío, la imagen y la capa
 * de generación, y anima la aparición de cada imagen según el estilo elegido en Ajustes → Animaciones.
 */
final class Lienzo extends FrameLayout {
    private final float d;
    private final LinearLayout vacio;
    private final TextView vacioIcono;
    private final Revela imagen;
    private final CapaGenerando capa;
    private final Luz luz;
    private final TextView anterior, siguiente;
    private float proporcion = 0.75f;
    private float altoMaximo;
    private String estilo = "aurora";
    private boolean conImagen;
    private boolean generando;
    private ValueAnimator latido, aparicion;
    private Runnable alTocar;
    private Consumer<Integer> alPasar;

    Lienzo(Context c) {
        super(c);
        d = getResources().getDisplayMetrics().density;
        altoMaximo = getResources().getDisplayMetrics().heightPixels * 0.54f;
        setClipToOutline(true);
        setOutlineProvider(new ViewOutlineProvider() {
            @Override public void getOutline(View v, Outline o) { o.setRoundRect(0, 0, v.getWidth(), v.getHeight(), 22 * d); }
        });

        vacio = Estilo.columna(c);
        vacio.setGravity(Gravity.CENTER);
        vacio.setPadding(Estilo.dp(c, 24), Estilo.dp(c, 24), Estilo.dp(c, 24), Estilo.dp(c, 24));
        vacio.setBackground(new FondoVacio());
        vacioIcono = Estilo.texto(c, "✦", 28, Estilo.VIOLETA_CLARO, Estilo.NORMAL);
        vacioIcono.setGravity(Gravity.CENTER);
        vacioIcono.setBackground(Estilo.redondo(Color.argb(28, 139, 92, 246), Estilo.dp(c, 20)));
        LinearLayout.LayoutParams pi = new LinearLayout.LayoutParams(Estilo.dp(c, 64), Estilo.dp(c, 64));
        pi.bottomMargin = Estilo.dp(c, 12);
        vacio.addView(vacioIcono, pi);
        TextView t1 = Estilo.texto(c, "Tu ilustración aparecerá aquí", 15.5f, Estilo.TEXTO, Estilo.NEGRITA);
        t1.setGravity(Gravity.CENTER);
        vacio.addView(t1);
        TextView t2 = Estilo.texto(c, "Elegí personajes, armá la escena y tocá Generar", 13.5f, Estilo.SUAVE, Estilo.NORMAL);
        t2.setGravity(Gravity.CENTER);
        vacio.addView(t2, Estilo.arriba(c, 4));
        addView(vacio, new LayoutParams(-1, -1));

        imagen = new Revela(c);
        imagen.setScaleType(ImageView.ScaleType.FIT_CENTER);
        imagen.setVisibility(GONE);
        addView(imagen, new LayoutParams(-1, -1));

        capa = new CapaGenerando(c);
        capa.setVisibility(GONE);
        addView(capa, new LayoutParams(-1, -1));

        luz = new Luz(c);
        addView(luz, new LayoutParams(-1, -1));

        anterior = flecha(c, "‹");
        siguiente = flecha(c, "›");
        LayoutParams pa = new LayoutParams(Estilo.dp(c, 44), Estilo.dp(c, 44), Gravity.CENTER_VERTICAL | Gravity.START);
        pa.leftMargin = Estilo.dp(c, 10);
        addView(anterior, pa);
        LayoutParams ps = new LayoutParams(Estilo.dp(c, 44), Estilo.dp(c, 44), Gravity.CENTER_VERTICAL | Gravity.END);
        ps.rightMargin = Estilo.dp(c, 10);
        addView(siguiente, ps);
        anterior.setOnClickListener(v -> { if (alPasar != null) alPasar.accept(-1); });
        siguiente.setOnClickListener(v -> { if (alPasar != null) alPasar.accept(1); });

        // Deslizar pasa entre las imágenes del lote; un toque sin arrastre abre el visor.
        final float[] inicio = new float[2];
        imagen.setOnTouchListener((v, e) -> {
            if (e.getActionMasked() == MotionEvent.ACTION_DOWN) { inicio[0] = e.getX(); inicio[1] = e.getY(); return true; }
            if (e.getActionMasked() == MotionEvent.ACTION_UP) {
                float dx = e.getX() - inicio[0], dy = e.getY() - inicio[1];
                if (Math.abs(dx) > 45 * d && Math.abs(dx) > Math.abs(dy) * 1.4f) { if (alPasar != null) alPasar.accept(dx < 0 ? 1 : -1); }
                else if (Math.hypot(dx, dy) < 12 * d && alTocar != null) alTocar.run();
                return true;
            }
            if (e.getActionMasked() == MotionEvent.ACTION_MOVE && Math.abs(e.getX() - inicio[0]) > 10 * d)
                v.getParent().requestDisallowInterceptTouchEvent(true);
            return true;
        });
        flechas(false, false);
    }

    private TextView flecha(Context c, String s) {
        TextView f = Estilo.texto(c, s, 28, Color.WHITE, Estilo.NORMAL);
        f.setGravity(Gravity.CENTER);
        f.setPadding(0, 0, 0, Estilo.dp(c, 3));
        f.setBackground(Estilo.tocable(Estilo.borde(Color.argb(184, 10, 10, 18), Color.argb(46, 255, 255, 255), Estilo.dp(c, 1), Estilo.dp(c, 22)), Estilo.dp(c, 22)));
        f.setClickable(true);
        Estilo.presionable(f, 0.92f);
        return f;
    }

    void alTocar(Runnable r) { alTocar = r; }
    void alPasar(Consumer<Integer> c) { alPasar = c; }

    void estilo(String e) { estilo = e; capa.estilo(e); }

    /** Proporción ancho / alto del cuadro. */
    void proporcion(float p) {
        if (p <= 0 || Math.abs(p - proporcion) < 0.0005f) return;
        proporcion = p;
        requestLayout();
    }

    /** Ancho mínimo entre el disponible y 54 % del alto de pantalla × proporción (como la web). */
    @Override protected void onMeasure(int wSpec, int hSpec) {
        int disponible = MeasureSpec.getSize(wSpec);
        int ancho = (int) Math.min(disponible, altoMaximo * proporcion);
        int alto = Math.round(ancho / proporcion);
        super.onMeasure(MeasureSpec.makeMeasureSpec(ancho, MeasureSpec.EXACTLY), MeasureSpec.makeMeasureSpec(alto, MeasureSpec.EXACTLY));
    }

    void flechas(boolean ant, boolean sig) {
        anterior.setVisibility(ant && !generando ? VISIBLE : GONE);
        siguiente.setVisibility(sig && !generando ? VISIBLE : GONE);
    }

    boolean conImagen() { return conImagen; }

    /** Vuelve al recuadro vacío. */
    void limpiar() {
        conImagen = false;
        if (aparicion != null) { aparicion.cancel(); aparicion = null; }
        imagen.animate().cancel();
        imagen.revelar(null, 1);
        imagen.setImageDrawable(null);
        imagen.setVisibility(GONE);
        vacio.setVisibility(generando ? GONE : VISIBLE);
        flechas(false, false);
    }

    /** Muestra u oculta la capa de generación con su título y avance (negativo = indeterminado). */
    void generando(boolean activo, String titulo, float avance) {
        boolean antes = generando;
        generando = activo;
        if (activo) {
            capa.animate().cancel();
            capa.setAlpha(1f); capa.setScaleX(1f); capa.setScaleY(1f);
            capa.estado(titulo, avance);
            if (capa.getVisibility() != VISIBLE) {
                capa.setVisibility(VISIBLE);
                if (!"ninguna".equals(estilo)) {
                    capa.setAlpha(0f); capa.setScaleX(.98f); capa.setScaleY(.98f);
                    capa.animate().alpha(1).scaleX(1).scaleY(1).setDuration(400).start();
                }
            }
            vacio.setVisibility(GONE);
            anterior.setVisibility(GONE);
            siguiente.setVisibility(GONE);
        } else if (antes && capa.getVisibility() == VISIBLE) {
            if ("ninguna".equals(estilo)) capa.setVisibility(GONE);
            else capa.animate().alpha(0).scaleX(1.045f).scaleY(1.045f).setDuration(460)
                    .setInterpolator(new PathInterpolator(.4f, 0f, .2f, 1f)).withEndAction(() -> {
                        if (!generando) capa.setVisibility(GONE);
                    }).start();
            vacio.setVisibility(conImagen ? GONE : VISIBLE);
        } else if (!activo) {
            capa.setVisibility(GONE);
            vacio.setVisibility(conImagen ? GONE : VISIBLE);
        }
    }

    /**
     * Pone una imagen. revelar: animación de aparición del estilo y destello. paso: −1/1 entra deslizándose
     * desde ese lado (cambio dentro del lote); 0 sin deslizamiento.
     */
    void mostrar(Bitmap b, boolean revelar, int paso) {
        boolean habia = conImagen && imagen.getVisibility() == VISIBLE;
        conImagen = true;
        imagen.setImageBitmap(b);
        imagen.setVisibility(VISIBLE);
        vacio.setVisibility(GONE);
        boolean quieto = "ninguna".equals(estilo);
        imagen.animate().cancel();
        // La aparición anterior seguía escribiendo alfa/escala/recorte sobre la imagen nueva.
        if (aparicion != null) { aparicion.cancel(); aparicion = null; }
        imagen.setTranslationX(0); imagen.setTranslationY(0); imagen.setScaleX(1); imagen.setScaleY(1); imagen.setRotation(0); imagen.setAlpha(1f);
        imagen.revelar(null, 1);
        if (quieto) return;
        if (paso != 0 && habia) {
            imagen.setTranslationX(paso * getWidth() * 0.09f);
            imagen.setScaleX(.985f); imagen.setScaleY(.985f); imagen.setAlpha(.25f);
            imagen.animate().translationX(0).scaleX(1).scaleY(1).alpha(1).setDuration(300)
                    .setInterpolator(new PathInterpolator(.2f, .8f, .2f, 1f)).start();
        } else if (revelar) {
            aparecer();
            if (!"minimal".equals(estilo)) luz.destello("orbita".equals(estilo));
        }
    }

    private void aparecer() {
        PathInterpolator curva = new PathInterpolator(.22f, .8f, .24f, 1f);
        ValueAnimator a = ValueAnimator.ofFloat(0, 1);
        aparicion = a;
        a.setInterpolator(curva);
        switch (estilo) {
            case "aurora":
                a.setDuration(1050);
                a.addUpdateListener(v -> {
                    float f = (float) v.getAnimatedValue();
                    imagen.setAlpha(Math.min(1, f / 0.3f));
                    float s = 1.07f - 0.07f * f;
                    imagen.setScaleX(s); imagen.setScaleY(s);
                    imagen.revelar("circulo", f);
                });
                break;
            case "orbita":
                a.setDuration(700);
                a.addUpdateListener(v -> {
                    float f = (float) v.getAnimatedValue();
                    float s = f < 0.55f ? .86f + (1.012f - .86f) * (f / .55f) : 1.012f - 0.012f * ((f - .55f) / .45f);
                    imagen.setScaleX(s); imagen.setScaleY(s);
                    imagen.setRotation(f < .55f ? -2 * (1 - f / .55f) : 0);
                    imagen.setAlpha(Math.min(1, f / .55f));
                });
                break;
            case "particulas":
                a.setDuration(800);
                a.addUpdateListener(v -> {
                    float f = (float) v.getAnimatedValue();
                    imagen.setAlpha(.4f + .6f * f);
                    imagen.revelar("barrido", f);
                });
                break;
            default:
                a.setDuration(450);
                a.addUpdateListener(v -> {
                    float f = (float) v.getAnimatedValue();
                    imagen.setAlpha(f);
                    imagen.setTranslationY(8 * d * (1 - f));
                });
                break;
        }
        a.start();
    }

    /** Recuadro vacío con borde y el resplandor violeta de arriba; late mientras se genera. */
    private final class FondoVacio extends android.graphics.drawable.Drawable {
        private final Paint relleno = new Paint(Paint.ANTI_ALIAS_FLAG), linea = new Paint(Paint.ANTI_ALIAS_FLAG), brillo = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final RectF r = new RectF();
        FondoVacio() {
            relleno.setColor(Estilo.TARJETA);
            linea.setStyle(Paint.Style.STROKE);
            linea.setStrokeWidth(d);
            linea.setColor(Estilo.BORDE);
        }
        @Override protected void onBoundsChange(android.graphics.Rect b) {
            r.set(b.left + d / 2, b.top + d / 2, b.right - d / 2, b.bottom - d / 2);
            brillo.setShader(new RadialGradient(b.exactCenterX(), b.top, Math.max(1, b.width() * 1.2f),
                    new int[]{0x188b5cf6, 0x00000000}, new float[]{0f, .6f}, Shader.TileMode.CLAMP));
        }
        @Override public void draw(Canvas canvas) {
            canvas.drawRoundRect(r, 22 * d, 22 * d, relleno);
            canvas.drawRoundRect(r, 22 * d, 22 * d, brillo);
            canvas.drawRoundRect(r, 22 * d, 22 * d, linea);
        }
        @Override public void setAlpha(int a) { }
        @Override public void setColorFilter(android.graphics.ColorFilter f) { }
        @Override public int getOpacity() { return android.graphics.PixelFormat.TRANSLUCENT; }
    }

    /** Imagen con recorte animable: círculo que se abre (aurora) o barrido de izquierda a derecha (partículas). */
    private static final class Revela extends ImageView {
        private String modo;
        private float f = 1;
        private final Path camino = new Path();
        Revela(Context c) { super(c); }
        void revelar(String modo, float f) { this.modo = modo; this.f = f; invalidate(); }
        @Override protected void onDraw(Canvas canvas) {
            if (modo == null || f >= 1) { super.onDraw(canvas); return; }
            float w = getWidth(), h = getHeight();
            canvas.save();
            if ("circulo".equals(modo)) {
                float base = (float) Math.sqrt((w * w + h * h) / 2);
                float r = base * (0.06f + (0.75f - 0.06f) * f);
                float cy = h * (0.42f + 0.08f * f);
                camino.reset();
                camino.addCircle(w / 2, cy, r, Path.Direction.CW);
                canvas.clipPath(camino);
            } else canvas.clipRect(0, 0, w * f, h);
            super.onDraw(canvas);
            canvas.restore();
        }
    }

    /** Destello al revelar: onda de luz desde el centro y una franja que cruza la imagen. */
    private final class Luz extends View {
        private final Paint onda = new Paint(Paint.ANTI_ALIAS_FLAG), franja = new Paint(Paint.ANTI_ALIAS_FLAG);
        private long desde = -1;
        private boolean aro;
        // Degradados creados una vez: cada cuadro solo cambia su matriz.
        private final RadialGradient radial = new RadialGradient(0, 0, 1, new int[]{0xbfffffff, 0x61c4a7ff, 0x008b5cf6},
                new float[]{0f, .38f, .7f}, Shader.TileMode.CLAMP);
        private LinearGradient lineal;
        private final android.graphics.Matrix matriz = new android.graphics.Matrix();
        Luz(Context c) { super(c); }

        @Override protected void onSizeChanged(int w, int h, int ow, int oh) {
            lineal = new LinearGradient(0, 0, Math.max(1, w * 0.55f), 0, new int[]{0x00ffffff, 0x6bffffff, 0x00ffffff}, null, Shader.TileMode.CLAMP);
        }

        void destello(boolean aro) {
            this.aro = aro;
            desde = android.os.SystemClock.uptimeMillis();
            invalidate();
        }

        @Override protected void onDraw(Canvas canvas) {
            if (desde < 0) return;
            long t = android.os.SystemClock.uptimeMillis() - desde;
            float w = getWidth(), h = getHeight();
            if (t > 1400) { desde = -1; return; }
            float f1 = Math.min(1, t / 1000f);
            float e1 = 1 - (1 - f1) * (1 - f1) * (1 - f1);
            float r = w * 0.19f * (0.15f + 4.05f * e1);
            if (aro) {
                onda.setShader(null);
                onda.setStyle(Paint.Style.STROKE);
                onda.setStrokeWidth(2 * d);
                onda.setColor(Color.argb(Math.round(217 * (1 - f1)), 103, 232, 249));
                canvas.drawCircle(w / 2, h * 0.45f, r, onda);
            } else if (f1 < 1) {
                onda.setStyle(Paint.Style.FILL);
                matriz.setScale(Math.max(1, r), Math.max(1, r));
                matriz.postTranslate(w / 2, h * 0.45f);
                radial.setLocalMatrix(matriz);
                onda.setShader(radial);
                onda.setAlpha(Math.round(242 * (1 - f1)));
                canvas.drawCircle(w / 2, h * 0.45f, r, onda);
            }
            long t2 = t - 280;
            if (t2 > 0 && t2 < 1100) {
                float f2 = t2 / 1100f;
                f2 = 1 - (1 - f2) * (1 - f2);
                float ancho = w * 0.55f;
                float x = -1.3f * ancho + f2 * (2.6f * ancho + 1.3f * ancho);
                canvas.save();
                canvas.translate(x, 0);
                canvas.skew((float) Math.tan(Math.toRadians(14)), 0);
                if (lineal == null) onSizeChanged(getWidth(), getHeight(), 0, 0);
                franja.setShader(lineal);
                franja.setAlpha(Math.round(255 * (0.9f - 0.4f * f2)));
                canvas.drawRect(-h * 0.3f, -h * 0.1f, ancho, h * 1.1f, franja);
                canvas.restore();
            }
            postInvalidateOnAnimation();
        }
    }
}
