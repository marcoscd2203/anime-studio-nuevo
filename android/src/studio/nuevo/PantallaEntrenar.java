package studio.nuevo;

import android.content.Context;
import android.graphics.Typeface;
import android.net.Uri;
import android.text.InputType;
import android.view.View;
import android.widget.CheckBox;
import android.widget.EditText;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.TextView;

import org.json.JSONArray;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.List;
import java.util.function.Consumer;

/** Hoja «Entrenar LoRA»: datasets en la PC, fotos del celular, descripciones y trabajos de entrenamiento. */
final class PantallaEntrenar {
    private static final String[] RANGOS = {"4", "8", "16", "32"};
    private static final String[] RESOLUCIONES = {"384", "448", "512", "640"};
    private static final int MINIMO = 4;

    private final EstudioNativo e;
    private final Context c;

    private JSONObject estado = new JSONObject();
    private JSONArray datasets = new JSONArray();
    private String dataset = "";
    private String ficha = "";
    private String rango = "16", resolucion = "448";
    private boolean pasosTocados, poniendoPasos, baseTocada, poniendoBase;
    private String baseConsulta = "";
    private TextView baseEstado, autoEstado;
    // retrato elegido antes de entrenar: la ficha se crea (o se actualiza) con esa imagen
    private String retratoAuto = "", retratoManual = "";
    private TextView botonRetratoAuto, botonRetratoManual;

    private LinearLayout raiz, tarjetaEstado, listaDatasets, grilla, resultados, avanzados, identificado;
    private EditText busqueda;
    private Barra barra, videoBarra;
    // proceso del video (o del último, un rato): fases, barra con %, qué hace y el registro detallado
    private LinearLayout videoCaja;
    private TextView videoTitulo, videoFases, videoAccion, videoRegistro;
    private TextView estadoTitulo, estadoDetalle, estadoRegistro, detener, cancelarTodos, pausa, botonDataset, botonFicha, entrenar, subiendo;
    private EditText nombre, disparador, base, pasos, fuerza;
    private ImageView muestra;
    private String muestraRuta = "";
    private CheckBox descarga;
    private boolean subiendoFotos;
    /** La identificación vive fuera de la hoja: cerrar Entrenar o minimizar la app no la corta ni pierde lo hallado.
     *  Una en curso a la vez (elegir o compartir otra foto mientras tanto mandaba dos pedidos iguales a la PC). */
    private static boolean identificando, porMostrar;
    private static java.lang.ref.WeakReference<PantallaEntrenar> abierta = new java.lang.ref.WeakReference<>(null);
    /** Lo que devolvió la PC por foto: {JSONObject o null, byte[] jpeg o null, String error}. */
    private static final ArrayList<Object[]> encontrados = new ArrayList<>();
    /** Reconocidos que ya se mandaron a la cola con la hoja cerrada: al mostrar no se mandan de nuevo. */
    private static final java.util.HashSet<String> yaEnCola = new java.util.HashSet<>();
    private static int fotosEnCurso;
    private static String avance = "";
    private static android.graphics.Bitmap vistaEnCurso;
    /** Imágenes por personaje (por foto, nombre, serie o video): la recuerda la PC, la comparten la PC y el celular. */
    private int cantidadImagenes = 40;
    private long cantidadTocada;
    private TextView cantidadTexto;

    private final Runnable sondeo = this::sondear;
    /** Imagen que llegó por «Compartir»: la consume la próxima hoja que se abra. */
    static java.util.List<android.net.Uri> compartida;

    PantallaEntrenar(EstudioNativo e) {
        this.e = e;
        this.c = e.inicio;
    }

    private int dp(float v) { return Estilo.dp(c, v); }

    // Hoja principal ----------------------------------------------------------------------------------------

    void abrir() {
        raiz = Estilo.columna(c);
        raiz.addView(Estilo.texto(c, "🧠 Entrenar LoRA", 18, Estilo.TEXTO, Estilo.NEGRITA));
        raiz.addView(Estilo.nota(c, "Entrená una LoRA de Anima en la PC con fotos del celular o de una carpeta de la PC. "
                + "Mientras entrena, la PC no genera imágenes."), Estilo.arriba(c, 6));
        TextView guia = Estilo.secundarioChico(c, "📖 ¿Cómo se usa?");
        guia.setOnClickListener(v -> Instructivo.abrir(c, "entrenar"));
        raiz.addView(guia, Estilo.margen(c, -2, -2, 8, 0));

        tarjetaEstado = Estilo.tarjeta(c);
        estadoTitulo = Estilo.texto(c, "Consultando la PC…", 15, Estilo.TEXTO, Estilo.FUERTE);
        estadoDetalle = Estilo.nota(c, "");
        barra = new Barra(c);
        estadoRegistro = Estilo.texto(c, "", 11, Estilo.SUAVE, Typeface.MONOSPACE);
        muestra = new ImageView(c);
        muestra.setScaleType(ImageView.ScaleType.FIT_CENTER);
        muestra.setAdjustViewBounds(true);
        muestra.setMaxHeight(dp(360));
        muestra.setVisibility(View.GONE);
        detener = Estilo.chicoPeligro(c, "■ Cancelar en curso");
        detener.setOnClickListener(v -> e.capas.confirmar("Cancelar en curso",
                "Se corta el entrenamiento en curso y no se guarda la LoRA. Lo que esté en cola sigue después.",
                "Cancelar", true, () -> cancelar(false)));
        cancelarTodos = Estilo.chicoPeligro(c, "■ Cancelar todos");
        cancelarTodos.setOnClickListener(v -> e.capas.confirmar("Cancelar todos",
                "Se corta el entrenamiento en curso y se vacía la cola: no se guarda ninguna de esas LoRA.",
                "Cancelar todos", true, () -> cancelar(true)));
        // Pausa: el entrenamiento queda congelado en el mismo paso (libera GPU y procesador; la VRAM sigue ocupada)
        pausa = Estilo.chico(c, "⏸ Pausar");
        pausa.setOnClickListener(v -> pausar(estado == null || !estado.optBoolean("pausado")));
        Capas.Flujo botonesCancelar = new Capas.Flujo(c, Estilo.dp(c, 8));
        botonesCancelar.addView(pausa);
        botonesCancelar.addView(detener);
        botonesCancelar.addView(cancelarTodos);
        tarjetaEstado.addView(estadoTitulo);
        tarjetaEstado.addView(estadoDetalle, Estilo.arriba(c, 6));
        tarjetaEstado.addView(barra, Estilo.arriba(c, 10));
        tarjetaEstado.addView(estadoRegistro, Estilo.arriba(c, 8));
        tarjetaEstado.addView(muestra, Estilo.arriba(c, 10));
        tarjetaEstado.addView(botonesCancelar, Estilo.margen(c, -2, -2, 10, 0));
        raiz.addView(tarjetaEstado, Estilo.arriba(c, 12));

        LinearLayout buscador = Estilo.tarjeta(c);
        buscador.addView(Estilo.texto(c, "✨ Crear una LoRA", 15, Estilo.TEXTO, Estilo.FUERTE));
        buscador.addView(Estilo.nota(c, "Decile quién es y la PC hace todo sola: busca su ficha oficial, baja imágenes fieles "
                + "al diseño, entrena y la deja en su ficha. ¿No sabés cómo se llama? Mandale una foto."), Estilo.arriba(c, 4));
        Capas.Flujo caminos = new Capas.Flujo(c, dp(8));
        TextView desdeImagen = Estilo.botonChico(c, "🖼 Desde una foto");
        desdeImagen.setContentDescription("Identificar al personaje de una foto y crear su LoRA");
        desdeImagen.setOnClickListener(v -> identificarImagen());
        TextView porSerie = Estilo.secundarioChico(c, "📺 Por serie");
        porSerie.setContentDescription("Elegir de la lista de personajes de un anime");
        porSerie.setOnClickListener(v -> {
            String q = busqueda.getText().toString().trim();
            if (q.length() >= 2) { buscarSerie(q); return; }
            busqueda.requestFocus();
            e.tostada("Escribí el anime abajo y tocá «📺 Personajes de la serie».");
        });
        TextView desdeVideo = Estilo.secundarioChico(c, "🎬 Desde un video");
        desdeVideo.setContentDescription("Crear la LoRA con los fotogramas de un video");
        desdeVideo.setOnClickListener(v -> pedirVideo());
        caminos.addView(desdeImagen);
        caminos.addView(porSerie);
        TextView etiquetarFoto = Estilo.secundarioChico(c, "🏷 Etiquetar una foto");
        etiquetarFoto.setContentDescription("Las etiquetas Danbooru en inglés de cualquier imagen, para copiarlas");
        etiquetarFoto.setOnClickListener(v -> e.inicio.elegirImagenesNativas(uris -> {
            if (uris != null && !uris.isEmpty()) etiquetarFoto(uris.get(0));
        }));
        caminos.addView(desdeVideo);
        caminos.addView(etiquetarFoto);
        buscador.addView(caminos, Estilo.arriba(c, 10));
        busqueda = Estilo.campo(c, "O escribí su nombre (ej.: Frieren, Yuuki Konno (Sword Art Online))",
                InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_CAP_WORDS);
        busqueda.setImeOptions(android.view.inputmethod.EditorInfo.IME_ACTION_SEARCH);
        busqueda.addTextChangedListener(new android.text.TextWatcher() {
            @Override public void beforeTextChanged(CharSequence t, int a, int b, int n) { }
            @Override public void onTextChanged(CharSequence t, int a, int b, int n) { }
            @Override public void afterTextChanged(android.text.Editable t) { pintarBusqueda(); }
        });
        buscador.addView(busqueda, Estilo.arriba(c, 12));
        buscador.addView(Sugerencias.enganchar(e, busqueda, n -> pintarBusqueda()), Estilo.arriba(c, 6));
        identificado = Estilo.columna(c);
        identificado.setVisibility(View.GONE);
        buscador.addView(identificado, Estilo.arriba(c, 8));
        resultados = Estilo.columna(c);
        buscador.addView(resultados, Estilo.arriba(c, 4));
        botonRetratoAuto = Estilo.botonChico(c, "");
        botonRetratoAuto.setOnClickListener(v -> elegirRetrato(true));
        buscador.addView(botonRetratoAuto, Estilo.margen(c, -2, -2, 10, 0));
        LinearLayout filaCantidad = Estilo.fila(c);
        TextView menos = Estilo.chico(c, "−");
        TextView mas = Estilo.chico(c, "+");
        cantidadTexto = Estilo.texto(c, "", 15, Estilo.VIOLETA_CLARO, Estilo.NEGRITA);
        cantidadTexto.setGravity(android.view.Gravity.CENTER);
        menos.setContentDescription("Menos imágenes por personaje");
        mas.setContentDescription("Más imágenes por personaje");
        menos.setOnClickListener(v -> cambiarCantidad(-5));
        mas.setOnClickListener(v -> cambiarCantidad(5));
        TextView rotulo = Estilo.nota(c, "Imágenes por personaje");
        filaCantidad.addView(rotulo, Estilo.peso(c, 0));
        filaCantidad.addView(menos);
        filaCantidad.addView(cantidadTexto, Estilo.margen(c, dp(44), -2, 0, 0));
        filaCantidad.addView(mas);
        buscador.addView(filaCantidad, Estilo.arriba(c, 10));
        buscador.addView(Estilo.nota(c, "Vale para foto, nombre y serie (el video saca siempre 60). 40 da buen parecido en unos 15 minutos; "
                + "más imágenes, más parecido y más tiempo. Se recuerda."), Estilo.arriba(c, 2));
        pintarCantidad();
        raiz.addView(buscador, Estilo.arriba(c, 12));

        LinearLayout auto = Estilo.tarjeta(c);
        auto.addView(Estilo.texto(c, "✨ Cola automática", 15, Estilo.TEXTO, Estilo.FUERTE));
        auto.addView(Estilo.nota(c, "Lo que mandás a crear: la PC lo hace uno tras otro, aunque cierres la app. Acá ves en qué va."),
                Estilo.arriba(c, 4));
        autoEstado = Estilo.nota(c, "");
        autoEstado.setVisibility(View.GONE);
        auto.addView(autoEstado, Estilo.arriba(c, 8));
        videoCaja = Estilo.columna(c);
        videoCaja.setVisibility(View.GONE);
        videoTitulo = Estilo.texto(c, "", 14, Estilo.TEXTO, Estilo.FUERTE);
        videoFases = Estilo.texto(c, "", 12, Estilo.SUAVE, Estilo.NORMAL);
        videoBarra = new Barra(c);
        videoAccion = Estilo.nota(c, "");
        videoRegistro = Estilo.texto(c, "", 11, Estilo.SUAVE, Typeface.MONOSPACE);
        videoRegistro.setPadding(dp(8), dp(6), dp(8), dp(6));
        videoRegistro.setBackground(Estilo.redondo(Estilo.ITEM, dp(10)));
        videoCaja.addView(videoTitulo);
        videoCaja.addView(videoFases, Estilo.arriba(c, 4));
        videoCaja.addView(videoBarra, Estilo.arriba(c, 8));
        videoCaja.addView(videoAccion, Estilo.arriba(c, 6));
        videoCaja.addView(videoRegistro, Estilo.arriba(c, 8));
        auto.addView(videoCaja, Estilo.arriba(c, 10));
        raiz.addView(auto, Estilo.arriba(c, 12));

        LinearLayout manual = Estilo.tarjeta(c);
        manual.addView(Estilo.texto(c, "📁 Entrenar con tu dataset", 15, Estilo.TEXTO, Estilo.FUERTE));
        manual.addView(Estilo.nota(c, "Elegí un dataset (o buscalo arriba), revisá sus fotos y entrená con tus ajustes."), Estilo.arriba(c, 4));
        manual.addView(Estilo.campoTitulo(c, "Dataset"), Estilo.arriba(c, 12));
        listaDatasets = Estilo.columna(c);
        manual.addView(listaDatasets, Estilo.arriba(c, 6));
        TextView nuevo = Estilo.secundarioChico(c, "＋ Nuevo dataset");
        nuevo.setOnClickListener(v -> e.capas.pedirTexto("Nuevo dataset", "", "Crear", null, this::crearDataset));
        botonDataset = Estilo.botonChico(c, "📷 Fotos y descripciones");
        botonDataset.setOnClickListener(v -> abrirDataset());
        Capas.Flujo acciones = new Capas.Flujo(c, Estilo.dp(c, 8));
        TextView borrarVarios = Estilo.secundarioChico(c, "🗑 Borrar varios");
        borrarVarios.setOnClickListener(v -> elegirParaBorrar());
        acciones.addView(botonDataset);
        acciones.addView(nuevo);
        acciones.addView(borrarVarios);
        manual.addView(acciones, Estilo.arriba(c, 8));

        manual.addView(Estilo.campoTitulo(c, "Nombre de la LoRA"), Estilo.arriba(c, 18));
        nombre = Estilo.campo(c, "Automático: el nombre del dataset", InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_CAP_WORDS);
        nombre.setOnFocusChangeListener((v, foco) -> { if (!foco) buscarBase(nombre.getText().toString()); });
        nombre.setOnEditorActionListener((v, accion, evento) -> { buscarBase(nombre.getText().toString()); return false; });
        manual.addView(nombre, Estilo.arriba(c, 6));
        manual.addView(Sugerencias.enganchar(e, nombre, n -> buscarBase(n)), Estilo.arriba(c, 6));
        manual.addView(Estilo.campoTitulo(c, "Palabra de activación"), Estilo.arriba(c, 14));
        disparador = Estilo.campo(c, "Automático desde el nombre", InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS);
        manual.addView(disparador, Estilo.arriba(c, 6));
        manual.addView(Estilo.campoTitulo(c, "Descripción para fotos sin texto"), Estilo.arriba(c, 14));
        base = Estilo.campo(c, "1girl, solo", InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS);
        base.setText("1girl, solo");
        base.addTextChangedListener(new android.text.TextWatcher() {
            @Override public void beforeTextChanged(CharSequence t, int a, int b, int n) { }
            @Override public void onTextChanged(CharSequence t, int a, int b, int n) { }
            @Override public void afterTextChanged(android.text.Editable t) {
                if (!poniendoBase) baseTocada = t.toString().trim().length() > 0;
            }
        });
        manual.addView(base, Estilo.arriba(c, 6));
        baseEstado = Estilo.nota(c, "Se completa sola desde internet con los rasgos y la ropa del personaje según el nombre.");
        baseEstado.setMovementMethod(android.text.method.LinkMovementMethod.getInstance());
        manual.addView(baseEstado, Estilo.arriba(c, 4));

        TextView plegar = Estilo.opcion(c, "⚙ Ajustes avanzados  ▸", false);
        avanzados = Estilo.columna(c);
        avanzados.setVisibility(View.GONE);
        plegar.setOnClickListener(v -> {
            boolean abrir = avanzados.getVisibility() != View.VISIBLE;
            avanzados.setVisibility(abrir ? View.VISIBLE : View.GONE);
            plegar.setText("⚙ Ajustes avanzados  " + (abrir ? "▾" : "▸"));
        });
        manual.addView(plegar, Estilo.arriba(c, 12));
        avanzados.addView(Estilo.campoTitulo(c, "Pasos"), Estilo.arriba(c, 4));
        pasos = Estilo.numero(c, "Automático", false);
        pasos.addTextChangedListener(new android.text.TextWatcher() {
            @Override public void beforeTextChanged(CharSequence t, int a, int b, int n) { }
            @Override public void onTextChanged(CharSequence t, int a, int b, int n) { }
            @Override public void afterTextChanged(android.text.Editable t) { if (!poniendoPasos) pasosTocados = true; }
        });
        avanzados.addView(pasos, Estilo.arriba(c, 6));
        avanzados.addView(Estilo.nota(c, "Se sugiere solo según la cantidad de fotos. Más pasos = más parecido, pero más rígido."), Estilo.arriba(c, 4));

        avanzados.addView(Estilo.campoTitulo(c, "Rango"), Estilo.arriba(c, 14));
        avanzados.addView(selector(RANGOS, rango, v -> rango = v), Estilo.arriba(c, 6));
        avanzados.addView(Estilo.campoTitulo(c, "Resolución"), Estilo.arriba(c, 14));
        avanzados.addView(selector(RESOLUCIONES, resolucion, v -> resolucion = v), Estilo.arriba(c, 6));
        descarga = Estilo.interruptor(c, "Ahorrar VRAM (más lento)", false);
        avanzados.addView(descarga, Estilo.arriba(c, 8));

        manual.addView(avanzados);
        manual.addView(Estilo.campoTitulo(c, "Al terminar"), Estilo.arriba(c, 14));
        botonFicha = Estilo.opcion(c, "", false);
        botonFicha.setOnClickListener(v -> elegirFicha());
        manual.addView(botonFicha, Estilo.arriba(c, 2));
        botonRetratoManual = Estilo.botonChico(c, "");
        botonRetratoManual.setOnClickListener(v -> elegirRetrato(false));
        manual.addView(botonRetratoManual, Estilo.margen(c, -2, -2, 8, 0));
        pintarRetratos();
        avanzados.addView(Estilo.campoTitulo(c, "Fuerza máxima en la ficha"), Estilo.arriba(c, 14));
        fuerza = Estilo.numero(c, "0.9", true);
        fuerza.setText("0.9");
        avanzados.addView(fuerza, Estilo.arriba(c, 6));
        pintarFicha();

        entrenar = Estilo.boton(c, "🧠 Entrenar en la PC");
        entrenar.setOnClickListener(v -> iniciar(false));
        manual.addView(entrenar, Estilo.arriba(c, 18));
        raiz.addView(manual, Estilo.arriba(c, 12));

        e.capas.hoja(raiz);
        abierta = new java.lang.ref.WeakReference<>(this);
        // Volver a esta hoja (desde otra apilada encima) también muestra lo que haya quedado por elegir.
        raiz.addOnAttachStateChangeListener(new View.OnAttachStateChangeListener() {
            @Override public void onViewAttachedToWindow(View v) {
                if (abierta.get() != PantallaEntrenar.this) return;
                if (identificando) pintarAvance();
                else if (porMostrar && Inicio.visible) mostrarIdentificacion();
            }
            @Override public void onViewDetachedFromWindow(View v) { }
        });
        if (compartida != null) {
            java.util.List<android.net.Uri> uris = compartida;
            compartida = null;
            identificarFotos(uris);
        } else if (identificando) pintarAvance();
        else if (porMostrar) mostrarIdentificacion();
        else recuperar(e);
        cargar();
    }

