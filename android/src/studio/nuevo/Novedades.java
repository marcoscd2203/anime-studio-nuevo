package studio.nuevo;

import android.content.Context;
import android.content.SharedPreferences;
import android.content.pm.PackageInfo;
import android.view.View;
import android.widget.LinearLayout;
import android.widget.TextView;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.util.ArrayList;

/**
 * Aviso de novedades: la primera vez que se abre una versión nueva de la app muestra lo que cambió
 * (assets/novedades.json, una entrada por versión, la más nueva primero). También se abre desde el menú del logo.
 */
final class Novedades {
    private static final String CLAVE = "novedades_vistas";
    /** Como mucho estas versiones juntas, si alguien saltea varias actualizaciones. */
    private static final int MAX_VERSIONES = 4;

    private Novedades() { }

    /** Lista de versiones del archivo empaquetado; vacía si falta o no se puede leer. */
    static JSONArray leer(Context c) {
        try (InputStream in = c.getAssets().open("novedades.json")) {
            ByteArrayOutputStream b = new ByteArrayOutputStream();
            byte[] buf = new byte[8192];
            int n;
            while ((n = in.read(buf)) > 0) b.write(buf, 0, n);
            JSONArray v = new JSONObject(b.toString("UTF-8")).optJSONArray("versiones");
            return v == null ? new JSONArray() : v;
        } catch (Exception error) {
            return new JSONArray();
        }
    }

    /**
     * Al abrir la app: si se actualizó desde la última vez, muestra las novedades de las versiones nuevas.
     * Una instalación desde cero no muestra nada (todo es nuevo); solo se anota la versión.
     */
    static void alAbrir(Context c, SharedPreferences prefs, Capas capas) {
        long actual = Actualizador.codigoActual(c);
        long vistas = prefs.getLong(CLAVE, 0);
        if (vistas >= actual) return;
        prefs.edit().putLong(CLAVE, actual).apply();
        if (vistas == 0 && !actualizada(c)) return;
        ArrayList<JSONObject> nuevas = new ArrayList<>();
        JSONArray todas = leer(c);
        for (int i = 0; i < todas.length() && nuevas.size() < MAX_VERSIONES; i++) {
            JSONObject v = todas.optJSONObject(i);
            if (v != null && v.optLong("codigo") > vistas && v.optLong("codigo") <= actual) nuevas.add(v);
        }
        if (!nuevas.isEmpty()) mostrar(c, capas, nuevas, true);
    }

    /** Desde el menú: las novedades de las últimas versiones, aunque ya se hayan visto. */
    static void abrir(Context c, Capas capas) {
        ArrayList<JSONObject> v = new ArrayList<>();
        JSONArray todas = leer(c);
        for (int i = 0; i < todas.length() && v.size() < MAX_VERSIONES; i++) if (todas.optJSONObject(i) != null) v.add(todas.optJSONObject(i));
        if (v.isEmpty()) { capas.tostada("No hay novedades anotadas en esta versión."); return; }
        mostrar(c, capas, v, false);
    }

    /** Sin la marca de la primera vez (apps que ya estaban instaladas antes de este aviso): instalada ≠ actualizada. */
    private static boolean actualizada(Context c) {
        try {
            PackageInfo p = c.getPackageManager().getPackageInfo(c.getPackageName(), 0);
            return p.lastUpdateTime - p.firstInstallTime > 60_000;
        } catch (Exception error) {
            return false;
        }
    }

    private static void mostrar(Context c, Capas capas, ArrayList<JSONObject> versiones, boolean recien) {
        ArrayList<View> vistas = new ArrayList<>();
        String primera = versiones.get(0).optString("version");
        TextView titulo = Estilo.texto(c, recien ? "🆕 Novedades de la " + primera : "🆕 Novedades", 19, Estilo.TEXTO, Estilo.NEGRITA);
        vistas.add(titulo);
        if (recien) {
            vistas.add(capas.espacio(4));
            vistas.add(Estilo.nota(c, "La app se actualizó. Esto es lo que cambió:"));
        }
        for (JSONObject v : versiones) {
            vistas.add(capas.espacio(12));
            LinearLayout tarjeta = Estilo.columna(c);
            int p = Estilo.dp(c, 14);
            tarjeta.setPadding(p, Estilo.dp(c, 12), p, Estilo.dp(c, 12));
            tarjeta.setBackground(Estilo.borde(Estilo.alfa(Estilo.VIOLETA, .08f), Estilo.alfa(Estilo.VIOLETA, .35f), Estilo.dp(c, 1), Estilo.dp(c, 14)));
            String fecha = v.optString("fecha");
            tarjeta.addView(Estilo.texto(c, "Versión " + v.optString("version") + (fecha.isEmpty() ? "" : " · " + fecha), 14, Estilo.LILA, Estilo.SEMI));
            JSONArray cambios = v.optJSONArray("cambios");
            if (cambios != null) for (int i = 0; i < cambios.length(); i++) {
                JSONObject cambio = cambios.optJSONObject(i);
                String tituloCambio = cambio == null ? cambios.optString(i) : cambio.optString("titulo");
                String detalle = cambio == null ? "" : cambio.optString("detalle");
                LinearLayout fila = Estilo.fila(c);
                fila.setGravity(android.view.Gravity.TOP);
                TextView punto = Estilo.texto(c, "•", 15, Estilo.VIOLETA_CLARO, Estilo.NEGRITA);
                fila.addView(punto, new LinearLayout.LayoutParams(Estilo.dp(c, 16), -2));
                LinearLayout textos = Estilo.columna(c);
                TextView t = Estilo.texto(c, tituloCambio, 14.5f, Estilo.TEXTO, Estilo.SEMI);
                t.setLineSpacing(0, 1.2f);
                textos.addView(t);
                if (!detalle.isEmpty()) {
                    TextView d = Estilo.texto(c, detalle, 13, Estilo.SUAVE, Estilo.NORMAL);
                    d.setLineSpacing(0, 1.3f);
                    textos.addView(d, Estilo.arriba(c, 2));
                }
                fila.addView(textos, new LinearLayout.LayoutParams(0, -2, 1));
                tarjeta.addView(fila, Estilo.arriba(c, 10));
            }
            vistas.add(tarjeta);
        }
        vistas.add(capas.espacio(14));
        TextView listo = Estilo.boton(c, "Entendido");
        listo.setOnClickListener(x -> capas.cerrarHoja());
        vistas.add(listo);
        capas.hoja(vistas.toArray(new View[0]));
    }
}
