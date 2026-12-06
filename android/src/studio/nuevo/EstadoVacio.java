package studio.nuevo;

import android.content.Context;
import android.view.Gravity;
import android.view.View;
import android.widget.LinearLayout;
import android.widget.TextView;

/** Estado vacío de una lista: dibujo en círculo, título, explicación y una acción opcional. */
final class EstadoVacio extends LinearLayout {
    private final TextView icono, titulo, detalle, accion;

    EstadoVacio(Context c) {
        super(c);
        setOrientation(VERTICAL);
        setGravity(Gravity.CENTER_HORIZONTAL);
        setPadding(Estilo.dp(c, 24), Estilo.dp(c, 40), Estilo.dp(c, 24), Estilo.dp(c, 30));
        setVisibility(GONE);
        icono = Estilo.texto(c, "", 34, Estilo.TEXTO, Estilo.NORMAL);
        icono.setGravity(Gravity.CENTER);
        icono.setBackground(Estilo.borde(Estilo.alfa(Estilo.VIOLETA, .12f), Estilo.alfa(Estilo.VIOLETA, .35f), Estilo.dp(c, 1), Estilo.dp(c, 40)));
        addView(icono, new LayoutParams(Estilo.dp(c, 80), Estilo.dp(c, 80)));
        titulo = Estilo.texto(c, "", 16, Estilo.TEXTO, Estilo.NEGRITA);
        titulo.setGravity(Gravity.CENTER);
        addView(titulo, Estilo.arriba(c, 14));
        detalle = Estilo.texto(c, "", 13, Estilo.SUAVE, Estilo.NORMAL);
        detalle.setGravity(Gravity.CENTER);
        addView(detalle, Estilo.arriba(c, 6));
        accion = Estilo.secundario(c, "");
        addView(accion, Estilo.arriba(c, 16));
    }

    /** Muestra el estado; accion null = sin botón. Entra con un fundido solo si estaba oculto. */
    void mostrar(String ic, String tit, String det, String acc, Runnable hacer) {
        boolean nuevo = getVisibility() != VISIBLE;
        icono.setText(ic);
        titulo.setText(tit);
        detalle.setText(det == null ? "" : det);
        detalle.setVisibility(det == null || det.isEmpty() ? GONE : VISIBLE);
        accion.setVisibility(acc == null ? GONE : VISIBLE);
        if (acc != null) { accion.setText(acc); accion.setOnClickListener(v -> hacer.run()); }
        setVisibility(VISIBLE);
        if (nuevo) {
            animate().cancel();
            setAlpha(0f);
            setTranslationY(Estilo.dp(getContext(), 12));
            animate().alpha(1).translationY(0).setDuration(320).start();
        }
    }

    void ocultar() { animate().cancel(); setAlpha(1f); setTranslationY(0); setVisibility(GONE); }
}