    private Capas.Flujo selector(String[] valores, String actual, Consumer<String> elegido) {
        Capas.Flujo f = new Capas.Flujo(c, dp(6));
        String[] marcado = {actual};
        Runnable[] pintar = new Runnable[1];
        pintar[0] = () -> {
            f.removeAllViews();
            for (String v : valores) {
                TextView chip = Estilo.chip(c, v, v.equals(marcado[0]));
                chip.setOnClickListener(x -> { marcado[0] = v; elegido.accept(v); pintar[0].run(); });
                f.addView(chip);
            }
        };
        pintar[0].run();
        return f;
    }

    private void pintarFicha() {
        String texto = "Solo guardar la LoRA";
        if ("nueva".equals(ficha)) texto = "Crear una ficha nueva con la LoRA";
        else if (!ficha.isEmpty()) {
            JSONObject f = e.ficha(ficha);
            texto = "Agregarla a la ficha «" + (f == null ? ficha : f.optString("nombre")) + "»";
        }
        botonFicha.setText(texto + "  ▾");
    }

    private void elegirFicha() {
        List<String> ids = new ArrayList<>();
        List<String> textos = new ArrayList<>();
        ids.add(""); textos.add("Solo guardar la LoRA");
        ids.add("nueva"); textos.add("＋ Crear una ficha nueva");
        for (JSONObject f : e.fichas) { ids.add(f.optString("id")); textos.add("👤 " + f.optString("nombre")); }
        e.capas.menu("Al terminar", textos.toArray(new String[0]), null, i -> {
            ficha = ids.get(i);
            pintarFicha();
            e.capas.cerrarHoja();
        });
    }

    // Estado ------------------------------------------------------------------------------------------------

    private void cargar() {
        e.api.get("/api/entrenar/estado", (r, b, x) -> {
            if (x != null) { mostrarError(x); return; }
            mostrarEstado(r);
            programar();
        });
    }

    private boolean visible() {
        return e.capas.hojaAbierta() && ((raiz != null && raiz.isAttachedToWindow()) || (grilla != null && grilla.isAttachedToWindow()));
    }

    private void programar() {
        e.main.removeCallbacks(sondeo);
        JSONObject video = estado.optJSONObject("video");
        boolean videoVivo = video != null && ("en curso".equals(video.optString("estado"))
                || "en cola".equals(video.optString("estado")));
        boolean autoVivo = estado.optJSONObject("automatico") != null
                && estado.optJSONObject("automatico").optJSONObject("actual") != null;
        if (visible()) e.main.postDelayed(sondeo, videoVivo ? 1500 : estado.optBoolean("corriendo") || autoVivo ? 2500 : 6000);
    }

    private void sondear() {
        if (!visible()) return;
        e.api.get("/api/entrenar/estado", (r, b, x) -> {
            if (x == null) mostrarEstado(r);
            programar();
        });
    }

    private void mostrarError(Exception x) {
        estadoTitulo.setText("No se pudo consultar la PC");
        estadoDetalle.setText(x.getMessage() == null ? "" : x.getMessage());
        barra.setVisibility(View.GONE);
        estadoRegistro.setVisibility(View.GONE);
        detener.setVisibility(View.GONE);
        cancelarTodos.setVisibility(View.GONE);
        pausa.setVisibility(View.GONE);
        Estilo.habilitar(entrenar, false);
    }

    /** Identifica al personaje de una imagen en la PC (etiquetadores locales e internet a la vez). Si es seguro,
     *  ofrece crear la LoRA; si no, muestra los candidatos para completar el buscador. */
    private void identificarImagen() {
        e.inicio.elegirImagenesNativas(this::identificarFotos);
    }

    /** Una o varias fotos (elegidas o compartidas desde otra app): una sola sigue el camino de siempre; varias se
     *  identifican en fila y cada personaje queda en «Personajes encontrados» con su casilla. */
    void identificarFotos(java.util.List<android.net.Uri> uris) {
        if (uris == null || uris.isEmpty()) return;
        if (identificando) { e.tostada("Ya se está identificando una imagen: esperá a que termine."); return; }
        identificando = true;
        porMostrar = false;
        encontrados.clear();
        yaEnCola.clear();
        fotosEnCurso = uris.size();
        vistaEnCurso = null;
        pendiente = EstudioNativo.obj("cantidad", cantidadImagenes, "fotos", new JSONArray());
        java.io.File carpeta = carpetaPendiente(c);
        java.io.File[] viejos = carpeta.listFiles();
        if (viejos != null) for (java.io.File f : viejos) f.delete();
        identificarFila(e, cantidadImagenes, new ArrayList<>(uris), 0);
    }

    // Identificación a medias en disco: si la app se cierra (o Android la saca de memoria) mientras la PC
    // identifica, al volver se le pide a la PC lo que halló (lo recuerda por id) y se pregunta igual.
    private static JSONObject pendiente;

    private static java.io.File carpetaPendiente(Context c) {
        java.io.File carpeta = new java.io.File(c.getFilesDir(), "identificacion");
        carpeta.mkdirs();
        return carpeta;
    }

    private static void guardarPendiente(Context c) {
        if (pendiente == null) return;
        try (java.io.FileOutputStream salida = new java.io.FileOutputStream(new java.io.File(carpetaPendiente(c), "pendiente.json"))) {
            salida.write(pendiente.toString().getBytes(java.nio.charset.StandardCharsets.UTF_8));
        } catch (java.io.IOException ignorada) { }
    }

    private static void borrarPendiente(Context c) {
        pendiente = null;
        java.io.File[] archivos = carpetaPendiente(c).listFiles();
        if (archivos != null) for (java.io.File f : archivos) f.delete();
    }

    private static byte[] leer(java.io.File archivo) {
        try { return java.nio.file.Files.readAllBytes(archivo.toPath()); }
        catch (java.io.IOException | RuntimeException x) { return null; }
    }

    /** Al abrir la app o Entrenar: retoma una identificación que quedó cortada por cerrar la app. */
    static void recuperar(EstudioNativo e) {
        if (identificando || porMostrar || e.cerrado()) return;
        byte[] texto = leer(new java.io.File(carpetaPendiente(e.inicio), "pendiente.json"));
        JSONObject guardada;
        try { guardada = texto == null ? null : new JSONObject(new String(texto, java.nio.charset.StandardCharsets.UTF_8)); }
        catch (org.json.JSONException x) { guardada = null; }
        JSONArray fotos = guardada == null ? null : guardada.optJSONArray("fotos");
        if (fotos == null || fotos.length() == 0) { borrarPendiente(e.inicio); return; }
        pendiente = guardada;
        identificando = true;
        encontrados.clear();
        yaEnCola.clear();
        fotosEnCurso = fotos.length();
        vistaEnCurso = null;
        avance = "Retomando la identificación que quedó a medias al cerrar la app…";
        PantallaEntrenar vista = aLaVista(false);
        if (vista != null) vista.pintarAvance();
        recuperarFoto(e, guardada.optInt("cantidad", 40), fotos, 0, 0);
    }

