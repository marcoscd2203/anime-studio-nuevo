package studio.nuevo;

import android.animation.ObjectAnimator;
import android.animation.ValueAnimator;
import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.graphics.RectF;
import android.view.Gravity;
import android.view.View;
import android.view.animation.LinearInterpolator;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

/** Pantalla sin conexión (como sin-conexion.html): buscando con círculo que gira, o tarjeta con consejos y botones. */
final class SinConexionNativa extends ScrollView {
    // Reintentos cada vez más espaciados (15 s → 2 min); se reinicia tras 10 min sin fallos.
    private static int fallosSeguidos;
    private static long ultimoFallo;
    private TextView cuenta;
    private long hasta;
    private Runnable reintento;
    private final Runnable tic = new Runnable() {
        @Override public void run() {
            long falta = Math.max(0, hasta - android.os.SystemClock.uptimeMillis());
            int seg = (int) Math.ceil(falta / 1000.0);
            if (seg <= 0) { cuenta.setText("Reintentando…"); reintento.run(); return; }
            cuenta.setText(seg >= 60 ? String.format(java.util.Locale.ROOT, "Nuevo intento en %d:%02d", seg / 60, seg % 60)
                    : "Nuevo intento en " + seg + " s");
            cuenta.postDelayed(this, 1000 - (falta % 1000));
        }
    };

    SinConexionNativa(Inicio inicio, String motivo, String nombrePc, String version, Runnable reintentar, Runnable cambiar) {
        super(inicio);
        Context c = inicio;
        setFillViewport(true);
        setBackground(new VinculacionNativa.Fondo());
        LinearLayout col = Estilo.columna(c);
        col.setGravity(Gravity.CENTER_HORIZONTAL);
        col.setPadding(Estilo.dp(c, 18), Estilo.dp(c, 40), Estilo.dp(c, 18), Estilo.dp(c, 24));
        addView(col, new LayoutParams(-1, -1));
        LinearLayout main = Estilo.columna(c);
        col.addView(main, new LinearLayout.LayoutParams(Math.min(Estilo.dp(c, 420), getResources().getDisplayMetrics().widthPixels - Estilo.dp(c, 36)), 0, 1));

        boolean buscando = "buscando".equals(motivo);
        boolean reciente = VinculacionNativa.heroReciente();
        Logo logo = VinculacionNativa.hero(c, main);
        logo.latiendo(buscando);
        main.addView(VinculacionNativa.titulo(c));
        TextView sub = Estilo.texto(c, nombrePc == null || nombrePc.isEmpty() ? "Conectando con la PC" : "PC: " + nombrePc, 14,
                VinculacionNativa.SUAVE, Estilo.NORMAL);
        sub.setGravity(Gravity.CENTER);
        LinearLayout.LayoutParams ps = Estilo.arriba(c, 6);
        ps.bottomMargin = Estilo.dp(c, 26);
        main.addView(sub, ps);

        LinearLayout t = VinculacionNativa.tarjeta(c);
        main.addView(t, new LinearLayout.LayoutParams(-1, -2));
        if (buscando) {
            Giro giro = new Giro(c);
            LinearLayout.LayoutParams pg = new LinearLayout.LayoutParams(Estilo.dp(c, 28), Estilo.dp(c, 28));
            pg.gravity = Gravity.CENTER_HORIZONTAL;
            pg.bottomMargin = Estilo.dp(c, 14);
            t.addView(giro, pg);
            TextView p = VinculacionNativa.parrafo(c, "Buscando la PC por Wi‑Fi y por internet…");
            p.setGravity(Gravity.CENTER);
            t.addView(p);
        } else {
            boolean bloqueo = "bloqueo".equals(motivo);
            t.addView(Estilo.texto(c, bloqueo ? "Conexión bloqueada unos minutos" : "Sin conexión con la PC", 18, VinculacionNativa.TEXTO, Estilo.NEGRITA));
            t.addView(VinculacionNativa.parrafo(c, bloqueo
                    ? "La PC recibió varios códigos incorrectos desde este teléfono. Esperá cinco minutos y reintentá."
                    : "La app vuelve a intentar sola cuando cambia la red."), Estilo.arriba(c, 6));
            if (!bloqueo) {
                String[] consejos = {"Anime Studio Nuevo tiene que estar abierto en la PC (puede quedar en la bandeja).",
                        "En casa, el teléfono y la PC tienen que estar en el mismo Wi‑Fi.",
                        "Fuera de casa hace falta la dirección por internet (Tailscale u otra HTTPS)."};
                for (String x : consejos) {
                    LinearLayout f = Estilo.fila(c);
                    f.setGravity(Gravity.TOP);
                    f.addView(VinculacionNativa.parrafo(c, "•"));
                    f.addView(VinculacionNativa.parrafo(c, x), Estilo.peso(c, 8));
                    t.addView(f, Estilo.arriba(c, 6));
                }
            }
            TextView r = VinculacionNativa.boton(c, "Reintentar ahora", false);
            r.setOnClickListener(v -> { cuenta.removeCallbacks(tic); reintentar.run(); });
            t.addView(r, Estilo.margen(c, -1, -2, 14, 0));
            // Reintento automático con cuenta regresiva: 15 s, o 5 min si la PC bloqueó los intentos.
            cuenta = Estilo.texto(c, "", 13, VinculacionNativa.SUAVE, Estilo.NORMAL);
            cuenta.setGravity(Gravity.CENTER);
            t.addView(cuenta, Estilo.arriba(c, 8));
            reintento = reintentar;
            long ahora = android.os.SystemClock.uptimeMillis();
            if (ahora - ultimoFallo > 600_000) fallosSeguidos = 0;
            ultimoFallo = ahora;
            long espera = bloqueo ? 300_000 : Math.min(120_000, 15_000L << Math.min(3, fallosSeguidos++));
            hasta = ahora + espera;
            TextView cb = VinculacionNativa.boton(c, "Cambiar conexión", true);
            cb.setOnClickListener(v -> cambiar.run());
            t.addView(cb, Estilo.margen(c, -1, -2, 14, 0));
        }
        if (version != null && !version.isEmpty()) col.addView(VinculacionNativa.pie(c, "Versión " + version), Estilo.arriba(c, 24));
        // La tarjeta entra suave; si la pantalla anterior ya tenía el logo, no se repite la cascada completa.
        View[] cascada = reciente ? new View[]{t} : new View[]{main.getChildAt(1), sub, t};
        for (int i = 0; i < cascada.length; i++) {
            View v = cascada[i];
            v.setAlpha(0f);
            v.setTranslationY(Estilo.dp(c, i == cascada.length - 1 ? 28 : 16));
            v.animate().alpha(1f).translationY(0).setStartDelay((reciente ? 0 : 160) + i * 90L).setDuration(420)
                    .setInterpolator(new android.view.animation.DecelerateInterpolator(2f)).start();
        }
    }

