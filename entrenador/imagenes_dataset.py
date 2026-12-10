"""Imágenes de otras fuentes (Safebooru, Konachan, Yande.re, la web y Pinterest) a un dataset de LoRA.

Se usa cuando Danbooru no encuentra al personaje o tiene pocas imágenes. El puente arma la lista de direcciones
(puente/fuentes_extra.py); este script, con el Python de ComfyUI como video_dataset.py, las baja, las etiqueta
con el etiquetador WD (las de la web no traen etiquetas y las de los otros boorus usan otro vocabulario) y se
queda solo con el personaje solo, apto, a color y con su pelo y ojos:

1. Fuera lo explícito, las fotos y el cosplay, los cómics, bocetos, chibis, hojas de personaje y las imágenes con
   varios personajes.
2. El personaje: el que reconoce el etiquetador con el nombre pedido; si no lo conoce, el pelo y los ojos que más
   se repiten en las imágenes de los boorus (que traen la etiqueta del personaje) o, sin ellas, en todas.
3. Fuera los repetidos, también los que ya están en el dataset (Safebooru copia a Danbooru).
4. Cada imagen se guarda con su .txt: 1girl/1boy, adult, solo y lo que ve el etiquetador, sin el nombre del
   personaje (lo reemplaza el disparador al entrenar).

Escribe «ETAPA: …» y «DETALLE: …» mientras avanza, «AVANCE {json}» con el porcentaje y termina con una línea
«RESULTADO {json}».
"""
import argparse
import json
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from urllib.parse import quote
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parent))
from video_dataset import (FIRMA, FUERA, NO_FIRMA, VARIOS, Etiquetador, con_texto, detalle, distancia,  # noqa: E402
                           elegir_personaje, etapa, firma, huella, preparar_librerias, preparar_modelos,
                           recortar_texto, repetido)

NAVEGADOR = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
             "Chrome/131.0 Safari/537.36")
MAXIMO_BYTES = 12_000_000
LADO_MINIMO = 512
LADO_GUARDADO = 2048
HUELLA_IGUAL = 30
# Lo que no enseña el diseño del personaje (o no corresponde a un dataset apto).
DESCARTE = {"comic", "4koma", "monochrome", "greyscale", "sketch", "lineart", "multiple_views", "chibi",
            "super_deformed", "cosplay", "photorealistic", "realistic", "photo_(medium)", "3d", "figure",
            "character_sheet", "reference_sheet", "text_focus", "variations", "collage", "split_screen",
            "silhouette", "pixel_art", "faceless", "loli", "shota", "child", "aged_down", "nude", "completely_nude",
            "nipples", "pussy", "penis", "sex", "panties", "pantyshot", "underwear", "bikini", "foot_focus",
            "ass_focus", "breast_focus", "censored", "mosaic_censoring", "parody", "meme", "blurry", "dark",
            "eye_focus", "out_of_frame", "head_out_of_frame", "too_many", "cropped_torso", "letterboxed",
            # fotos de productos (almohadas, pósters, llaveros) y trazos que no son los de la obra: le enseñan a la
            # LoRA otra cara (Azuma Himari tenía una almohada, un acrílico y fan art en acuarela y pop art)
            "dakimakura_(medium)", "poster_(object)", "photo_background", "product_placement", "merchandise",
            "keychain", "bag_charm", "button_badge", "traditional_media", "watercolor_(medium)", "oekaki",
            "retro_artstyle", "glitch", "halftone"}
# Parecido con el diseño oficial (CCIP, el modelo del identificador): de la web y Pinterest se descarta lo que queda
# a más de DISTANCIA_LEJOS veces la distancia típica entre las imágenes fieles (con Azuma Himari, 6 de 8 fan art
# quedaban en la mitad más lejana), y el resto se ordena de más a menos parecido.
DISTANCIA_LEJOS = 2.0
DISTANCIA_MINIMA = 0.09   # nunca se descarta por debajo de esto (1 − coseno) / 2
FIELES = ("oficial-", "referencia-", "video-", "captura-")
NO_APTO = {"questionable", "explicit"}


