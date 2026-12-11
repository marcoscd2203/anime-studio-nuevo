package studio.nuevo;

import android.content.Context;
import android.content.Intent;
import android.net.Uri;
import android.view.View;
import android.widget.LinearLayout;
import android.widget.TextView;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.util.ArrayList;

/**
 * Créditos (assets/creditos.json, el mismo archivo que usan el programa de PC y el setup): los proyectos, modelos y
 * datos en los que se apoya la app. Se abre desde Ajustes → Acerca de; tocar un crédito abre su página.
 */
final class Creditos {
    private Creditos() { }

    static JSONObject leer(Context c) {
        try (InputStream in = c.getAssets().open("creditos.json")) {
            ByteArrayOutputStream b = new ByteArrayOutputStream();
            byte[] buf = new byte[8192];
            int n;
            while ((n = in.read(buf)) > 0) b.write(buf, 0, n);
            return new JSONObject(b.toString("UTF-8"));
        } catch (Exception error) {
            return new JSONObject();
        }
    }

    static void abrir(Context c, Capas capas) {
        JSONObject datos = leer(c);
        JSONArray grupos = datos.optJSONArray("grupos");
        if (grupos == null || grupos.length() == 0) { capas.tostada("No se encontraron los créditos."); return; }
        ArrayList<View> vistas = new ArrayList<>();
        vistas.add(Estilo.texto(c, "Créditos", 19, Estilo.TEXTO, Estilo.NEGRITA));
        vistas.add(capas.espacio(4));
        vistas.add(Estilo.nota(c, datos.optString("intro")));
        for (int g = 0; g < grupos.length(); g++) {
            JSONObject grupo = grupos.optJSONObject(g);
            if (grupo == null) continue;
            vistas.add(capas.espacio(12));
            LinearLayout tarjeta = Estilo.columna(c);
            int p = Estilo.dp(c, 14);
            tarjeta.setPadding(p, Estilo.dp(c, 12), p, Estilo.dp(c, 12));
            tarjeta.setBackground(Estilo.borde(Estilo.alfa(Estilo.VIOLETA, .08f), Estilo.alfa(Estilo.VIOLETA, .35f), Estilo.dp(c, 1), Estilo.dp(c, 14)));
            tarjeta.addView(Estilo.texto(c, grupo.optString("titulo"), 14, Estilo.LILA, Estilo.SEMI));
            JSONArray items = grupo.optJSONArray("items");
            if (items != null) for (int i = 0; i < items.length(); i++) {
                JSONObject item = items.optJSONObject(i);
                if (item == null) continue;
                LinearLayout fila = Estilo.columna(c);
                String licencia = item.optString("licencia");
                TextView nombre = Estilo.texto(c, item.optString("nombre") + " — " + item.optString("autor"), 14.5f, Estilo.TEXTO, Estilo.SEMI);
                nombre.setLineSpacing(0, 1.2f);
                fila.addView(nombre);
                TextView uso = Estilo.texto(c, item.optString("uso") + (licencia.isEmpty() ? "" : " · " + licencia), 13, Estilo.SUAVE, Estilo.NORMAL);
                uso.setLineSpacing(0, 1.3f);
                fila.addView(uso, Estilo.arriba(c, 2));
                String url = item.optString("url");
                if (url.startsWith("https://")) {
                    fila.setClickable(true);
                    fila.setOnClickListener(v -> {
                        Vibra.toque(v);
                        try {
                            c.startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(url)).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
                        } catch (Exception ignorada) { capas.tostada(url); }
                    });
                }
                tarjeta.addView(fila, Estilo.arriba(c, 10));
            }
            vistas.add(tarjeta);
        }
        vistas.add(capas.espacio(14));
        TextView listo = Estilo.boton(c, "Cerrar");
        listo.setOnClickListener(x -> capas.cerrarHoja());
        vistas.add(listo);
        capas.hoja(vistas.toArray(new View[0]));
    }
}