    @Override protected void onAttachedToWindow() {
        super.onAttachedToWindow();
        if (cuenta != null) tic.run();
    }

    @Override protected void onDetachedFromWindow() {
        if (cuenta != null) cuenta.removeCallbacks(tic);
        VinculacionNativa.marcarHero();
        super.onDetachedFromWindow();
    }

    /** .giro: círculo de 28 dp con borde de 3 dp y el arco superior violeta, girando. */
    private static final class Giro extends View {
        private final Paint fondo = new Paint(Paint.ANTI_ALIAS_FLAG), arco = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final RectF caja = new RectF();
        Giro(Context c) {
            super(c);
            float t = Estilo.dp(c, 3);
            fondo.setStyle(Paint.Style.STROKE);
            fondo.setStrokeWidth(t);
            fondo.setColor(VinculacionNativa.BORDE);
            arco.setStyle(Paint.Style.STROKE);
            arco.setStrokeWidth(t);
            arco.setColor(Estilo.VIOLETA);
            giro = ObjectAnimator.ofFloat(this, "rotation", 0, 360);
            giro.setDuration(900);
            giro.setRepeatCount(ValueAnimator.INFINITE);
            giro.setInterpolator(new LinearInterpolator());
        }
        private final ObjectAnimator giro;
        // Solo gira mientras está en pantalla: al salir se frena y no retiene la vista.
        @Override protected void onAttachedToWindow() { super.onAttachedToWindow(); giro.start(); }
        @Override protected void onDetachedFromWindow() { giro.cancel(); super.onDetachedFromWindow(); }
        @Override protected void onDraw(Canvas canvas) {
            float m = fondo.getStrokeWidth() / 2;
            caja.set(m, m, getWidth() - m, getHeight() - m);
            canvas.drawOval(caja, fondo);
            canvas.drawArc(caja, -135, 90, false, arco);
        }
    }
}
