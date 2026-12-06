package studio.nuevo;

import android.os.Handler;
import android.os.Looper;
import android.view.View;
import android.widget.EditText;
import android.widget.TextView;

import org.json.JSONArray;
import org.json.JSONObject;

import java.util.function.Consumer;

/** Autocompletado de nombres de personaje: chips debajo del campo con las fichas propias y los personajes de
 *  Danbooru más conocidos (GET /api/sugerencias). Tocar uno lo escribe en el campo y avisa a {@code elegido}. */
final class Sugerencias {
    private Sugerencias() {}

    static View enganchar(EstudioNativo e, EditText campo, Consumer<String> elegido) {
        Capas.Flujo chips = new Capas.Flujo(campo.getContext(), Estilo.dp(campo.getContext(), 6));
        chips.setVisibility(View.GONE);
        Handler h = new Handler(Looper.getMainLooper());
        final String[] pedido = {""}, puesto = {null};
        Runnable pedir = () -> {
            String q = campo.getText().toString().trim();
            pedido[0] = q;
            e.api.get("/api/sugerencias?q=" + EstudioNativo.enc(q), (r, b, x) -> {
                if (!q.equals(pedido[0]) || !q.equals(campo.getText().toString().trim())) return;   // llegó tarde
                chips.removeAllViews();
                JSONArray lista = x == null || r == null ? null : r.optJSONArray("personajes");
                for (int i = 0; lista != null && i < Math.min(lista.length(), 8); i++) {
                    JSONObject p = lista.optJSONObject(i);
                    if (p == null) continue;
                    String nombre = p.optString("nombre");
                    TextView chip = Estilo.chip(campo.getContext(), nombre, "tu ficha".equals(p.optString("detalle")));
                    chip.setOnClickListener(v -> {
                        puesto[0] = nombre;
                        campo.setText(nombre);
                        campo.setSelection(nombre.length());
                        chips.setVisibility(View.GONE);
                        if (elegido != null) elegido.accept(nombre);
                    });
                    chips.addView(chip);
                }
                chips.setVisibility(chips.getChildCount() > 0 ? View.VISIBLE : View.GONE);
            });
        };
        campo.addTextChangedListener(new PantallaCrear.Cambio(() -> {
            h.removeCallbacks(pedir);
            String q = campo.getText().toString().trim();
            if (q.equals(puesto[0])) return;   // lo escribió un chip: no volver a sugerir
            if (!campo.hasFocus()) return;     // texto puesto por la app (cargar un dataset), no escrito
            puesto[0] = null;
            if (q.length() < 2) { pedido[0] = ""; chips.removeAllViews(); chips.setVisibility(View.GONE); return; }
            h.postDelayed(pedir, 350);
        }));
        return chips;
    }
}