    private static void recuperarFoto(EstudioNativo e, int cantidad, JSONArray fotos, int i, int intentos) {
        if (e.cerrado()) { identificando = false; return; }
        if (i >= fotos.length()) { terminarIdentificacion(e, cantidad); return; }
        JSONObject foto = fotos.optJSONObject(i);
        String id = foto.optString("id");
        byte[] jpeg = leer(new java.io.File(carpetaPendiente(e.inicio), id + ".jpg"));
        if (fotos.length() == 1 && jpeg != null && vistaEnCurso == null) vistaEnCurso = Imagenes.decodificar(jpeg, 320);
        if (foto.optJSONObject("r") != null || foto.has("error")) {
            encontrados.add(new Object[]{foto.optJSONObject("r"), jpeg, foto.optString("error")});
            recuperarFoto(e, cantidad, fotos, i + 1, 0);
            return;
        }
        e.api.get("/api/entrenar/identificacion?id=" + id, (r, b, x) -> {
            String estado = x != null ? "sin PC" : r.optString("estado");
            if ("listo".equals(estado) && r.optJSONObject("resultado") != null) {
                encontrados.add(new Object[]{r.optJSONObject("resultado"), jpeg, ""});
                recuperarFoto(e, cantidad, fotos, i + 1, 0);
            } else if (("pendiente".equals(estado) || "sin PC".equals(estado)) && intentos < 240) {
                e.main.postDelayed(() -> recuperarFoto(e, cantidad, fotos, i, intentos + 1), 4000);   // sigue en la PC
            } else {
                encontrados.add(new Object[]{null, jpeg, "error".equals(estado) ? r.optString("error")
                        : "sin PC".equals(estado) ? "la PC no respondió" : "la PC ya no la tiene (¿se reinició el programa?)"});
                recuperarFoto(e, cantidad, fotos, i + 1, 0);
            }
        });
    }

    /** Foto por foto, sin depender de la hoja: el avance se pinta en la que esté a la vista, si hay una. */
    private static void identificarFila(EstudioNativo e, int cantidad, List<android.net.Uri> uris, int i) {
        if (e.cerrado()) { identificando = false; return; }   // se cerró la app: lo mandado se retoma al volver
        if (i >= uris.size()) { terminarIdentificacion(e, cantidad); return; }
        avance = uris.size() == 1 ? "Identificando en la PC y en internet a la vez… (15 a 40 s; "
                + "la primera vez la PC baja los etiquetadores, unos 1,2 GB)"
                : "Identificando la foto " + (i + 1) + " de " + uris.size() + " en la PC y en internet…";
        PantallaEntrenar vista = aLaVista(false);
        if (vista != null) vista.pintarAvance();
        e.inicio.fotoDataset(uris.get(i), crudo -> {
            byte[] jpeg = crudo == null ? null : PantallaCrear.reducir(crudo, 1024);
            if (jpeg == null) {
                encontrados.add(new Object[]{null, null, "no se pudo leer"});
                identificarFila(e, cantidad, uris, i + 1);
                return;
            }
            if (uris.size() == 1) {
                vistaEnCurso = Imagenes.decodificar(jpeg, 320);
                PantallaEntrenar ahora = aLaVista(false);
                if (ahora != null) ahora.pintarAvance();
            }
            if (e.cerrado()) { identificando = false; return; }
            String id = java.util.UUID.randomUUID().toString().replace("-", "");
            JSONObject foto = EstudioNativo.obj("id", id);
            try (java.io.FileOutputStream salida = new java.io.FileOutputStream(new java.io.File(carpetaPendiente(e.inicio), id + ".jpg"))) {
                salida.write(jpeg);
            } catch (java.io.IOException ignorada) { }
            if (pendiente != null) pendiente.optJSONArray("fotos").put(foto);
            guardarPendiente(e.inicio);
            e.api.postBytesLargo("/api/entrenar/identificar?id=" + id, jpeg, "image/jpeg", 900_000, (r, b, x) -> {
                if (x != null && e.cerrado()) { identificando = false; return; }   // cortado al cerrar: se retoma al volver
                try {
                    if (x == null) foto.put("r", r);
                    else foto.put("error", String.valueOf(x.getMessage()));
                } catch (org.json.JSONException ignorada) { }
                guardarPendiente(e.inicio);
                encontrados.add(new Object[]{x == null ? r : null, jpeg, x == null ? "" : String.valueOf(x.getMessage())});
                identificarFila(e, cantidad, uris, i + 1);
            });
        });
    }

    /** La hoja de Entrenar abierta, arriba de todo y (si se pide) con la app en pantalla; si no, null. */
    private static PantallaEntrenar aLaVista(boolean conApp) {
        PantallaEntrenar p = abierta.get();
        if (p == null || p.raiz == null || !p.raiz.isAttachedToWindow() || p.e.cerrado()) return null;
        return !conApp || Inicio.visible ? p : null;
    }

    /** ¿Lo reconoció seguro? Una foto con un personaje solo vale si la PC está segura; varias fotos o varios
     *  personajes, también con más de 50 % (el mismo criterio que deja tildada la fila). */
    private static List<String> reconocidos(boolean dudas[]) {
        ArrayList<String> seguros = new ArrayList<>();
        for (Object[] f : encontrados) {
            JSONObject r = (JSONObject) f[0];
            if (r == null) { dudas[0] = true; continue; }
            JSONArray figuras = r.optJSONArray("figuras");
            boolean varias = figuras != null && figuras.length() > 1;
            if (!varias) {
                figuras = new JSONArray();
                figuras.put(EstudioNativo.obj("personajes", r.optJSONArray("personajes"), "seguro", r.optBoolean("seguro")));
            }
            boolean flojo = varias || encontrados.size() > 1;
            for (int k = 0; k < figuras.length(); k++) {
                JSONObject fig = figuras.optJSONObject(k);
                JSONArray ps = fig == null ? null : fig.optJSONArray("personajes");
                JSONObject p = ps == null ? null : ps.optJSONObject(0);
                if (p == null) { dudas[0] = true; continue; }
                String serie = p.optString("serie");
                String consulta = serie.isEmpty() ? p.optString("nombre") : p.optString("nombre") + " (" + serie + ")";
                if (fig.optBoolean("seguro") || (flojo && p.optDouble("prob") >= 0.5)) {
                    if (!seguros.contains(consulta)) seguros.add(consulta);
                } else dudas[0] = true;
            }
        }
        return seguros;
    }

    /** Terminó: con Entrenar a la vista se muestra ahí. Si no, los reconocidos van a la cola enseguida y lo que
     *  hay que elegir (o el nombre que hay que escribir) espera: se vuelve a preguntar al abrir Entrenar o al
     *  volver a la app, y un aviso lo recuerda. */
    private static void terminarIdentificacion(EstudioNativo e, int cantidad) {
        identificando = false;
        porMostrar = true;
        PantallaEntrenar vista = aLaVista(true);
        if (vista != null) { vista.mostrarIdentificacion(); return; }
        if (e.cerrado()) return;
        boolean[] dudas = {false};
        List<String> seguros = reconocidos(dudas);
        for (String consulta : seguros) {
            yaEnCola.add(consulta);
            e.api.post("/api/entrenar/auto", EstudioNativo.obj("consulta", consulta, "cantidad", cantidad, "retrato", ""),
                    (r, b, x) -> { if (x != null) yaEnCola.remove(consulta); });
        }
        String enCola = seguros.isEmpty() ? "" : seguros.size() == 1 ? "«" + seguros.get(0) + "» ya va a la cola. "
                : seguros.size() + " personajes ya van a la cola. ";
        if (!dudas[0]) { porMostrar = false; borrarPendiente(e.inicio); }
        android.graphics.Bitmap foto = vistaEnCurso;
        if (foto == null) for (Object[] f : encontrados) if (f[1] != null) { foto = Imagenes.decodificar((byte[]) f[1], 320); break; }
        Avisos.identificacion(e.inicio, dudas[0] ? "¿Quién es? Elegí el personaje" : "Personaje identificado",
                dudas[0] ? enCola + "Tocá para elegir el personaje y crear su LoRA." : enCola + "La PC busca, entrena y crea la ficha.", foto);
        if (dudas[0] && Inicio.visible && !e.capas.hojaAbierta()) e.abrirEntrenar();   // la app a la vista: se pregunta ya
    }

    /** La app vuelve a primer plano: si quedó una identificación por elegir, se abre Entrenar y se pregunta. */
    static void alVolver(EstudioNativo e) {
        if (!porMostrar && !identificando) { recuperar(e); return; }
        if (!porMostrar || identificando) return;
        PantallaEntrenar vista = aLaVista(true);
        if (vista != null) vista.mostrarIdentificacion();
        else if (!e.capas.hojaAbierta()) e.abrirEntrenar();
    }

    /** «Identificando…» (con la miniatura si es una foto sola) en la hoja abierta. */
    private void pintarAvance() {
        identificado.removeAllViews();
        identificado.setTag(null);
        identificado.setVisibility(View.VISIBLE);
        LinearLayout fila = Estilo.fila(c);
        fila.setGravity(android.view.Gravity.CENTER_VERTICAL);
        if (vistaEnCurso != null && fotosEnCurso == 1) fila.addView(miniatura(vistaEnCurso), medidaMiniatura());
        fila.addView(Estilo.nota(c, avance), new LinearLayout.LayoutParams(0, -2, 1f));
        identificado.addView(fila);
    }

    private ImageView miniatura(android.graphics.Bitmap foto) {
        ImageView miniatura = new ImageView(c);
        miniatura.setImageBitmap(foto);
        miniatura.setScaleType(ImageView.ScaleType.CENTER_CROP);
        miniatura.setClipToOutline(true);
        miniatura.setBackground(Estilo.redondo(Estilo.ITEM, dp(10)));
        return miniatura;
    }

    private LinearLayout.LayoutParams medidaMiniatura() {
        LinearLayout.LayoutParams medida = new LinearLayout.LayoutParams(dp(64), dp(64));
        medida.rightMargin = dp(12);
        return medida;
    }

    /** Muestra lo que halló la PC (una vez): una foto con un personaje, como siempre; si no, la lista. */
    private void mostrarIdentificacion() {
        if (!porMostrar) return;
        porMostrar = false;
        Avisos.quitar(e.inicio, Avisos.ID_IDENTIFICAR);
        borrarPendiente(e.inicio);
        ArrayList<Object[]> lista = new ArrayList<>(encontrados);
        encontrados.clear();
        if (lista.isEmpty()) return;
        Object[] primera = lista.get(0);
        JSONObject r = (JSONObject) primera[0];
        JSONArray figuras = r == null ? null : r.optJSONArray("figuras");
        if (lista.size() == 1 && (figuras == null || figuras.length() <= 1)) {
            identificado.removeAllViews();
            identificado.setVisibility(View.VISIBLE);
            LinearLayout fila = Estilo.fila(c);
            fila.setGravity(android.view.Gravity.CENTER_VERTICAL);
            android.graphics.Bitmap foto = vistaEnCurso != null ? vistaEnCurso
                    : primera[1] == null ? null : Imagenes.decodificar((byte[]) primera[1], 320);
            if (foto != null) fila.addView(miniatura(foto), medidaMiniatura());
            LinearLayout lado = Estilo.columna(c);
            fila.addView(lado, new LinearLayout.LayoutParams(0, -2, 1f));
            identificado.addView(fila);
            identificado.setTag(lado);
            if (r == null) lado.addView(Estilo.nota(c, "No se pudo identificar: " + primera[2]));
            else pintarIdentificado(r);
        } else {
            empezarHallados(lista.size());
            for (int i = 0; i < lista.size(); i++) {
                Object[] f = lista.get(i);
                agregarHallados((JSONObject) f[0], f[1] == null ? null : Imagenes.decodificar((byte[]) f[1], 480),
                        i + 1, (String) f[2]);
            }
            terminarHallados();
        }
        vistaEnCurso = null;
        yaEnCola.clear();
    }

    // Personajes encontrados (varias fotos o varios en una foto) ----------------------------------------------
    private static final class Hallado {
        JSONArray personajes;
        int elegido;
        boolean marcado, seguro;
        View vista;

        String consulta() {
            JSONObject p = personajes.optJSONObject(elegido);
            String serie = p.optString("serie");
            return serie.isEmpty() ? p.optString("nombre") : p.optString("nombre") + " (" + serie + ")";
        }
    }

    private final ArrayList<Hallado> hallados = new ArrayList<>();
    private LinearLayout listaHallados;
    private TextView estadoHallados, crearHallados;

    private void empezarHallados(int fotos) {
        hallados.clear();
        identificado.removeAllViews();
        identificado.setTag(null);
        identificado.setVisibility(View.VISIBLE);
        identificado.addView(Estilo.texto(c, "Personajes encontrados", 15, Estilo.TEXTO, Estilo.NEGRITA));
        estadoHallados = Estilo.nota(c, fotos > 1 ? "Identificando " + fotos + " fotos…" : "");
        identificado.addView(estadoHallados);
        listaHallados = Estilo.columna(c);
        identificado.addView(listaHallados, Estilo.arriba(c, 6));
        crearHallados = Estilo.boton(c, "Elegí personajes");
        crearHallados.setOnClickListener(v -> {
            ArrayList<String> consultas = new ArrayList<>();
            for (Hallado h : hallados) if (h.marcado && !consultas.contains(h.consulta())) consultas.add(h.consulta());
            if (consultas.isEmpty()) return;
            identificado.removeAllViews();
            identificado.setVisibility(View.GONE);
            hallados.clear();
            encolarVarios(consultas, 0);
        });
        identificado.addView(crearHallados, Estilo.arriba(c, 10));
        // Si las fotos son de alguien que no aparece en la lista: el nombre escrito va directo a la cola.
        TextView otro = Estilo.secundarioChico(c, "✏️ Es otro personaje: escribir el nombre");
        otro.setOnClickListener(v -> pedirNombre(null));
        identificado.addView(otro, Estilo.arriba(c, 6));
        contarHallados();
    }