def avance(pct):
    print("AVANCE " + json.dumps({"pct": round(max(0.0, min(100.0, pct)), 1)}), flush=True)


def bajar(fila):
    for url in (fila["url"], fila.get("alterna")):
        if not url:
            continue
        try:
            # Algunas webs devuelven rutas con espacios o acentos sin codificar
            url = quote(url.strip(), safe=":/?&=%#+,;@!~*'()[]$")
            pedido = Request(url, headers={"User-Agent": NAVEGADOR, "Accept": "image/*"})
            with urlopen(pedido, timeout=15) as respuesta:
                datos = respuesta.read(MAXIMO_BYTES + 1)
            if len(datos) <= MAXIMO_BYTES:
                return fila, datos
        except Exception:  # noqa: BLE001 — una imagen que no baja no corta la búsqueda
            continue
    return fila, None


def decodificar(datos):
    import cv2
    import numpy as np
    imagen = cv2.imdecode(np.frombuffer(datos, np.uint8), cv2.IMREAD_UNCHANGED)
    if imagen is None or imagen.ndim < 2:
        return None
    if imagen.ndim == 2:
        imagen = cv2.cvtColor(imagen, cv2.COLOR_GRAY2BGR)
    elif imagen.shape[2] == 4:   # transparencia sobre blanco
        alfa = imagen[:, :, 3:4].astype(np.float32) / 255
        imagen = (imagen[:, :, :3] * alfa + 255 * (1 - alfa)).astype(np.uint8)
    return imagen[:, :, ::-1].copy()   # RGB


def clasificar(etiquetador, rgb):
    """(generales, personajes, clasificación) de una imagen entera."""
    from video_dataset import UMBRAL_PERSONAJE
    probs = etiquetador.probabilidades(rgb)
    generales, personajes, clases = {}, {}, {}
    for i, (nombre, categoria, p) in enumerate(zip(etiquetador.nombres, etiquetador.categorias, probs)):
        if categoria == 9:
            clases[nombre] = float(p)
        elif categoria == 4 and p >= UMBRAL_PERSONAJE:
            personajes[nombre] = float(p)
        elif categoria == 0 and p >= etiquetador.umbral(i):
            generales[nombre] = float(p)
    return generales, personajes, max(clases, key=clases.get) if clases else "general"


def firma_referencia(etiquetador, urls):
    """Pelo y ojos de las imágenes oficiales del personaje (no se guardan en el dataset); vacío si no hay."""
    cuenta = Counter()
    for url in urls[:3]:
        _fila, datos = bajar({"url": url})
        rgb = decodificar(datos) if datos else None
        if rgb is not None:
            generales, _personajes, _clase = clasificar(etiquetador, rgb)
            cuenta.update(firma(generales))
    return {t for t, _ in cuenta.most_common(4)}


def motivo(c, elegido, principales, buscado):
    g = c["generales"]
    if c["clase"] in NO_APTO:
        return "no apta"
    if DESCARTE & set(g):
        return "cómic, boceto, foto o cosplay"
    if con_texto(g):
        return "con texto, firma o marco"   # la LoRA lo aprendería y lo escribiría en todas las escenas
    if any(t in g for t in VARIOS) or g.get("solo", 0) < 0.5:
        return "varios personajes"
    if elegido and c["personajes"] and elegido not in c["personajes"]:
        return "otro personaje"
    # una imagen de booru con la etiqueta del personaje vale aunque el etiquetador dude del color con la luz
    if principales and not (buscado and buscado in c["etiquetas"]) \
            and len(set(c["firma"]) & principales) * 2 < len(principales):
        return "otro pelo u ojos"
    return ""


