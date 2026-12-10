package studio.nuevo;

import android.content.Context;
import android.graphics.Rect;
import android.view.View;
import android.view.ViewGroup;

/**
 * Grilla de columnas iguales (grid-template-columns: repeat(auto-fill, minmax(min, 1fr))).
 * Cada celda puede implementar Diferida: se carga al acercarse a la pantalla y se libera al alejarse.
 */
final class Rejilla extends ViewGroup {
    interface Diferida {
        void cargar();
        void liberar();
    }

    /** Modo reciclado (celdas de proporción fija): solo existen las celdas cerca de la pantalla y se reutilizan. */
    interface Adaptador {
        View crear();
        void enlazar(View celda, int indice);
    }

    private Adaptador adaptador;
    private int cantidad, celda, alto;
    private final android.util.SparseArray<View> activas = new android.util.SparseArray<>();
    private final java.util.ArrayList<View> libres = new java.util.ArrayList<>();

    private final int hueco;
    private int minimo;
    private final float proporcion;
    private int columnas = 3;
    private final Rect visible = new Rect();

    /** proporcion: alto/ancho de la celda; 0 = alto propio de cada celda (se usa el mayor de la fila). */
    Rejilla(Context c, float minimoDp, float huecoDp, float proporcion) {
        super(c);
        this.minimo = Estilo.dp(c, minimoDp);
        this.hueco = Estilo.dp(c, huecoDp);
        this.proporcion = proporcion;
    }

    int columnas() { return columnas; }

    /** Cambia el ancho mínimo de celda (tamaño de miniaturas): se vuelve a medir y las celdas visibles se reenlazan. */
    void minimo(float dp) {
        int nuevo = Estilo.dp(getContext(), dp);
        if (nuevo == minimo) return;
        minimo = nuevo;
        cantidad(cantidad, true);
    }

    void reciclar(Adaptador a) { adaptador = a; }

    int cantidad() { return cantidad; }

    /** Cambia la cantidad de celdas; con reenlazar, las visibles se vuelven a llenar (lista nueva). */
    void cantidad(int n, boolean reenlazar) {
        cantidad = Math.max(0, n);
        for (int k = activas.size() - 1; k >= 0; k--) {
            int i = activas.keyAt(k);
            if (reenlazar || i >= cantidad) { View v = activas.valueAt(k); activas.removeAt(k); soltar(v); }
        }
        requestLayout();
        revisar();
    }

    /** Celda enlazada en ese índice (o null si no está cerca de la pantalla). */
    View activa(int i) { return activas.get(i); }

    /** Rectángulo en pantalla de la celda i, calculado aunque todavía no esté enlazada. */
    boolean rectCelda(int i, Rect out) {
        if (adaptador == null || celda <= 0 || i < 0 || i >= cantidad || !isShown()) return false;
        getLocationOnScreen(pos);
        int x = pos[0] + (i % columnas) * (celda + hueco), y = pos[1] + (i / columnas) * (alto + hueco);
        out.set(x, y, x + celda, y + alto);
        return true;
    }

    void paraActivas(java.util.function.Consumer<View> accion) {
        for (int k = 0; k < activas.size(); k++) accion.accept(activas.valueAt(k));
    }

    private void soltar(View v) {
        if (v instanceof Diferida) ((Diferida) v).liberar();
        v.setVisibility(INVISIBLE);
        libres.add(v);
    }

    private void colocar(View v, int i) {
        int x = (i % columnas) * (celda + hueco), y = (i / columnas) * (alto + hueco);
        if (v.getMeasuredWidth() != celda || v.getMeasuredHeight() != alto)
            v.measure(MeasureSpec.makeMeasureSpec(celda, MeasureSpec.EXACTLY), MeasureSpec.makeMeasureSpec(alto, MeasureSpec.EXACTLY));
        v.layout(x, y, x + celda, y + alto);
    }

    @Override protected void onMeasure(int wSpec, int hSpec) {
        int ancho = MeasureSpec.getSize(wSpec);
        columnas = Math.max(1, (ancho + hueco) / (minimo + hueco));
        if (adaptador != null) {
            celda = (ancho - hueco * (columnas - 1)) / columnas;
            alto = Math.round(celda * proporcion);
            int ws = MeasureSpec.makeMeasureSpec(celda, MeasureSpec.EXACTLY), hs = MeasureSpec.makeMeasureSpec(alto, MeasureSpec.EXACTLY);
            for (int i = 0; i < getChildCount(); i++) getChildAt(i).measure(ws, hs);
            int filas = (cantidad + columnas - 1) / columnas;
            setMeasuredDimension(ancho, filas == 0 ? 0 : filas * alto + (filas - 1) * hueco);
            return;
        }
        int celda = (ancho - hueco * (columnas - 1)) / columnas;
        int y = 0, fila = 0, altoFila = 0, enFila = 0;
        for (int i = 0; i < getChildCount(); i++) {
            View v = getChildAt(i);
            if (v.getVisibility() == GONE) continue;
            int hs = proporcion > 0 ? MeasureSpec.makeMeasureSpec(Math.round(celda * proporcion), MeasureSpec.EXACTLY)
                    : MeasureSpec.makeMeasureSpec(0, MeasureSpec.UNSPECIFIED);
            v.measure(MeasureSpec.makeMeasureSpec(celda, MeasureSpec.EXACTLY), hs);
            altoFila = Math.max(altoFila, v.getMeasuredHeight());
            if (++enFila == columnas) { y += altoFila + hueco; altoFila = 0; enFila = 0; fila++; }
        }
        if (enFila > 0) y += altoFila; else if (y > 0) y -= hueco;
        setMeasuredDimension(ancho, y);
    }