    /** Un renglón por personaje: cada figura de una foto grupal, o el más probable de una foto sola. Quedan
     *  tildados los seguros o de más de 50 %; los dudosos y los repetidos, sin tildar para revisarlos. */
    private void agregarHallados(JSONObject r, android.graphics.Bitmap foto, int numero, String error) {
        if (r == null) {
            listaHallados.addView(Estilo.nota(c, "Foto " + numero + ": " + (error.isEmpty() ? "no se pudo identificar" : error)));
            return;
        }
        JSONArray figuras = r.optJSONArray("figuras");
        if (figuras == null || figuras.length() == 0) {
            figuras = new JSONArray();
            figuras.put(EstudioNativo.obj("personajes", r.optJSONArray("personajes"), "seguro", r.optBoolean("seguro")));
        }
        for (int k = 0; k < figuras.length(); k++) {
            JSONObject f = figuras.optJSONObject(k);
            Hallado h = new Hallado();
            h.personajes = f.optJSONArray("personajes") == null ? new JSONArray() : f.optJSONArray("personajes");
            h.seguro = f.optBoolean("seguro");
            String donde = "Foto " + numero + (figuras.length() > 1 ? ", personaje " + (k + 1) : "");
            if (h.personajes.length() == 0) {
                listaHallados.addView(Estilo.nota(c, donde + ": no lo reconozco; escribí su nombre en el buscador."));
                continue;
            }
            boolean repetido = false;
            for (Hallado otro : hallados) if (otro.marcado && otro.consulta().equals(h.consulta())) repetido = true;
            h.marcado = (h.seguro || h.personajes.optJSONObject(0).optDouble("prob") >= 0.5) && !repetido;
            hallados.add(h);
            h.vista = filaHallado(h, recorte(foto, f.optJSONArray("caja")), donde + (repetido ? " · repetido" : ""));
            listaHallados.addView(h.vista, Estilo.arriba(c, 8));
        }
        contarHallados();
    }

    private static android.graphics.Bitmap recorte(android.graphics.Bitmap foto, JSONArray caja) {
        if (foto == null || caja == null || caja.length() < 4) return foto;
        int w = foto.getWidth(), h = foto.getHeight();
        int x0 = (int) (caja.optDouble(0) * w), y0 = (int) (caja.optDouble(1) * h);
        int ancho = Math.max(1, Math.min(w - x0, (int) ((caja.optDouble(2) - caja.optDouble(0)) * w)));
        int alto = Math.max(1, Math.min(h - y0, (int) (Math.min(caja.optDouble(3) - caja.optDouble(1), 0.45) * h)));
        try { return android.graphics.Bitmap.createBitmap(foto, x0, y0, ancho, alto); }
        catch (IllegalArgumentException x) { return foto; }
    }

    private View filaHallado(Hallado h, android.graphics.Bitmap foto, String donde) {
        LinearLayout fila = Estilo.fila(c);
        fila.setGravity(android.view.Gravity.CENTER_VERTICAL);
        fila.setPadding(dp(8), dp(8), dp(8), dp(8));
        fila.setBackground(Estilo.redondo(Estilo.ITEM, dp(12)));
        if (foto != null) {
            ImageView miniatura = new ImageView(c);
            miniatura.setImageBitmap(foto);
            miniatura.setScaleType(ImageView.ScaleType.CENTER_CROP);
            miniatura.setClipToOutline(true);
            miniatura.setBackground(Estilo.redondo(Estilo.SUPERFICIE2, dp(10)));
            LinearLayout.LayoutParams medida = new LinearLayout.LayoutParams(dp(56), dp(56));
            medida.rightMargin = dp(10);
            fila.addView(miniatura, medida);
        }
        LinearLayout lado = Estilo.columna(c);
        fila.addView(lado, new LinearLayout.LayoutParams(0, -2, 1f));
        android.widget.CheckBox casilla = Estilo.interruptor(c, "", h.marcado);
        TextView lugar = Estilo.texto(c, donde, 11, Estilo.SUAVE, Estilo.NORMAL);
        Runnable pintar = () -> {
            JSONObject p = h.personajes.optJSONObject(h.elegido);
            String serie = p.optString("serie");
            casilla.setText(p.optString("nombre") + (serie.isEmpty() ? "" : " · " + serie) + " · "
                    + Math.round(p.optDouble("prob") * 100) + " %" + (h.seguro && h.elegido == 0 ? "" : " · ¿es?"));
        };
        pintar.run();
        casilla.setOnCheckedChangeListener((b, marcado) -> { h.marcado = marcado; contarHallados(); });
        lado.addView(casilla);
        lado.addView(lugar);
        if (h.personajes.length() > 1) {   // otros candidatos: tocar uno lo cambia
            Capas.Flujo otros = new Capas.Flujo(c, dp(6));
            for (int i = 0; i < Math.min(h.personajes.length(), 4); i++) {
                int indice = i;
                TextView chip = Estilo.chip(c, h.personajes.optJSONObject(i).optString("nombre"), i == h.elegido);
                chip.setOnClickListener(v -> {
                    h.elegido = indice;
                    for (int j = 0; j < otros.getChildCount(); j++)
                        if (otros.getChildAt(j) instanceof TextView) Estilo.marcarChip((TextView) otros.getChildAt(j), j == indice);
                    pintar.run();
                    casilla.setChecked(true);
                });
                otros.addView(chip);
            }
            lado.addView(otros, Estilo.arriba(c, 4));
        }
        TextView quitar = Estilo.secundarioChico(c, "✕");
        quitar.setContentDescription("Descartar");
        quitar.setOnClickListener(v -> {
            hallados.remove(h);
            listaHallados.removeView(fila);
            contarHallados();
        });
        LinearLayout.LayoutParams medidaQuitar = new LinearLayout.LayoutParams(-2, -2);
        medidaQuitar.leftMargin = dp(6);
        fila.addView(quitar, medidaQuitar);
        return fila;
    }

    private void contarHallados() {
        if (crearHallados == null) return;
        ArrayList<String> consultas = new ArrayList<>();
        for (Hallado h : hallados) if (h.marcado && !consultas.contains(h.consulta())) consultas.add(h.consulta());
        int n = consultas.size();
        crearHallados.setText(n == 0 ? "Elegí personajes" : n == 1 ? "Crear la LoRA" : "Crear " + n + " LoRA");
        crearHallados.setEnabled(n > 0);
        crearHallados.setAlpha(n > 0 ? 1f : 0.5f);
    }

    /** Al mandar fotos el proceso arranca solo: los reconocidos van directo a la cola; los dudosos quedan para
     *  elegir y, si no se reconoció a nadie, se pide el nombre enseguida. */
    private void terminarHallados() {
        ArrayList<String> consultas = new ArrayList<>();
        ArrayList<String> candidatos = new ArrayList<>();
        for (java.util.Iterator<Hallado> it = hallados.iterator(); it.hasNext(); ) {
            Hallado h = it.next();
            if (h.marcado) {
                if (!consultas.contains(h.consulta())) consultas.add(h.consulta());
                listaHallados.removeView(h.vista);
                it.remove();
            } else if (!candidatos.contains(h.consulta())) candidatos.add(h.consulta());
        }
        ArrayList<String> nuevas = new ArrayList<>();   // los que ya mandó a la cola la app con la hoja cerrada, no
        for (String consulta : consultas) if (!yaEnCola.contains(consulta)) nuevas.add(consulta);
        if (!nuevas.isEmpty()) encolarVarios(nuevas, 0);
        String enCola = consultas.isEmpty() ? "" : (consultas.size() == 1 ? "«" + consultas.get(0) + "» ya va a la cola. "
                : consultas.size() + " personajes ya van a la cola. ");
        if (hallados.isEmpty() && !consultas.isEmpty()) {
            identificado.removeAllViews();
            identificado.setVisibility(View.GONE);
            return;
        }
        estadoHallados.setText(enCola + (hallados.isEmpty() ? "No reconocí a ningún personaje: escribí su nombre."
                : hallados.size() + (hallados.size() == 1 ? " quedó" : " quedaron") + " sin tildar por dudas o repetidos: "
                + "tildá el correcto o tocá «Es otro personaje»."));
        contarHallados();
        if (consultas.isEmpty()) pedirNombre(candidatos);
    }

    /** Nombre escrito a mano (con los candidatos como sugerencias): va directo a la cola automática. */
    private void pedirNombre(List<String> candidatos) {
        e.capas.pedirTexto("¿Quién es? Nombre del personaje (mejor con la serie entre paréntesis)", "", "Crear la LoRA",
                candidatos == null || candidatos.isEmpty() ? null : candidatos,
                campo -> Sugerencias.enganchar(e, campo, null), nombre -> {
                    if (nombre == null || nombre.trim().isEmpty()) return;
                    identificado.removeAllViews();
                    identificado.setVisibility(View.GONE);
                    hallados.clear();
                    encolarAuto(nombre);
                    busqueda.setText("");
                });
    }

    private void pintarIdentificado(JSONObject r) {
        LinearLayout lado = identificado.getTag() instanceof LinearLayout ? (LinearLayout) identificado.getTag() : identificado;
        org.json.JSONArray personajes = r.optJSONArray("personajes");
        int n = personajes == null ? 0 : Math.min(personajes.length(), 5);
        boolean seguro = n > 0 && r.optBoolean("seguro");
        String aviso = seguro ? "" : n > 0 && personajes.optJSONObject(0).optDouble("prob") >= 0.35
                ? "No estoy del todo seguro: tocá el correcto o escribí su nombre."
                : n > 0 ? "No lo reconozco con seguridad: ¿es alguno de estos? Si no, escribí su nombre."
                : "No reconozco al personaje: escribí su nombre.";
        if (!aviso.isEmpty()) lado.addView(Estilo.nota(c, aviso));
        Capas.Flujo opciones = new Capas.Flujo(c, Estilo.dp(c, 8));
        for (int i = 0; i < n; i++) {
            JSONObject p = personajes.optJSONObject(i);
            String serie = p.optString("serie");
            String consulta = serie.isEmpty() ? p.optString("nombre") : p.optString("nombre") + " (" + serie + ")";
            TextView boton = Estilo.secundarioChico(c, p.optString("nombre") + " · " + Math.round(p.optDouble("prob") * 100) + " %");
            boton.setOnClickListener(v -> {
                busqueda.setText(consulta);
                busqueda.setSelection(consulta.length());
                e.capas.confirmar("¿Es " + p.optString("nombre") + "?", (serie.isEmpty() ? "" : "De " + serie + ". ")
                        + "Si es, la PC crea su LoRA sola (va a la cola automática).", "Crear la LoRA", false,
                        () -> { encolarAuto(consulta); busqueda.setText(""); });
            });
            opciones.addView(boton);
        }
        if (!seguro) {
            org.json.JSONArray series = r.optJSONArray("series");
            for (int i = 0; n == 0 && series != null && i < Math.min(series.length(), 3); i++) {
                String titulo = series.optString(i);
                TextView boton = Estilo.secundarioChico(c, "📺 " + titulo);
                boton.setOnClickListener(v -> { busqueda.setText(titulo); busqueda.setSelection(titulo.length()); });
                opciones.addView(boton);
            }
            // Ninguno de los candidatos: el nombre escrito va directo a la cola (con el aviso fijo de la preparación).
            TextView otro = Estilo.secundarioChico(c, n > 0 ? "✏️ Es otro: escribir el nombre" : "✏️ Escribir el nombre");
            ArrayList<String> candidatos = new ArrayList<>();
            for (int i = 0; i < n; i++) {
                JSONObject p = personajes.optJSONObject(i);
                candidatos.add(p.optString("serie").isEmpty() ? p.optString("nombre")
                        : p.optString("nombre") + " (" + p.optString("serie") + ")");
            }
            otro.setOnClickListener(v -> pedirNombre(candidatos));
            opciones.addView(otro);
            pedirNombre(candidatos);   // el proceso no queda parado: se pregunta enseguida
        }
        if (opciones.getChildCount() > 0) lado.addView(opciones, Estilo.arriba(c, 6));
        if (seguro) {
            JSONObject p = personajes.optJSONObject(0);
            String serie = p.optString("serie");
            String consulta = serie.isEmpty() ? p.optString("nombre") : p.optString("nombre") + " (" + serie + ")";
            if (!yaEnCola.contains(consulta)) encolarAuto(consulta);   // reconocido: arranca solo, sin preguntar
            lado.addView(Estilo.nota(c, "Es " + p.optString("nombre") + (serie.isEmpty() ? "" : ", de " + serie)
                    + " (" + Math.round(p.optDouble("prob") * 100) + " %): ya va a la cola automática."));
        }
    }

    private void encolarAuto(String consulta) {
        consulta = consulta == null ? "" : consulta.trim();
        if (consulta.isEmpty()) return;
        e.api.post("/api/entrenar/auto", EstudioNativo.obj("consulta", consulta, "cantidad", cantidadImagenes, "retrato", retratoAuto), (r, b, x) -> {
            if (x != null) { e.error(x); return; }
            retratoAuto = "";   // cada personaje de la cola lleva el suyo
            pintarRetratos();
            pintarAuto(r);
            e.tostada("La PC se encarga: busca, descarga, entrena y crea la ficha.");
        });
    }

    /** Los personajes de una serie (AniList, por la PC): se tocan los que se quieren y van a la cola como «Nombre (Serie)». */
    private void buscarSerie(String consulta) {
        consulta = consulta == null ? "" : consulta.trim();
        if (consulta.length() < 2) return;
        e.tostada("Buscando los personajes de «" + consulta + "»…");
        e.api.postLargo("/api/entrenar/serie", EstudioNativo.obj("consulta", consulta), 30_000, (r, b, x) -> {
            if (x != null) { e.error(x); return; }
            mostrarSerie(r);
        });
    }