def parecido_oficial(buenos, salida, herramientas, motivos):
    """Compara la web y Pinterest con las imágenes fieles (lo de la web oficial y lo que ya está en el dataset
    como oficial, referencia o captura) con CCIP. Guarda en cada una su distancia (para ordenarlas) y saca las
    muy lejanas: otro trazo, otra cara. Sin dos fieles o sin el modelo, no toca nada."""
    import numpy as np
    from PIL import Image
    web = [c for c in buenos if c["fuente"] in ("web", "pinterest")]
    referencias = [c["imagen"] for c in buenos if c["fuente"] == "oficial"]
    for archivo in sorted(Path(salida).iterdir()) if Path(salida).is_dir() else []:
        if len(referencias) >= 24:
            break
        if archivo.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp") and archivo.stem.lower().startswith(FIELES):
            try:
                with Image.open(archivo) as imagen:
                    referencias.append(np.array(imagen.convert("RGB")))
            except OSError:
                continue
    if not web or len(referencias) < 2:
        return buenos
    try:
        import galeria_ccip
        ccip = galeria_ccip.Ccip(galeria_ccip.carpeta_de(herramientas), liviano=True)

        def vectores(imagenes):
            return np.concatenate([ccip.vectores(imagenes[i:i + 16]) for i in range(0, len(imagenes), 16)])
        fieles, candidatos = vectores(referencias), vectores([c["imagen"] for c in web])
    except Exception as error:  # noqa: BLE001 — sin CCIP se sigue con el orden de siempre
        detalle(f"Sin comparación de parecido ({type(error).__name__}).")
        return buenos
    # distancia típica entre fieles: el promedio de las tres más cercanas de cada una
    propias = [float(np.sort((1 - fieles @ v) / 2)[1:4].mean()) for v in fieles]
    tope = max(DISTANCIA_MINIMA, DISTANCIA_LEJOS * float(np.median(propias)))
    lejos = set()
    for c, v in zip(web, candidatos):
        c["distancia"] = float(np.sort((1 - fieles @ v) / 2)[:3].mean())
        if c["distancia"] > tope:
            lejos.add(id(c))
    if lejos:
        motivos["lejos del diseño oficial (CCIP)"] += len(lejos)
    detalle(f"Parecido con {len(referencias)} imágenes fieles: {len(web) - len(lejos)} de {len(web)} de la web y "
            "Pinterest quedan, de la más parecida a la menos.")
    return [c for c in buenos if id(c) not in lejos]


def leyenda(c, principales):
    g = c["generales"]
    sujeto = "1boy" if g.get("1boy", 0) > g.get("1girl", 0) else "1girl"

    def sirve(t):
        if FUERA.match(t) or t in ("1girl", "1boy", "solo", "adult"):
            return False
        return not (principales and FIRMA.search(t) and t not in NO_FIRMA and t not in principales)
    etiquetas = [t for t, _ in sorted(g.items(), key=lambda kv: -kv[1]) if sirve(t)]
    return ", ".join(dict.fromkeys([sujeto, "adult", "solo", *etiquetas]))


def huellas_existentes(carpeta):
    import cv2
    import numpy as np
    salida = []
    for archivo in Path(carpeta).iterdir() if carpeta and Path(carpeta).is_dir() else []:
        if archivo.suffix.lower() not in (".png", ".jpg", ".jpeg", ".webp"):
            continue
        imagen = cv2.imdecode(np.fromfile(str(archivo), np.uint8), cv2.IMREAD_COLOR)
        if imagen is not None:
            salida.append(huella(imagen[:, :, ::-1]))
    return salida


def guardar(c, carpeta, texto):
    import cv2
    rgb = c["imagen"]
    datos, extension = c["datos"], c["extension"]
    if not datos or max(rgb.shape[:2]) > LADO_GUARDADO or extension not in (".png", ".jpg", ".webp"):
        escala = LADO_GUARDADO / max(rgb.shape[:2])
        if escala < 1:
            rgb = cv2.resize(rgb, (int(rgb.shape[1] * escala), int(rgb.shape[0] * escala)),
                             interpolation=cv2.INTER_AREA)
        ok, codificada = cv2.imencode(".jpg", rgb[:, :, ::-1], [cv2.IMWRITE_JPEG_QUALITY, 94])
        if not ok:
            return None
        datos, extension = codificada.tobytes(), ".jpg"
    nombre = c["id"]
    (carpeta / f"{nombre}{extension}").write_bytes(datos)
    (carpeta / f"{nombre}.txt").write_text(texto, encoding="utf-8")
    return f"{nombre}{extension}"