    @Override protected void onLayout(boolean cambio, int l, int t, int r, int b) {
        if (adaptador != null) {
            for (int k = 0; k < activas.size(); k++) colocar(activas.valueAt(k), activas.keyAt(k));
            revisar();
            return;
        }
        int ancho = r - l;
        int celda = (ancho - hueco * (columnas - 1)) / columnas;
        int x = 0, y = 0, altoFila = 0, enFila = 0;
        for (int i = 0; i < getChildCount(); i++) {
            View v = getChildAt(i);
            if (v.getVisibility() == GONE) continue;
            int alto = proporcion > 0 ? Math.round(celda * proporcion) : v.getMeasuredHeight();
            v.layout(x, y, x + celda, y + alto);
            altoFila = Math.max(altoFila, alto);
            if (++enFila == columnas) { x = 0; y += altoFila + hueco; altoFila = 0; enFila = 0; }
            else x += celda + hueco;
        }
        revisar();
    }

    private final int[] pos = new int[2];
    private static final int[] POS = new int[2];   // solo hilo principal
    private boolean pendiente;
    private final Runnable revisarAhora = () -> { pendiente = false; revisarYa(); };

    /** Carga las celdas cercanas a lo visible (±1 pantalla) y libera las que están a más de 3 pantallas.
     *  Se llama en cada desplazamiento: se junta en una sola pasada por cuadro. */
    void revisar() {
        if (pendiente) return;
        pendiente = true;
        postOnAnimation(revisarAhora);
    }

    private void revisarYa() {
        if (!getGlobalVisibleRect(visible) && !isShown()) return;
        getLocationOnScreen(pos);
        int pantalla = getResources().getDisplayMetrics().heightPixels;
        if (adaptador != null) { enlazarCercanas(pos[1], pantalla); return; }
        recorrer(this, pos[1], pantalla);
    }

    /** Enlaza las celdas entre una pantalla arriba y dos abajo; las demás vuelven a la reserva. */
    private void enlazarCercanas(int y0, int pantalla) {
        int paso = alto + hueco;
        if (paso <= 0 || celda <= 0) return;
        int filas = (cantidad + columnas - 1) / columnas;
        int f0 = Math.max(0, (-y0 - pantalla) / paso);
        int f1 = Math.min(filas - 1, Math.max(-1, (-y0 + 2 * pantalla) / paso));
        int i0 = f0 * columnas, i1 = Math.min(cantidad, (f1 + 1) * columnas);
        for (int k = activas.size() - 1; k >= 0; k--) {
            int i = activas.keyAt(k);
            if (i < i0 || i >= i1) { View v = activas.valueAt(k); activas.removeAt(k); soltar(v); }
        }
        for (int i = i0; i < i1; i++) {
            if (activas.get(i) != null) continue;
            View v;
            if (libres.isEmpty()) { v = adaptador.crear(); addViewInLayout(v, -1, generateDefaultLayoutParams(), true); }
            else v = libres.remove(libres.size() - 1);
            adaptador.enlazar(v, i);
            v.setVisibility(VISIBLE);
            activas.put(i, v);
            colocar(v, i);
            if (v instanceof Diferida) ((Diferida) v).cargar();
        }
        invalidate();
    }

    private static void recorrer(ViewGroup g, int y0, int pantalla) {
        for (int i = 0, n = g.getChildCount(); i < n; i++) {
            View v = g.getChildAt(i);
            if (!(v instanceof Diferida) || v.getVisibility() == GONE) continue;
            int arriba = y0 + v.getTop(), abajo = y0 + v.getBottom();
            if (abajo > -pantalla && arriba < pantalla * 2) ((Diferida) v).cargar();
            else if (abajo < -pantalla * 3 || arriba > pantalla * 4) ((Diferida) v).liberar();
        }
    }

    /** Misma carga diferida para una lista común (p. ej. dentro de una hoja). */
    static void revisarLista(ViewGroup lista) {
        if (!lista.isShown()) return;
        int[] p = POS;
        lista.getLocationOnScreen(p);
        recorrer(lista, p[1], lista.getResources().getDisplayMetrics().heightPixels);
    }

    /** Revisa la lista al dibujarse y en cada desplazamiento de su ventana mientras esté adjunta. */
    static void diferir(ViewGroup lista) {
        android.view.ViewTreeObserver.OnScrollChangedListener oyente = () -> revisarLista(lista);
        lista.addOnAttachStateChangeListener(new OnAttachStateChangeListener() {
            @Override public void onViewAttachedToWindow(View v) {
                v.getViewTreeObserver().addOnScrollChangedListener(oyente);
                v.post(() -> revisarLista(lista));
            }
            @Override public void onViewDetachedFromWindow(View v) { v.getViewTreeObserver().removeOnScrollChangedListener(oyente); }
        });
    }
}