    private void mostrarSerie(JSONObject r) {
        JSONArray personajes = r.optJSONArray("personajes");
        if (personajes == null || personajes.length() == 0) return;
        ArrayList<String> elegidos = new ArrayList<>();
        ArrayList<View> vistas = new ArrayList<>();
        vistas.add(Estilo.texto(c, r.optString("serie"), 18, Estilo.TEXTO, Estilo.NEGRITA));
        vistas.add(Estilo.nota(c, personajes.length() + " personajes, los principales y los más conocidos primero. "
                + "Tocá los que quieras y creá sus LoRA."));
        TextView crear = Estilo.boton(c, "Elegí personajes");
        crear.setEnabled(false);
        crear.setAlpha(0.5f);
        LinearLayout grilla = Estilo.columna(c);
        LinearLayout fila = null;
        int lado = 3;
        for (int i = 0; i < personajes.length(); i++) {
            JSONObject p = personajes.optJSONObject(i);
            if (p == null) continue;
            if (i % lado == 0) {
                fila = Estilo.fila(c);
                grilla.addView(fila, Estilo.arriba(c, i == 0 ? 0 : 8));
            }
            fila.addView(celdaSerie(p, elegidos, crear), celdaParams(i % lado));
        }
        int resto = personajes.length() % lado;
        if (resto != 0 && fila != null) for (int i = resto; i < lado; i++) fila.addView(new View(c), celdaParams(i));
        vistas.add(e.capas.espacio(10));
        vistas.add(grilla);
        JSONArray otras = r.optJSONArray("otras");
        if (otras != null && otras.length() > 0) {
            Capas.Flujo chips = new Capas.Flujo(c, Estilo.dp(c, 6));
            for (int i = 0; i < otras.length(); i++) {
                String titulo = otras.optString(i);
                TextView chip = Estilo.chip(c, titulo, false);
                chip.setOnClickListener(v -> { e.capas.cerrarHoja(); buscarSerie(titulo); });
                chips.addView(chip);
            }
            vistas.add(e.capas.espacio(10));
            vistas.add(Estilo.nota(c, "¿Otra obra?"));
            vistas.add(chips);
        }
        crear.setOnClickListener(v -> {
            if (elegidos.isEmpty()) return;
            e.capas.cerrarHoja();
            encolarVarios(new ArrayList<>(elegidos), 0);
        });
        vistas.add(e.capas.espacio(12));
        vistas.add(crear);
        e.capas.hoja(vistas.toArray(new View[0]));
    }

    private View celdaSerie(JSONObject p, List<String> elegidos, TextView crear) {
        LinearLayout celda = Estilo.columna(c);
        celda.setPadding(dp(4), dp(4), dp(4), dp(6));
        ImageView foto = new Cuadrada(c);
        foto.setScaleType(ImageView.ScaleType.CENTER_CROP);
        foto.setBackground(Estilo.redondo(Estilo.SUPERFICIE2, dp(12)));
        foto.setClipToOutline(true);
        String imagen = p.optString("imagen");
        if (!imagen.isEmpty()) {
            celda.addView(foto, new LinearLayout.LayoutParams(-1, -2));
            e.img.en(foto, "/api/entrenar/foto?url=" + EstudioNativo.enc(imagen), 240, null);
        } else {
            String inicial = p.optString("nombre").trim();
            TextView letra = Estilo.texto(c, inicial.isEmpty() ? "?" : inicial.substring(0, 1).toUpperCase(), 34,
                    Estilo.TEXTO, Estilo.NEGRITA);
            letra.setGravity(android.view.Gravity.CENTER);
            letra.setBackground(Estilo.redondo(Estilo.alfa(Estilo.VIOLETA, 0.22f), dp(12)));
            android.widget.FrameLayout marco = new android.widget.FrameLayout(c);
            marco.addView(foto, new android.widget.FrameLayout.LayoutParams(-1, -2));
            marco.addView(letra, new android.widget.FrameLayout.LayoutParams(-1, -1));
            celda.addView(marco, new LinearLayout.LayoutParams(-1, -2));
        }
        TextView nombreP = Estilo.texto(c, p.optString("nombre"), 12, Estilo.TEXTO, Estilo.FUERTE);
        nombreP.setMaxLines(2);
        nombreP.setGravity(android.view.Gravity.CENTER_HORIZONTAL);
        celda.addView(nombreP, Estilo.arriba(c, 4));
        JSONArray alias = p.optJSONArray("alias");
        String detalle = p.optString("rol") + (alias != null && alias.length() > 0 ? " · " + alias.optString(0) : "");
        TextView rol = Estilo.texto(c, detalle, 10, Estilo.SUAVE, Estilo.NORMAL);
        rol.setMaxLines(1);
        rol.setEllipsize(android.text.TextUtils.TruncateAt.END);
        rol.setGravity(android.view.Gravity.CENTER_HORIZONTAL);
        celda.addView(rol);
        String consulta = p.optString("consulta");
        Estilo.presionable(celda, 0.96f);
        celda.setOnClickListener(v -> {
            boolean marcar = !elegidos.contains(consulta);
            if (marcar) elegidos.add(consulta); else elegidos.remove(consulta);
            celda.setBackground(marcar ? Estilo.redondo(Estilo.alfa(Estilo.VIOLETA, 0.35f), dp(14)) : null);
            int n = elegidos.size();
            crear.setText(n == 0 ? "Elegí personajes" : n == 1 ? "Crear la LoRA" : "Crear " + n + " LoRA");
            crear.setEnabled(n > 0);
            crear.setAlpha(n > 0 ? 1f : 0.5f);
        });
        return celda;
    }

    private void encolarVarios(List<String> consultas, int i) {
        encolarVarios(consultas, i, new ArrayList<>());
    }

    /** Uno tras otro a la cola; si alguno no entra (ya estaba en la cola), sigue con los demás y avisa al final. */
    private void encolarVarios(List<String> consultas, int i, List<String> fallidos) {
        if (i >= consultas.size()) {
            int entraron = consultas.size() - fallidos.size();
            if (!fallidos.isEmpty()) e.capas.confirmar("No entraron a la cola", android.text.TextUtils.join("\n", fallidos),
                    "Entendido", false, () -> { });
            else e.tostada(entraron == 1 ? "La PC se encarga: busca, descarga, entrena y crea la ficha."
                    : "En cola " + entraron + " personajes: la PC los entrena uno tras otro.");
            return;
        }
        e.api.post("/api/entrenar/auto", EstudioNativo.obj("consulta", consultas.get(i), "cantidad", cantidadImagenes, "retrato", ""), (r, b, x) -> {
            if (x != null) fallidos.add(consultas.get(i) + ": " + x.getMessage());
            else pintarAuto(r);
            encolarVarios(consultas, i + 1, fallidos);
        });
    }

    private static final String ENLACE = "https?://\\S+";

    /** Desde un video: el enlace (se completa con el copiado, si es uno) y después el nombre, que es opcional. */
    private void pedirVideo() {
        String copiado = "";
        android.content.ClipboardManager portapapeles =
                (android.content.ClipboardManager) c.getSystemService(Context.CLIPBOARD_SERVICE);
        if (portapapeles != null && portapapeles.hasPrimaryClip() && portapapeles.getPrimaryClip().getItemCount() > 0) {
            CharSequence t = portapapeles.getPrimaryClip().getItemAt(0).getText();
            if (t != null && t.toString().trim().matches(ENLACE)) copiado = t.toString().trim();
        }
        e.capas.pedirTexto("Enlace del video (YouTube, etc.)", copiado, "Siguiente", null, enlace -> {
            if (enlace == null || !enlace.matches(ENLACE)) {
                if (enlace != null && !enlace.isEmpty()) e.tostada("Pegá el enlace completo del video (https://…).");
                return;
            }
            e.capas.pedirTexto("Nombre del personaje (opcional)", "", "Crear", null,
                    campo -> Sugerencias.enganchar(e, campo, null), nombre -> encolarVideo(enlace, nombre));
        });
    }

    private void encolarVideo(String enlace, String nombre) {
        e.api.post("/api/entrenar/auto", EstudioNativo.obj("consulta", nombre == null ? "" : nombre.trim(), "cantidad", 60,
                "retrato", retratoAuto, "video", enlace), (r, b, x) -> {
            if (x != null) { e.error(x); return; }
            retratoAuto = "";
            pintarRetratos();
            pintarAuto(r);
            e.tostada("La PC se encarga: baja el video, toma los fotogramas, entrena y crea la ficha.");
            // el proceso se ve enseguida: no espera al próximo sondeo
            e.api.get("/api/entrenar/estado", (r2, b2, x2) -> {
                if (x2 == null) mostrarEstado(r2);
                programar();
            });
        });
    }

    private void elegirRetrato(boolean auto) {
        if ((auto ? retratoAuto : retratoManual).isEmpty()) { buscarRetrato(auto); return; }
        e.capas.confirmar("Retrato de la ficha", "¿Quitar el retrato elegido? Después podés elegir otro.", "Quitar", true, () -> {
            if (auto) retratoAuto = ""; else retratoManual = "";
            pintarRetratos();
        });
    }

    private void buscarRetrato(boolean auto) {
        e.inicio.elegirImagenNativa(datos -> {
            if (datos == null) return;
            byte[] jpeg = PantallaCrear.reducir(datos, 1024);
            if (jpeg == null) { e.tostada("No se pudo leer la imagen."); return; }
            e.api.postBytes("/api/entrenar/retrato", jpeg, "image/jpeg", (r, b, x) -> {
                if (x != null) { e.error(x); return; }
                if (auto) retratoAuto = r.optString("retrato"); else retratoManual = r.optString("retrato");
                pintarRetratos();
                e.tostada("Retrato listo: queda en la ficha al terminar.");
            });
        });
    }

    private void pintarRetratos() {
        if (botonRetratoAuto != null) botonRetratoAuto.setText(retratoAuto.isEmpty()
                ? "🖼 Retrato del próximo personaje (opcional)" : "🖼 Retrato elegido ✓ · tocá para quitarlo");
        if (botonRetratoManual != null) botonRetratoManual.setText(retratoManual.isEmpty()
                ? "🖼 Retrato de la ficha (opcional)" : "🖼 Retrato elegido ✓ · tocá para quitarlo");
    }

    /** Barra con degradado y el porcentaje al lado. */
    private static final class Barra extends LinearLayout {
        private final View relleno, resto;
        private final TextView pct;

        Barra(Context c) {
            super(c);
            setOrientation(HORIZONTAL);
            setGravity(android.view.Gravity.CENTER_VERTICAL);
            LinearLayout pista = Estilo.fila(c);
            pista.setBackground(Estilo.redondo(Estilo.SUPERFICIE2, Estilo.dp(c, 999)));
            relleno = new View(c);
            relleno.setBackground(Estilo.grad(c, Estilo.dp(c, 999)));
            pista.addView(relleno, new LayoutParams(0, Estilo.dp(c, 8), 0));
            resto = new View(c);
            pista.addView(resto, new LayoutParams(0, Estilo.dp(c, 8), 1));
            addView(pista, new LayoutParams(0, -2, 1));
            pct = Estilo.texto(c, "", 12, Estilo.TEXTO, Estilo.FUERTE);
            pct.setGravity(android.view.Gravity.END);
            LayoutParams lp = new LayoutParams(Estilo.dp(c, 64), -2);
            lp.leftMargin = Estilo.dp(c, 8);
            addView(pct, lp);
        }

        /** fraccion 0-1; negativa = sin porcentaje conocido (barra casi vacía y «…»). */
        void poner(float fraccion, String texto) {
            float f = fraccion < 0 ? 0.02f : Math.max(0.005f, Math.min(1f, fraccion));
            ((LayoutParams) relleno.getLayoutParams()).weight = f;
            ((LayoutParams) resto.getLayoutParams()).weight = 1f - f;
            pct.setText(texto != null ? texto : fraccion < 0 ? "…"
                    : String.format(java.util.Locale.US, fraccion >= 0.1f ? "%.0f %%" : "%.1f %%", fraccion * 100));
            requestLayout();
        }
    }

    private static String reloj(int segundos) {
        return segundos >= 3600 ? (segundos / 3600) + " h " + (segundos / 60 % 60) + " min"
                : segundos >= 60 ? (segundos / 60) + " min " + String.format(java.util.Locale.US, "%02d s", segundos % 60)
                : segundos + " s";
    }

    /** El proceso del video: fase X de 6 con sus marcas, barra con %, qué hace, lo que falta y el registro. */
    private void pintarVideo(JSONObject v) {
        if (videoCaja == null) return;
        if (v == null) { videoCaja.setVisibility(View.GONE); return; }
        videoCaja.setVisibility(View.VISIBLE);
        JSONArray fases = v.optJSONArray("fases");
        int n = fases == null ? 6 : fases.length(), fase = v.optInt("fase", 1);
        String estadoVideo = v.optString("estado");
        boolean error = "error".equals(estadoVideo), listo = "terminado".equals(estadoVideo);
        String nombre = v.optString("nombre");
        String icono = error ? "⚠️ " : listo ? "✅ " : "🎬 ";
        videoTitulo.setText(icono + (nombre.isEmpty() ? "Video" : "«" + nombre + "»")
                + (listo ? " · terminado" : error ? " · se detuvo" : " · fase " + fase + " de " + n));
        StringBuilder marcas = new StringBuilder();
        for (int i = 0; i < n && fases != null; i++) {
            int numero = i + 1;
            String marca = listo || numero < fase ? "✓" : numero == fase ? (error ? "✗" : "▶") : "·";
            if (marcas.length() > 0) marcas.append("   ");
            marcas.append(marca).append(' ').append(fases.optString(i));
        }
        videoFases.setText(marcas);
        float pct = (float) v.optDouble("pct", 0) / 100f;
        if ("en cola".equals(estadoVideo)) videoBarra.poner(-1, "en cola");
        else videoBarra.poner(listo ? 1f : pct, (fase >= 6 && !listo ? "Entreno " : "")
                + String.format(java.util.Locale.US, pct >= 0.1f || listo ? "%.0f %%" : "%.1f %%", (listo ? 1f : pct) * 100));
        StringBuilder accion = new StringBuilder(v.optString("accion"));
        if (!v.isNull("restante") && v.has("restante") && !listo && !error) {
            int seg = Math.max(1, v.optInt("restante"));
            accion.append(accion.length() > 0 ? " · " : "").append("faltan ~").append(reloj(seg));
        }
        videoAccion.setText(accion);
        videoAccion.setVisibility(accion.length() > 0 ? View.VISIBLE : View.GONE);
        JSONArray detalle = v.optJSONArray("detalle");
        StringBuilder log = new StringBuilder();
        if (detalle != null) for (int i = Math.max(0, detalle.length() - 14); i < detalle.length(); i++) {
            if (log.length() > 0) log.append('\n');
            log.append(detalle.optString(i));
        }
        videoRegistro.setText(log);
        videoRegistro.setVisibility(log.length() > 0 ? View.VISIBLE : View.GONE);
    }

