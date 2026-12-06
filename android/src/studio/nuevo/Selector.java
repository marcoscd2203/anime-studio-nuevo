package studio.nuevo;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.graphics.Path;
import android.text.TextUtils;
import android.view.View;
import android.widget.TextView;

import java.util.ArrayList;
import java.util.List;

/** Campo con aspecto de <select>: muestra la opción elegida y abre una hoja con la lista. */
final class Selector extends TextView {
    interface Cambio { void cambio(String valor); }

    private final Capas capas;
    private final ArrayList<String[]> opciones = new ArrayList<>();
    private final Paint flecha = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Path camino = new Path();
    private String valor = "";
    private String titulo = "";
    private String vacio = "—";
    private Cambio cambio;

    Selector(Context c, Capas capas) {
        super(c);
        this.capas = capas;
        setTextSize(15);
        setTextColor(Estilo.TEXTO);
        setTypeface(Estilo.NORMAL);
        setSingleLine(true);
        setEllipsize(TextUtils.TruncateAt.END);
        setIncludeFontPadding(false);
        setPadding(Estilo.dp(c, 12), Estilo.dp(c, 13), Estilo.dp(c, 34), Estilo.dp(c, 13));
        setBackground(Estilo.tocable(Estilo.fondoCampo(c, Estilo.dp(c, 14)), Estilo.dp(c, 14)));
        setClickable(true);
        setFocusable(true);
        flecha.setColor(Estilo.SUAVE);
        flecha.setStyle(Paint.Style.STROKE);
        flecha.setStrokeWidth(Estilo.dp(c, 1.8f));
        flecha.setStrokeCap(Paint.Cap.ROUND);
        flecha.setStrokeJoin(Paint.Join.ROUND);
        setOnClickListener(v -> abrir());
        pintar();
    }

    Selector titulo(String t) { titulo = t; return this; }
    Selector vacio(String t) { vacio = t; pintar(); return this; }
    void alCambiar(Cambio c) { cambio = c; }

    /** Opciones como pares {valor, texto}. Conserva el valor si sigue existiendo. */
    void opciones(List<String[]> lista) {
        opciones.clear();
        opciones.addAll(lista);
        if (indice(valor) < 0) valor = opciones.isEmpty() ? "" : opciones.get(0)[0];
        pintar();
    }

    void opcionesSimples(List<String> lista) {
        ArrayList<String[]> pares = new ArrayList<>();
        for (String s : lista) pares.add(new String[]{s, s});
        opciones(pares);
    }

    int cantidad() { return opciones.size(); }
    String valor() { return valor; }

    String texto() {
        int i = indice(valor);
        return i < 0 ? "" : opciones.get(i)[1];
    }

    /** Elige un valor sin avisar el cambio. Devuelve si existía. */
    boolean poner(String v) {
        if (v == null || indice(v) < 0) return false;
        valor = v;
        pintar();
        return true;
    }

    private int indice(String v) {
        for (int i = 0; i < opciones.size(); i++) if (opciones.get(i)[0].equals(v)) return i;
        return -1;
    }

    private void pintar() {
        String t = texto();
        setText(t.isEmpty() ? vacio : t);
        setTextColor(t.isEmpty() ? Estilo.SUAVE : Estilo.TEXTO);
    }

    @Override public void setEnabled(boolean si) {
        super.setEnabled(si);
        setAlpha(si ? 1f : 0.5f);
    }

    private void abrir() {
        if (opciones.isEmpty()) { capas.tostada("No hay opciones disponibles."); return; }
        Context c = getContext();
        ArrayList<View> vistas = new ArrayList<>();
        if (!titulo.isEmpty()) { vistas.add(Estilo.texto(c, titulo, 18, Estilo.TEXTO, Estilo.NEGRITA)); vistas.add(capas.espacio(6)); }
        for (String[] o : opciones) {
            boolean activa = o[0].equals(valor);
            TextView fila = Estilo.opcion(c, (activa ? "✓  " : "") + o[1], false);
            if (activa) { fila.setTextColor(Estilo.VIOLETA_CLARO); fila.setTypeface(Estilo.SEMI); }
            fila.setOnClickListener(v -> {
                capas.cerrarHoja();
                if (o[0].equals(valor)) return;
                valor = o[0];
                pintar();
                if (cambio != null) cambio.cambio(valor);
            });
            vistas.add(fila);
        }
        capas.hoja(vistas.toArray(new View[0]));
    }

    @Override protected void onDraw(Canvas canvas) {
        super.onDraw(canvas);
        float d = getResources().getDisplayMetrics().density;
        float x = getWidth() - 18 * d, y = getHeight() / 2f;
        camino.reset();
        camino.moveTo(x - 5 * d, y - 2.5f * d);
        camino.lineTo(x, y + 2.5f * d);
        camino.lineTo(x + 5 * d, y - 2.5f * d);
        canvas.drawPath(camino, flecha);
    }
}