def extension_de(datos):
    if datos[:8] == b"\x89PNG\r\n\x1a\n":
        return ".png"
    if datos[:3] == b"\xff\xd8\xff":
        return ".jpg"
    if datos[:4] == b"RIFF" and datos[8:12] == b"WEBP":
        return ".webp"
    return ".otro"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--pedido", required=True, help="JSON: urls, personaje, consulta, cantidad, existentes")
    parser.add_argument("--salida", required=True)
    parser.add_argument("--herramientas", required=True)
    o = parser.parse_args()
    pedido = json.loads(Path(o.pedido).read_text(encoding="utf-8"))
    cantidad = max(1, int(pedido.get("cantidad") or 30))
    buscado = pedido.get("personaje") or ""
    existentes = {str(n).rsplit(".", 1)[0] for n in pedido.get("existentes") or []}
    filas = [f for f in pedido.get("urls") or [] if f.get("id") not in existentes][:max(60, cantidad * 4)]
    salida = Path(o.salida)
    salida.mkdir(parents=True, exist_ok=True)

    herramientas = Path(o.herramientas)
    etapa("Preparando el etiquetador de anime…")
    avance(0)
    preparar_librerias(herramientas / "lib")
    modelo, tags, _caras = preparar_modelos(herramientas / "modelos")
    avance(5)

    etapa(f"Bajando {len(filas)} imágenes de otras fuentes…")
    bajadas, fallidas = [], 0
    inicio = time.time()
    with ThreadPoolExecutor(8) as pool:
        for i, futuro in enumerate(as_completed([pool.submit(bajar, f) for f in filas]), 1):
            fila, datos = futuro.result()
            if datos:
                bajadas.append((fila, datos))
            else:
                fallidas += 1
            if i % 8 == 0:
                avance(5 + 35 * i / max(1, len(filas)))
    detalle(f"Bajadas {len(bajadas)} de {len(filas)} en {int(time.time() - inicio)} s"
            + (f" ({fallidas} no respondieron)." if fallidas else "."))

    etapa("Etiquetando las imágenes con el etiquetador WD…")
    etiquetador = Etiquetador(modelo, tags)
    candidatos, motivos, motivos_recorte = [], Counter(), Counter()
    for i, (fila, datos) in enumerate(bajadas, 1):
        rgb = decodificar(datos)
        if rgb is None:
            motivos["no es una imagen"] += 1
            continue
        if min(rgb.shape[:2]) < LADO_MINIMO:
            motivos["muy chica"] += 1
            continue
        generales, personajes, clase = clasificar(etiquetador, rgb)
        original = None
        if clase not in NO_APTO and not DESCARTE & set(generales) and con_texto(generales):
            # una firma o un usuario en el borde: se recorta y se vuelve a mirar
            recorte = recortar_texto(etiquetador, rgb, con_texto(generales), LADO_MINIMO)
            if recorte is not None:
                original = huella(rgb)
                rgb, datos = recorte, b""
                generales, personajes, clase = clasificar(etiquetador, rgb)
                motivos_recorte["recortadas para sacar la firma"] += 1
        candidatos.append({"id": fila["id"], "fuente": fila["fuente"], "etiquetas": set(fila.get("etiquetas") or []),
                           "imagen": rgb, "datos": datos, "extension": extension_de(datos), "generales": generales,
                           "personajes": personajes, "clase": clase, "firma": firma(generales),
                           "huella": huella(rgb), "original": original, "tipo": "imagen", "distancia": 0.0})
        if i % 4 == 0:
            avance(40 + 45 * i / max(1, len(bajadas)))

    etapa("Eligiendo las imágenes del personaje…")
    # el personaje: primero lo que dicen los boorus (traen su etiqueta), si hay suficientes
    con_etiqueta = [c for c in candidatos if buscado and buscado in c["etiquetas"]]
    base = con_etiqueta if len(con_etiqueta) >= 5 else candidatos
    principales, elegido = elegir_personaje(base, buscado or pedido.get("consulta", ""))
    referencia = firma_referencia(etiquetador, pedido.get("referencias") or [])
    if referencia:
        # la imagen oficial (AniList) manda sobre el pelo y los ojos más repetidos de la web, que pueden ser de
        # otro personaje de la obra; el personaje del etiquetador solo vale si coincide con ella
        detalle("Pelo y ojos de la imagen oficial: " + ", ".join(sorted(referencia)) + ".")
        if elegido and not buscado:
            propios = Counter(t for c in base if elegido in c["personajes"] for t in c["firma"])
            if len(set(t for t, _ in propios.most_common(4)) & referencia) * 2 < len(referencia):
                elegido = ""
        if not elegido:
            principales = referencia
    if elegido:
        detalle(f"El etiquetador reconoce al personaje: {elegido}.")
    if principales:
        detalle("Pelo y ojos del personaje: " + ", ".join(sorted(principales)) + ".")
    buenos = []
    for c in candidatos:
        razon = motivo(c, elegido, principales, buscado)
        if razon:
            motivos[razon] += 1
        else:
            buenos.append(c)
    buenos = parecido_oficial(buenos, salida, herramientas, motivos)
    # la web oficial primero, después los boorus (más fiables) y al final la web y Pinterest, de la más parecida
    # al diseño oficial a la menos; los repetidos fuera, también contra el dataset
    buenos.sort(key=lambda c: (c["fuente"] != "oficial", not (buscado and buscado in c["etiquetas"]),
                               c["fuente"] in ("web", "pinterest"), c["distancia"]))
    vistas = huellas_existentes(salida)
    elegidos = []
    for c in buenos:
        # una recortada se compara también con su original (la misma imagen puede venir entera de otra fuente)
        propias = [c["huella"]] + ([c["original"]] if c["original"] is not None else [])
        # y con las ya elegidas: la misma ilustración con otro encuadre o tamaño (Safebooru y Yande.re la copian
        # recortada) da casi las mismas etiquetas aunque la huella cambie
        if (any(distancia(p, h) <= HUELLA_IGUAL for p in propias for h in vistas)
                or any(repetido(c, u) for u in elegidos)):
            motivos["repetida"] += 1
            continue
        vistas.extend(propias)
        elegidos.append(c)
        if len(elegidos) >= cantidad:
            break
    if motivos_recorte:
        detalle(f"{motivos_recorte['recortadas para sacar la firma']} con firma o marco en el borde, recortadas.")
    if motivos:
        detalle("Descartadas: " + " · ".join(f"{n} {m}" for m, n in motivos.most_common() if n) + ".")

    etapa(f"Guardando {len(elegidos)} imágenes con su descripción…")
    archivos, fuentes = [], Counter()
    for c in elegidos:
        nombre = guardar(c, salida, leyenda(c, principales))
        if nombre:
            archivos.append(nombre)
            fuentes[c["fuente"]] += 1
    cuenta = Counter(t for c in elegidos for t in leyenda(c, principales).split(", "))
    base_texto = [t for t, n in cuenta.most_common() if n * 2 >= max(1, len(elegidos))][:40]
    avance(100)
    print("RESULTADO " + json.dumps({"ok": True, "cantidad": len(archivos), "archivos": archivos,
                                      "personaje": elegido, "fuentes": dict(fuentes),
                                      "base": ", ".join(base_texto)}, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    try:
        main()
    except Exception as error:  # noqa: BLE001 — el programa muestra el motivo
        print("RESULTADO " + json.dumps({"ok": False, "error": str(error)}, ensure_ascii=False), flush=True)
        sys.exit(1)