    private void pintarAuto(JSONObject a) {
        // Recién encolado: el servicio sigue la preparación (barra fija) y avisa si no encuentra imágenes.
        if (a != null && (a.optJSONObject("actual") != null || a.optJSONArray("cola") != null && a.optJSONArray("cola").length() > 0))
            Seguimiento.entreno(c);
        if (autoEstado == null) return;
        StringBuilder s = new StringBuilder();
        JSONObject actual = a == null ? null : a.optJSONObject("actual");
        boolean conVideo = estado != null && estado.optJSONObject("video") != null;
        // con un video en curso, su panel ya muestra la etapa con más detalle
        if (actual != null && !(conVideo && actual.has("video")))
            s.append(a.optBoolean("pausado") ? "⏸ En pausa · " : "⏳ ").append(actual.optString("etapa", "Preparando…"));
        JSONArray cola = a == null ? null : a.optJSONArray("cola");
        if (cola != null && cola.length() > 0) {
            if (s.length() > 0) s.append('\n');
            s.append("En cola: ");
            for (int i = 0; i < cola.length(); i++) s.append(i > 0 ? ", " : "").append(cola.optString(i));
        }
        JSONObject ultimo = a == null ? null : a.optJSONObject("ultimo");
        if (ultimo != null && actual == null && !conVideo) {
            if (s.length() > 0) s.append('\n');
            s.append(ultimo.optBoolean("ok") ? "✅ " : "⚠️ ").append(ultimo.optString("mensaje"));
        }
        autoEstado.setText(s);
        autoEstado.setVisibility(s.length() > 0 ? View.VISIBLE : View.GONE);
    }

    private void cambiarCantidad(int paso) {
        int nueva = Math.max(15, Math.min(80, cantidadImagenes + paso));
        if (nueva == cantidadImagenes) return;
        cantidadImagenes = nueva;
        cantidadTocada = android.os.SystemClock.elapsedRealtime();
        pintarCantidad();
        e.api.post("/api/entrenar/cantidad", EstudioNativo.obj("cantidad", nueva), (r, b, x) -> {
            if (x != null) e.tostada("No se pudo guardar la cantidad en la PC: " + x.getMessage());
        });
    }

    private void pintarCantidad() {
        if (cantidadTexto != null) cantidadTexto.setText(String.valueOf(cantidadImagenes));
    }

    private void mostrarEstado(JSONObject r) {
        estado = r;
        JSONObject automatico = r.optJSONObject("automatico");
        // la que recuerda la PC (puede haberla cambiado ahí); no pisa un toque reciente que todavía viaja
        if (automatico != null && automatico.has("cantidad_imagenes")
                && android.os.SystemClock.elapsedRealtime() - cantidadTocada > 4000) {
            cantidadImagenes = automatico.optInt("cantidad_imagenes", cantidadImagenes);
            pintarCantidad();
        }
        pintarAuto(r.optJSONObject("automatico"));
        pintarVideo(r.optJSONObject("video"));
        JSONArray lista = r.optJSONArray("datasets");
        if (lista != null) { datasets = lista; pintarDatasets(); }
        boolean corriendo = r.optBoolean("corriendo");
        JSONObject resultado = r.optJSONObject("resultado");
        JSONObject trabajo = r.optJSONObject("trabajo");
        String problema = r.optString("problema");
        JSONObject auto = r.optJSONObject("automatico");
        boolean preparando = auto != null && auto.optJSONObject("actual") != null;
        barra.setVisibility(corriendo || preparando ? View.VISIBLE : View.GONE);
        JSONArray enCola = auto == null ? null : auto.optJSONArray("cola");
        boolean hayCola = enCola != null && enCola.length() > 0;
        if (corriendo || preparando || hayCola) Seguimiento.entreno(c);   // sigue y avisa aunque se cierre la app
        boolean pausado = r.optBoolean("pausado");
        detener.setVisibility(corriendo || preparando ? View.VISIBLE : View.GONE);
        pausa.setVisibility(corriendo || preparando || pausado ? View.VISIBLE : View.GONE);
        pausa.setText(pausado ? "▶ Reanudar" : "⏸ Pausar");
        cancelarTodos.setVisibility(hayCola || (corriendo && preparando) ? View.VISIBLE : View.GONE);
        if (corriendo) {
            int paso = r.optInt("paso"), total = r.optInt("total");
            JSONObject fase = r.optJSONObject("fase");
            estadoTitulo.setText((pausado ? "⏸ En pausa «" : "⏳ Entrenando «") + r.optString("nombre", trabajo == null ? "LoRA" : trabajo.optString("nombre")) + "»");
            StringBuilder d = new StringBuilder();
            // fase N de M: antes de los pasos (dataset, imágenes, codificar, cargar), los pasos y después (calibrar)
            if (fase != null) d.append("Fase ").append(fase.optInt("n")).append(" de ").append(fase.optInt("de"))
                    .append(" · ").append(fase.optString("texto"));
            else if (r.optBoolean("preparando") || total <= 0) d.append("Preparando imágenes y modelo…");
            else d.append("Paso ").append(paso).append(" de ").append(total);
            if (total > 0) {
                if (!r.isNull("perdida") && r.has("perdida")) d.append(" · pérdida ").append(String.format(java.util.Locale.US, "%.4f", r.optDouble("perdida")));
                if (r.has("restante_min") && !r.isNull("restante_min")) d.append(" · faltan ~").append(Math.max(1, r.optInt("restante_min"))).append(" min");
            }
            estadoDetalle.setText(d);
            if (fase != null) barra.poner((float) fase.optDouble("pct", 0) / 100f, null);
            else barra.poner(total > 0 ? Math.min(1f, paso / (float) total) : -1f, null);
        } else if (preparando) {
            // antes de entrenar: busca, baja y filtra imágenes (o saca fotogramas del video); el último resultado no va acá
            JSONObject actual = auto.optJSONObject("actual");
            JSONObject video = r.optJSONObject("video");
            estadoTitulo.setText((pausado || auto.optBoolean("pausado") ? "⏸ En pausa «" : "⏳ Preparando «")
                    + actual.optString("nombre", actual.optString("consulta", "LoRA")) + "»");
            String etapa = video != null && !video.optString("accion").isEmpty() ? video.optString("accion")
                    : actual.optString("etapa", "Empezando…");
            estadoDetalle.setText(etapa + (video != null ? "" : " · después entrena solo"));
            if (video != null && video.has("pct")) barra.poner((float) video.optDouble("pct", 0) / 100f, null);
            else barra.poner(-1f, null);
        } else if (resultado != null && resultado.optBoolean("ok")) {
            estadoTitulo.setText("✅ LoRA lista");
            String extra = trabajo != null && !trabajo.optString("ficha").isEmpty() ? " Ya quedó en la ficha elegida." : "";
            if (resultado.has("fuerza")) extra = " Fuerza calibrada " + String.format(java.util.Locale.US, "%.2f", resultado.optDouble("fuerza")) + "." + extra;
            StringBuilder notas = new StringBuilder();
            JSONArray avisos = resultado.optJSONArray("notas");
            if (avisos != null) for (int i = 0; i < avisos.length(); i++) notas.append(' ').append(avisos.optString(i));
            estadoDetalle.setText(resultado.optString("archivo") + " · " + resultado.optInt("pasos") + " pasos · "
                    + Math.round(resultado.optInt("segundos") / 60f) + " min." + extra + notas);
        } else if (resultado != null) {
            estadoTitulo.setText("❌ El último entrenamiento falló");
            estadoDetalle.setText(resultado.optString("error", "Error desconocido."));
        } else {
            estadoTitulo.setText("Sin entrenamientos en curso");
            estadoDetalle.setText(problema.isEmpty() ? "Elegí un dataset con al menos " + MINIMO + " fotos y tocá Entrenar." : problema);
        }
        boolean conMuestra = !corriendo && !preparando && r.optBoolean("muestra") && trabajo != null;
        String ruta = conMuestra ? "/api/entrenar/muestra?v=" + (long) trabajo.optDouble("inicio") : "";
        if (!ruta.equals(muestraRuta)) {
            muestraRuta = ruta;
            muestra.setImageDrawable(null);
            if (conMuestra) e.img.en(muestra, ruta, 900, null);
        }
        muestra.setVisibility(conMuestra ? View.VISIBLE : View.GONE);
        if (corriendo && r.optJSONObject("fase") == null && total(r) > 0 && r.optInt("paso") >= total(r))
            estadoDetalle.setText("Entrenada · generando la imagen de muestra…");
        JSONArray registro = r.optJSONArray("registro");
        StringBuilder log = new StringBuilder();
        if (registro != null) for (int i = Math.max(0, registro.length() - 4); i < registro.length(); i++) {
            if (log.length() > 0) log.append('\n');
            log.append(registro.optString(i));
        }
        estadoRegistro.setText(log);
        estadoRegistro.setVisibility(log.length() > 0 && (corriendo || (resultado != null && !resultado.optBoolean("ok"))) ? View.VISIBLE : View.GONE);
        Estilo.habilitar(entrenar, !corriendo && problema.isEmpty() && !dataset.isEmpty());
        entrenar.setText(corriendo ? "Entrenando…" : "🧠 Entrenar en la PC");
    }

    // Datasets ----------------------------------------------------------------------------------------------

    private JSONObject datasetActual() {
        for (int i = 0; i < datasets.length(); i++) {
            JSONObject d = datasets.optJSONObject(i);
            if (d != null && d.optString("id").equals(dataset)) return d;
        }
        return null;
    }

    /** Buscador único: los datasets que coinciden (sin internet, al instante) y, con dos letras o más, lo que se puede
     *  hacer en internet con ese nombre: la LoRA automática, solo las imágenes o los personajes de la serie. */
    private void pintarBusqueda() {
        if (resultados == null || busqueda == null) return;
        resultados.removeAllViews();
        String q = busqueda.getText().toString().trim().replaceAll("\\s+", " ");
        String[] palabras = normal(q.replaceAll("\\(.*", "")).split(" ");
        boolean vacia = normal(q).isEmpty();
        int hallados = 0;
        for (int i = 0; i < datasets.length() && hallados < (vacia ? 3 : 6); i++) {
            JSONObject d = datasets.optJSONObject(i);
            if (d == null || !coincide(normal(d.optString("nombre")), palabras)) continue;
            if (hallados++ == 0) resultados.addView(Estilo.texto(c, vacia ? "Tus datasets" : "En esta PC", 12, Estilo.SUAVE, Estilo.FUERTE),
                    Estilo.arriba(c, 10));
            String id = d.optString("id");
            String origen = "pc".equals(d.optString("origen")) ? "💻 " : "📱 ";
            TextView o = Estilo.opcion(c, origen + d.optString("nombre") + "  ·  " + d.optInt("imagenes") + " fotos", false);
            if (id.equals(dataset)) o.setTextColor(Estilo.LILA);
            o.setOnClickListener(v -> {
                elegirDataset(id);
                e.tostada("Dataset «" + d.optString("nombre") + "» elegido: abajo están sus fotos y los ajustes.");
            });
            resultados.addView(o);
        }
        if (vacia) return;
        if (hallados == 0) resultados.addView(Estilo.nota(c, "Ningún dataset de la PC con ese nombre."), Estilo.arriba(c, 8));
        if (q.length() < 2) return;
        resultados.addView(Estilo.texto(c, "En internet", 12, Estilo.SUAVE, Estilo.FUERTE), Estilo.arriba(c, 12));
        Capas.Flujo acciones = new Capas.Flujo(c, dp(8));
        TextView crear = Estilo.botonChico(c, "✨ Crear la LoRA");
        crear.setContentDescription("Buscar, armar el dataset, entrenar y crear la ficha de " + q);
        crear.setOnClickListener(v -> { encolarAuto(q); busqueda.setText(""); });
        TextView imagenes = Estilo.secundarioChico(c, "🌐 Solo las imágenes");
        imagenes.setContentDescription("Bajar imágenes de " + q + " a un dataset nuevo, sin entrenar");
        imagenes.setOnClickListener(v -> buscarWeb(q));
        TextView serie = Estilo.secundarioChico(c, "📺 Personajes de la serie");
        serie.setContentDescription("Ver la lista de personajes de la serie " + q);
        serie.setOnClickListener(v -> buscarSerie(q));
        acciones.addView(crear);
        acciones.addView(imagenes);
        acciones.addView(serie);
        resultados.addView(acciones, Estilo.arriba(c, 6));
    }

    private static String normal(String s) {
        return java.text.Normalizer.normalize(s == null ? "" : s.toLowerCase(java.util.Locale.ROOT), java.text.Normalizer.Form.NFD)
                .replaceAll("\\p{M}", "").replaceAll("[^a-z0-9]+", " ").trim();
    }

    private static boolean coincide(String nombre, String[] palabras) {
        for (String p : palabras) if (!p.isEmpty() && !nombre.contains(p)) return false;
        return true;
    }

    private void pintarDatasets() {
        if (datasetActual() == null) dataset = "";
        if (dataset.isEmpty()) for (int i = 0; i < datasets.length(); i++) {
            JSONObject d = datasets.optJSONObject(i);
            if (d != null && "celular".equals(d.optString("origen"))) { elegirDataset(d.optString("id")); return; }
        }
        listaDatasets.removeAllViews();
        if (datasets.length() == 0) {
            listaDatasets.addView(Estilo.nota(c, "Todavía no hay datasets. Creá uno y subí fotos desde el celular."));
        }
        for (int i = 0; i < datasets.length(); i++) {
            JSONObject d = datasets.optJSONObject(i);
            if (d == null) continue;
            String id = d.optString("id");
            boolean activo = id.equals(dataset);
            String origen = "pc".equals(d.optString("origen")) ? "💻 " : "📱 ";
            TextView o = Estilo.opcion(c, (activo ? "● " : "○ ") + origen + d.optString("nombre") + "  ·  "
                    + d.optInt("imagenes") + " fotos, " + d.optInt("descritas") + " con descripción", false);
            if (activo) o.setTextColor(Estilo.LILA);
            o.setOnClickListener(v -> elegirDataset(id));
            listaDatasets.addView(o);
        }
        Estilo.habilitar(botonDataset, !dataset.isEmpty());
        pintarBusqueda();
        Estilo.habilitar(entrenar, !dataset.isEmpty() && !estado.optBoolean("corriendo") && estado.optString("problema").isEmpty());
    }

    private void elegirDataset(String id) {
        boolean cambio = !id.equals(dataset);
        dataset = id;
        JSONObject d = datasetActual();
        if (d != null && cambio) {
            nombre.setText(d.optString("nombre"));
            disparador.setText(sugerirDisparador(d.optString("nombre")));
            buscarBase(d.optString("nombre"));
        }
        if (d != null && !pasosTocados) {
            poniendoPasos = true;
            pasos.setText(String.valueOf(pasosSugeridos(d.optInt("imagenes"))));
            poniendoPasos = false;
        }
        pintarDatasets();
    }

    static int pasosSugeridos(int fotos) {
        return (int) (Math.round(Math.max(300, Math.min(1500, fotos * 13)) / 50.0) * 50);
    }

    private static String sugerirDisparador(String nombre) {
        String s = java.text.Normalizer.normalize(nombre.toLowerCase(java.util.Locale.ROOT), java.text.Normalizer.Form.NFD)
                .replaceAll("[^a-z0-9]", "");
        if (s.length() > 24) s = s.substring(0, 24);
        return s.length() < 2 ? "" : s;
    }

    private void crearDataset(String nombreNuevo) {
        if (nombreNuevo.isEmpty()) return;
        JSONObject cuerpo = new JSONObject();
        try { cuerpo.put("id", nombreNuevo); } catch (Exception ignorada) { }
        e.api.post("/api/entrenar/crear", cuerpo, (r, b, x) -> {
            if (x != null) { e.error(x); return; }
            datasets = r.optJSONArray("datasets") == null ? new JSONArray() : r.optJSONArray("datasets");
            elegirDataset(nombreNuevo);
            abrirDataset();
        });
    }

    /** Dataset desde cero con imágenes de internet y su descripción: Danbooru y, si no alcanza, Safebooru, Konachan,
     *  Yande.re, la web y Pinterest (la PC las etiqueta: puede tardar unos minutos). */
    private void buscarWeb(String consulta) {
        consulta = consulta == null ? "" : consulta.trim();
        if (consulta.isEmpty()) return;
        e.tostada("Buscando imágenes de «" + consulta + "»…");
        e.api.postLargo("/api/entrenar/web", EstudioNativo.obj("consulta", consulta, "cantidad", 30), 900_000, (r, b, x) -> {
            if (x != null) { e.error(x); return; }
            actualizarDatasets(r);
            elegirDataset(r.optString("id"));
            buscarBase(r.optString("personaje"));
            JSONArray otras = r.optJSONArray("otras_fuentes");
            String extra = "";
            if (otras != null && otras.length() > 0) {
                StringBuilder nombres = new StringBuilder();
                for (int i = 0; i < otras.length(); i++) nombres.append(i == 0 ? "" : ", ").append(otras.optString(i));
                extra = " También se buscó en " + nombres + ".";
            }
            mostrarFuentes(r, r.optInt("agregadas") + " referencias incorporadas al dataset." + extra);
            e.tostada(r.optInt("agregadas") + " imágenes de " + r.optString("personaje").replace('_', ' ')
                    + ". Revisalas antes de entrenar.");
            abrirDataset();
        });
    }

    private void mostrarFuentes(JSONObject r, String resumen) {
        String ficha = r.optString("ficha_oficial");
        String destino = ficha.isEmpty() ? r.optString("buscar_ficha") : ficha;
        String titulo = ficha.isEmpty() ? "Buscar ficha oficial" : "Ficha oficial";
        String pinterest = r.optString("pinterest");
        String enlaces = android.text.TextUtils.htmlEncode(resumen);
        if (destino.startsWith("https://")) enlaces += "<br><a href='" + android.text.TextUtils.htmlEncode(destino) + "'>" + titulo + "</a>";
        if (pinterest.startsWith("https://www.pinterest.com/")) enlaces += "<br><a href='" + android.text.TextUtils.htmlEncode(pinterest) + "'>Buscar en Pinterest</a>";
        baseEstado.setText(android.text.Html.fromHtml(enlaces, android.text.Html.FROM_HTML_MODE_COMPACT));
    }

    /** Descripción base del personaje desde Danbooru (puente /api/entrenar/rasgos); respeta lo escrito a mano. */
    private void buscarBase(String nombrePersonaje) {
        final String consulta = nombrePersonaje == null ? "" : nombrePersonaje.replace('_', ' ').trim().replaceAll("\\s+", " ");
        if (base == null || baseTocada || consulta.isEmpty() || consulta.equals(baseConsulta)) return;
        baseConsulta = consulta;
        baseEstado.setText("Buscando en internet los rasgos de «" + consulta + "»…");
        e.api.post("/api/entrenar/rasgos", EstudioNativo.obj("consulta", consulta), (r, b, x) -> {
            if (!consulta.equals(baseConsulta) || baseTocada || base == null) return;
            String texto = x == null && r != null ? r.optString("descripcion") : "";
            if (x == null && r != null) {
                String resumen = texto.isEmpty() ? "Referencias insuficientes para sugerir rasgos."
                        : "Rasgos sugeridos desde " + r.optInt("referencias") + " referencias de Danbooru.";
                mostrarFuentes(r, resumen);
            }
            if (texto.isEmpty()) {
                baseConsulta = "";
                baseEstado.setText("No encontré a «" + consulta + "» en internet: la descripción queda como estaba.");
                return;
            }
            poniendoBase = true;
            base.setText(texto);
            poniendoBase = false;
        });
    }

    // Fotos del dataset -------------------------------------------------------------------------------------

    private void abrirDataset() {
        JSONObject d = datasetActual();
        if (d == null) return;
        boolean deCelular = !"pc".equals(d.optString("origen"));
        LinearLayout hoja = Estilo.columna(c);
        hoja.addView(Estilo.texto(c, (deCelular ? "📱 " : "💻 ") + d.optString("nombre"), 18, Estilo.TEXTO, Estilo.NEGRITA));
        hoja.addView(Estilo.nota(c, "Tocá una foto para escribir su descripción (tags separados por comas). "
                + "Las fotos sin descripción usan la descripción general. Ideal: 15 a 40 fotos variadas."), Estilo.arriba(c, 6));
        LinearLayout botones = Estilo.fila(c);
        TextView agregar = Estilo.botonChico(c, "＋ Agregar fotos");
        agregar.setOnClickListener(v -> e.inicio.elegirImagenesNativas(this::subir));
        botones.addView(agregar, new LinearLayout.LayoutParams(-2, -2));
        if (deCelular) {
            TextView borrar = Estilo.chicoPeligro(c, "Borrar dataset");
            borrar.setOnClickListener(v -> e.capas.confirmar("Borrar dataset", "Se borran de la PC todas las fotos y descripciones de «"
                    + d.optString("nombre") + "». Las LoRAs ya entrenadas no se tocan.", "Borrar", true, () -> borrarDataset(d.optString("id"))));
            botones.addView(borrar, Estilo.margen(c, -2, -2, 0, 8));
        }
        hoja.addView(botones, Estilo.arriba(c, 12));
        subiendo = Estilo.nota(c, "");
        subiendo.setVisibility(View.GONE);
        hoja.addView(subiendo, Estilo.arriba(c, 8));
        grilla = Estilo.columna(c);
        hoja.addView(grilla, Estilo.arriba(c, 12));
        e.capas.hoja(hoja);
        cargarFotos();
    }

    private void cargarFotos() {
        String id = dataset;
        e.api.get("/api/entrenar/dataset?id=" + EstudioNativo.enc(id), (r, b, x) -> {
            if (grilla == null || !id.equals(dataset)) return;
            if (x != null) { e.error(x); return; }
            pintarFotos(r.optJSONArray("imagenes"));
        });
    }

    private void pintarFotos(JSONArray fotos) {
        grilla.removeAllViews();
        if (fotos == null || fotos.length() == 0) {
            grilla.addView(Estilo.nota(c, "Sin fotos todavía. Tocá «Agregar fotos» y elegí varias de la galería."));
            return;
        }
        int lado = 3;
        LinearLayout fila = null;
        for (int i = 0; i < fotos.length(); i++) {
            JSONObject f = fotos.optJSONObject(i);
            if (f == null) continue;
            if (i % lado == 0) {
                fila = Estilo.fila(c);
                grilla.addView(fila, Estilo.arriba(c, i == 0 ? 0 : 6));
            }
            fila.addView(celda(f), celdaParams(i % lado));
        }
        int resto = fotos.length() % lado;
        if (resto != 0 && fila != null) for (int i = resto; i < lado; i++) fila.addView(new View(c), celdaParams(i));
        grilla.addView(Estilo.nota(c, fotos.length() + " fotos" + (fotos.length() < MINIMO ? " · hacen falta al menos " + MINIMO : "")), Estilo.arriba(c, 10));
    }

    private LinearLayout.LayoutParams celdaParams(int columna) {
        LinearLayout.LayoutParams p = new LinearLayout.LayoutParams(0, -2, 1);
        if (columna > 0) p.leftMargin = dp(6);
        return p;
    }

    private View celda(JSONObject f) {
        android.widget.FrameLayout marco = new android.widget.FrameLayout(c);
        ImageView foto = new Cuadrada(c);
        foto.setScaleType(ImageView.ScaleType.CENTER_CROP);
        foto.setBackground(Estilo.redondo(Estilo.SUPERFICIE2, dp(12)));
        foto.setClipToOutline(true);
        marco.addView(foto, new android.widget.FrameLayout.LayoutParams(-1, -2));
        e.img.en(foto, ruta(f, false), 320, null);
        if (!f.optString("descripcion").isEmpty()) {
            TextView marca = Estilo.texto(c, "✎", 12, android.graphics.Color.WHITE, Estilo.NEGRITA);
            marca.setPadding(dp(7), dp(3), dp(7), dp(3));
            marca.setBackground(Estilo.redondo(Estilo.alfa(Estilo.VIOLETA, 0.9f), dp(999)));
            android.widget.FrameLayout.LayoutParams p = new android.widget.FrameLayout.LayoutParams(-2, -2, android.view.Gravity.END | android.view.Gravity.BOTTOM);
            p.setMargins(0, 0, dp(5), dp(5));
            marco.addView(marca, p);
        }
        Estilo.presionable(marco, 0.96f);
        marco.setOnClickListener(v -> abrirFoto(f));
        return marco;
    }

    private String ruta(JSONObject f, boolean grande) {
        return "/api/entrenar/miniatura?id=" + EstudioNativo.enc(dataset) + "&archivo=" + EstudioNativo.enc(f.optString("archivo"))
                + "&v=" + f.optLong("v") + (grande ? "&t=grande" : "");
    }

    private void abrirFoto(JSONObject f) {
        LinearLayout hoja = Estilo.columna(c);
        ImageView foto = new Cuadrada(c);
        foto.setScaleType(ImageView.ScaleType.FIT_CENTER);
        foto.setBackground(Estilo.redondo(Estilo.SUPERFICIE2, dp(14)));
        foto.setClipToOutline(true);
        hoja.addView(foto, new LinearLayout.LayoutParams(-1, -2));
        e.img.en(foto, ruta(f, true), 900, null);
        hoja.addView(Estilo.campoTitulo(c, "Descripción"), Estilo.arriba(c, 12));
        EditText texto = Estilo.area(c, "Ej.: 1girl, solo, red hair, smile, school uniform, outdoors", 3);
        texto.setText(f.optString("descripcion"));
        hoja.addView(texto, Estilo.arriba(c, 6));
        hoja.addView(Estilo.nota(c, "Describí lo que cambia entre fotos (ropa, pose, fondo). La palabra de activación se agrega sola."), Estilo.arriba(c, 4));
        LinearLayout botones = Estilo.fila(c);
        TextView guardar = Estilo.boton(c, "Guardar");
        TextView borrar = Estilo.peligro(c, "Borrar foto");
        botones.addView(guardar, new LinearLayout.LayoutParams(-2, -2));
        botones.addView(borrar, Estilo.margen(c, -2, -2, 0, 8));
        hoja.addView(botones, Estilo.arriba(c, 12));
        guardar.setOnClickListener(v -> {
            JSONObject cuerpo = new JSONObject();
            try { cuerpo.put("id", dataset).put("archivo", f.optString("archivo")).put("texto", texto.getText().toString()); }
            catch (Exception ignorada) { }
            Estilo.habilitar(guardar, false);
            e.api.post("/api/entrenar/descripcion", cuerpo, (r, b, x) -> {
                Estilo.habilitar(guardar, true);
                if (x != null) { e.error(x); return; }
                e.capas.cerrarHoja();
                e.tostada("Descripción guardada");
                cargarFotos();
                refrescarEstado();
            });
        });
        borrar.setOnClickListener(v -> {
            JSONObject cuerpo = new JSONObject();
            try { cuerpo.put("id", dataset).put("archivo", f.optString("archivo")); } catch (Exception ignorada) { }
            e.api.post("/api/entrenar/borrar", cuerpo, (r, b, x) -> {
                if (x != null) { e.error(x); return; }
                e.capas.cerrarHoja();
                cargarFotos();
                actualizarDatasets(r);
            });
        });
        e.capas.hoja(hoja);
    }

    private void subir(List<Uri> uris) {
        if (uris == null || uris.isEmpty() || subiendoFotos) return;
        subiendoFotos = true;
        String id = dataset;
        int[] hechas = {0, 0};
        Runnable[] siguiente = new Runnable[1];
        siguiente[0] = () -> {
            int i = hechas[0] + hechas[1];
            if (i >= uris.size()) {
                subiendoFotos = false;
                if (subiendo != null) {
                    subiendo.setText(hechas[1] == 0 ? "✓ " + hechas[0] + " fotos subidas." : "✓ " + hechas[0] + " subidas, " + hechas[1] + " no se pudieron leer.");
                }
                cargarFotos();
                refrescarEstado();
                return;
            }
            if (subiendo != null) { subiendo.setVisibility(View.VISIBLE); subiendo.setText("Subiendo " + (i + 1) + " de " + uris.size() + "…"); }
            e.inicio.fotoDataset(uris.get(i), datos -> {
                if (datos == null) { hechas[1]++; siguiente[0].run(); return; }
                e.api.postBytes("/api/entrenar/subir?id=" + EstudioNativo.enc(id) + "&nombre=foto.jpg", datos, "image/jpeg", (r, b, x) -> {
                    if (x != null) {
                        subiendoFotos = false;
                        if (subiendo != null) subiendo.setText("Se cortó la subida: " + x.getMessage());
                        e.error(x);
                        cargarFotos();
                        return;
                    }
                    hechas[0]++;
                    siguiente[0].run();
                });
            });
        };
        siguiente[0].run();
    }

    private void borrarDataset(String id) {
        JSONObject cuerpo = new JSONObject();
        try { cuerpo.put("id", id); } catch (Exception ignorada) { }
        e.api.post("/api/entrenar/borrar", cuerpo, (r, b, x) -> {
            if (x != null) { e.error(x); return; }
            e.capas.cerrarHoja();
            grilla = null;
            dataset = "";
            actualizarDatasets(r);
            e.tostada("Dataset borrado");
        });
    }

    /** Etiquetas Danbooru (en inglés, con guion bajo) de cualquier foto, calculadas en la PC sin internet; se copian
     *  de un toque, con guion bajo o con espacios. */
    private void etiquetarFoto(android.net.Uri uri) {
        LinearLayout hoja = Estilo.columna(c);
        hoja.addView(Estilo.texto(c, "Etiquetas Danbooru", 18, Estilo.TEXTO, Estilo.NEGRITA));
        android.widget.ImageView vista = new android.widget.ImageView(c);
        vista.setAdjustViewBounds(true);
        vista.setMaxHeight(dp(220));
        hoja.addView(vista, Estilo.arriba(c, 10));
        TextView estado = Estilo.nota(c, "Leyendo la foto…");
        hoja.addView(estado, Estilo.arriba(c, 8));
        TextView salida = Estilo.texto(c, "", 14, Estilo.TEXTO, null);
        salida.setTextIsSelectable(true);
        hoja.addView(salida, Estilo.arriba(c, 8));
        android.widget.CheckBox espacios = Estilo.interruptor(c, "Con espacios en vez de guion bajo", false);
        hoja.addView(espacios, Estilo.arriba(c, 6));
        TextView copiar = Estilo.boton(c, "Copiar");
        Estilo.habilitar(copiar, false);
        hoja.addView(copiar, Estilo.arriba(c, 12));
        String[] crudo = {""};
        Runnable mostrar = () -> {
            if (!espacios.isChecked()) { salida.setText(crudo[0]); return; }
            StringBuilder t = new StringBuilder();
            for (String et : crudo[0].split(", ")) {   // los emoticonos (^_^, >_<) llevan el guion bajo de verdad
                if (t.length() > 0) t.append(", ");
                t.append(et.length() <= 3 ? et : et.replace('_', ' '));
            }
            salida.setText(t);
        };
        espacios.setOnCheckedChangeListener((v, si) -> mostrar.run());
        copiar.setOnClickListener(v -> {
            android.content.ClipboardManager portapapeles =
                    (android.content.ClipboardManager) c.getSystemService(Context.CLIPBOARD_SERVICE);
            if (portapapeles == null || salida.length() == 0) return;
            portapapeles.setPrimaryClip(android.content.ClipData.newPlainText("Etiquetas Danbooru", salida.getText()));
            e.tostada("Etiquetas copiadas");
        });
        e.capas.hoja(hoja);
        e.inicio.fotoDataset(uri, crudoFoto -> {
            byte[] jpeg = crudoFoto == null ? null : PantallaCrear.reducir(crudoFoto, 1024);
            if (jpeg == null) { estado.setText("No se pudo leer la foto."); return; }
            vista.setImageBitmap(Imagenes.decodificar(jpeg, 480));
            estado.setText("Etiquetando en la PC… (la primera vez baja los etiquetadores, unos 1,2 GB)");
            e.api.postBytesLargo("/api/entrenar/etiquetar", jpeg, "image/jpeg", 900_000, (r, b, x) -> {
                if (x != null || r == null || r.optString("texto").isEmpty()) {
                    estado.setText(x != null ? String.valueOf(x.getMessage()) : "No se pudieron sacar etiquetas de esta foto.");
                    return;
                }
                JSONArray etiquetas = r.optJSONArray("etiquetas");
                StringBuilder reconoce = new StringBuilder();
                for (int i = 0; etiquetas != null && i < etiquetas.length(); i++) {
                    JSONObject et = etiquetas.optJSONObject(i);
                    if (et == null || "general".equals(et.optString("tipo"))) continue;
                    reconoce.append(reconoce.length() > 0 ? ", " : " · reconoce: ").append(et.optString("etiqueta"));
                }
                estado.setText((etiquetas == null ? 0 : etiquetas.length()) + " etiquetas" + reconoce);
                crudo[0] = r.optString("texto");
                mostrar.run();
                Estilo.habilitar(copiar, true);
            });
        });
    }

    /** Hoja con una casilla por dataset (los de la PC no se borran desde acá): borra de una vez los ya usados. */
    private void elegirParaBorrar() {
        LinearLayout hoja = Estilo.columna(c);
        hoja.addView(Estilo.texto(c, "Borrar datasets", 18, Estilo.TEXTO, Estilo.NEGRITA));
        hoja.addView(Estilo.nota(c, "Tildá los que ya usaste. Se borran de la PC sus fotos y descripciones; "
                + "las LoRAs entrenadas y sus fichas no se tocan."), Estilo.arriba(c, 6));
        java.util.ArrayList<android.widget.CheckBox> casillas = new java.util.ArrayList<>();
        for (int i = 0; i < datasets.length(); i++) {
            JSONObject d = datasets.optJSONObject(i);
            if (d == null || "pc".equals(d.optString("origen"))) continue;
            android.widget.CheckBox b = Estilo.interruptor(c, d.optString("nombre") + "  ·  " + d.optInt("imagenes") + " fotos", false);
            b.setTag(d.optString("id"));
            casillas.add(b);
            hoja.addView(b);
        }
        if (casillas.isEmpty()) hoja.addView(Estilo.nota(c, "No hay datasets para borrar."), Estilo.arriba(c, 10));
        TextView borrar = Estilo.peligro(c, "Borrar marcados");
        Estilo.habilitar(borrar, false);
        for (android.widget.CheckBox b : casillas) b.setOnCheckedChangeListener((v, si) -> {
            int n = 0;
            for (android.widget.CheckBox x : casillas) if (x.isChecked()) n++;
            borrar.setText(n > 1 ? "Borrar " + n + " marcados" : n == 1 ? "Borrar el marcado" : "Borrar marcados");
            Estilo.habilitar(borrar, n > 0);
        });
        borrar.setOnClickListener(v -> {
            JSONArray ids = new JSONArray();
            for (android.widget.CheckBox x : casillas) if (x.isChecked()) ids.put(String.valueOf(x.getTag()));
            if (ids.length() == 0) return;
            e.capas.confirmar("Borrar datasets", "Se borran " + ids.length() + (ids.length() == 1 ? " dataset" : " datasets")
                    + " de la PC. No se puede deshacer.", "Borrar", true, () -> borrarDatasets(ids));
        });
        hoja.addView(borrar, Estilo.arriba(c, 14));
        e.capas.hoja(hoja);
    }

    private void borrarDatasets(JSONArray ids) {
        e.api.post("/api/entrenar/borrar", EstudioNativo.obj("ids", ids), (r, b, x) -> {
            if (x != null) { e.error(x); return; }
            e.capas.cerrarHojas();
            actualizarDatasets(r);
            JSONArray fallidos = r == null ? null : r.optJSONArray("fallidos");
            int borrados = r == null ? 0 : r.optInt("borrados");
            if (fallidos != null && fallidos.length() > 0) {
                StringBuilder t = new StringBuilder("Se borraron " + borrados + ". Estos no:");
                for (int i = 0; i < fallidos.length(); i++) t.append("\n").append(fallidos.optString(i));
                e.capas.confirmar("Borrar datasets", t.toString(), "Entendido", false, () -> { });
            } else {
                e.tostada(borrados == 1 ? "Dataset borrado" : borrados + " datasets borrados");
            }
        });
    }

    private void actualizarDatasets(JSONObject r) {
        if (r != null && r.optJSONArray("datasets") != null) { datasets = r.optJSONArray("datasets"); pintarDatasets(); }
    }

    private void refrescarEstado() {
        e.api.get("/api/entrenar/estado", (r, b, x) -> { if (x == null) mostrarEstado(r); });
    }

    // Trabajo -----------------------------------------------------------------------------------------------

    private void iniciar(boolean reemplazar) {
        if (dataset.isEmpty()) return;
        JSONObject cuerpo = new JSONObject();
        try {
            cuerpo.put("id", dataset)
                    .put("nombre", nombre.getText().toString().trim())
                    .put("disparador", disparador.getText().toString().trim())
                    .put("base", base.getText().toString().trim())
                    .put("pasos", numero(pasos, 0))
                    .put("rango", Integer.parseInt(rango))
                    .put("resolucion", Integer.parseInt(resolucion))
                    .put("descarga", descarga.isChecked())
                    .put("ficha", ficha)
                    .put("fuerza", decimal(fuerza, 0.9))
                    .put("retrato", retratoManual)
                    .put("reemplazar", reemplazar);
        } catch (Exception ignorada) { }
        Estilo.habilitar(entrenar, false);
        e.api.post("/api/entrenar/iniciar", cuerpo, (r, b, x) -> {
            if (x instanceof Conexion.RespuestaError && ((Conexion.RespuestaError) x).estado == 409
                    && String.valueOf(x.getMessage()).startsWith("Ya existe")) {
                Estilo.habilitar(entrenar, true);
                e.capas.confirmar("Ya existe esa LoRA", x.getMessage(), "Reemplazar", true, () -> iniciar(true));
                return;
            }
            if (x != null) { Estilo.habilitar(entrenar, true); e.error(x); return; }
            retratoManual = "";
            pintarRetratos();
            e.tostada("Entrenamiento enviado a la PC");
            refrescarEstado();
            programar();
        });
    }

    /** Cancelar en curso (entrenamiento o personaje automático que se prepara) o, con todos, también la cola. */
    private void pausar(boolean pausar) {
        Estilo.habilitar(pausa, false);
        e.api.post("/api/entrenar/" + (pausar ? "pausar" : "reanudar"), new JSONObject(), (r, b, x) -> {
            Estilo.habilitar(pausa, true);
            if (x != null) { e.error(x); return; }
            if (!r.optBoolean("ok")) { e.tostada(r.optString("error", "No había nada para pausar")); return; }
            e.tostada(r.optBoolean("pausado") ? "En pausa · tocá «Reanudar» para seguir en el mismo paso" : "Reanudado");
            refrescarEstado();
        });
    }

    private void cancelar(boolean todos) {
        e.api.post("/api/entrenar/cancelar", EstudioNativo.obj("todos", todos), (r, b, x) -> {
            if (x != null) { e.error(x); return; }
            int quitados = r.optInt("quitados");
            e.tostada(!r.optBoolean("ok") ? "No había nada para cancelar"
                    : todos ? "Cancelado todo" + (quitados > 0 ? " · " + quitados + " quitados de la cola" : "")
                    : "Cancelado el entrenamiento en curso");
            pintarAuto(r.optJSONObject("automatico"));
            refrescarEstado();
        });
    }

    private static int total(JSONObject r) {
        return r.optInt("total");
    }

    private static int numero(EditText campo, int defecto) {
        try { return Integer.parseInt(campo.getText().toString().trim()); } catch (Exception x) { return defecto; }
    }

    private static double decimal(EditText campo, double defecto) {
        try { return Double.parseDouble(campo.getText().toString().trim().replace(',', '.')); } catch (Exception x) { return defecto; }
    }

    /** ImageView cuadrada: el alto copia el ancho. */
    static final class Cuadrada extends ImageView {
        Cuadrada(Context c) { super(c); }
        @Override protected void onMeasure(int w, int h) { super.onMeasure(w, w); setMeasuredDimension(getMeasuredWidth(), getMeasuredWidth()); }
    }
}
