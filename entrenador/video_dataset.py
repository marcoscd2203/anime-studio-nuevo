"""Del enlace de un video a un dataset de LoRA: fotogramas del personaje, recortados y descritos.

Corre con el Python de ComfyUI (python_embeded), igual que entrenar_lora.py. Las piezas que ComfyUI no trae
(yt-dlp, onnxruntime, OpenCV) se instalan aparte en --herramientas/lib, sin tocar las librerías del motor; el
etiquetador WD (anime) y el detector de caras anime se descargan una sola vez a --herramientas/modelos.

Es la técnica que se usa a mano para una LoRA precisa desde un video:
1. Bajar el video (hasta 1080p, solo imagen).
2. Tomar un fotograma cada medio segundo y descartar los oscuros, borrosos y los de transición.
3. Encontrar las caras anime y recortar un cuadrado alrededor de cada una (cabeza arriba, el cuerpo debajo).
4. Etiquetar cada recorte con el etiquetador WD y quedarse con el personaje principal: el que más aparece
   o el que coincide con el nombre pedido. Los chibi y los recortes con varios personajes se descartan.
5. Sacar los casi repetidos y repartir los elegidos a lo largo de todo el video.
6. Guardar cada recorte con su .txt: rasgos, ropa (escote incluido), encuadre, pose, expresión y fondo, más
   «anime_screencap» para que el disparador no se quede con el estilo del video.

Avanza escribiendo líneas «ETAPA: …» y termina con una línea «RESULTADO {json}».
"""
import argparse
import csv
import json
import re
import shutil
import subprocess
import sys
import tempfile
import time
from collections import Counter
from pathlib import Path

# OpenCV 4: la 5 ya no trae los detectores en cascada que usa el de caras anime.
PAQUETES = ("yt-dlp", "onnxruntime", "opencv-python-headless<5")
ETIQUETADOR = "SmilingWolf/wd-vit-tagger-v3"
CARAS_XML = "https://raw.githubusercontent.com/nagadomi/lbpcascade_animeface/master/lbpcascade_animeface.xml"
CADA = 0.5            # segundos entre fotogramas mirados
UMBRAL = 0.35         # etiquetas generales del etiquetador
UMBRAL_PERSONAJE = 0.6
LADO_MINIMO = 320     # recortes más chicos que esto no sirven para entrenar a 512
LADO_GUARDADO = 1024
MAXIMO_MINUTOS = 30   # de videos más largos se mira solo esta parte, repartida
# Etiquetas que no describen la imagen o que atarían algo que no es del personaje.
FUERA = re.compile(r"^(rating_|general$|sensitive$|questionable$|explicit$|signature|watermark|artist_name|"
                   r"twitter_username|web_address|subtitled|english_text|japanese_text|text_focus|"
                   r"(.*_)?logo$|copyright_name|character_name|dated|letterboxed|border|pillarboxed)")
# Pelo y ojos: la firma del personaje para separarlo del resto de los que salen en el video.
ESCOTE = re.compile(r"(^|_)(cleavage|cutout|neckline)($|_)")
FIRMA = re.compile(r"_(hair|eyes)$")
NO_FIRMA = {"long_hair", "short_hair", "medium_hair", "very_long_hair", "absurdly_long_hair", "very_short_hair",
            "hair_between_eyes", "closed_eyes", "half-closed_eyes", "multicolored_hair", "two-tone_hair",
            "streaked_hair", "gradient_hair", "floating_hair", "messy_hair", "wet_hair", "hair_over_eyes",
            "one_eye_closed", "empty_eyes", "glowing_eyes", "heterochromia", "hair_ornament", "colored_inner_hair"}
VARIOS = {"multiple_girls", "multiple_boys", "2girls", "3girls", "4girls", "5girls", "6+girls", "2boys", "3boys",
          "1girl 1boy", "group", "crowd"}


def etapa(texto):
    print(f"ETAPA: {texto}", flush=True)


# Herramientas ---------------------------------------------------------------------------------
def preparar_librerias(lib):
    """Instala yt-dlp, onnxruntime y OpenCV en una carpeta propia la primera vez (sin dependencias: numpy ya
    está en ComfyUI) y la suma al final de sys.path, así nunca reemplaza una librería del motor."""
    lib.mkdir(parents=True, exist_ok=True)
    if str(lib) not in sys.path:
        sys.path.append(str(lib))
    faltan = []
    for paquete, modulo, pieza in zip(PAQUETES, ("yt_dlp", "onnxruntime", "cv2"),
                                      ("YoutubeDL", "InferenceSession", "CascadeClassifier")):
        try:
            if not hasattr(__import__(modulo), pieza):
                raise ImportError(modulo)
        except ImportError:
            faltan.append(paquete)
    if faltan:
        etapa("Instalando las herramientas de video (una sola vez)…")
        subprocess.run([sys.executable, "-s", "-m", "pip", "install", "--disable-pip-version-check", "-q",
                        "--no-deps", "--upgrade", "--target", str(lib), *faltan], check=True,
                       stdout=sys.stdout, stderr=sys.stdout)
        import importlib
        importlib.invalidate_caches()


def preparar_modelos(carpeta):
    carpeta.mkdir(parents=True, exist_ok=True)
    modelo, tags, caras = carpeta / "wd-vit-tagger-v3.onnx", carpeta / "wd-vit-tagger-v3.csv", carpeta / "animeface.xml"
    if not (modelo.is_file() and tags.is_file()):
        etapa("Descargando el etiquetador de anime (unos 380 MB, una sola vez)…")
        from huggingface_hub import hf_hub_download
        with tempfile.TemporaryDirectory(dir=carpeta) as tmp:
            shutil.move(hf_hub_download(ETIQUETADOR, "selected_tags.csv", local_dir=tmp), tags)
            shutil.move(hf_hub_download(ETIQUETADOR, "model.onnx", local_dir=tmp), modelo)
    if not caras.is_file():
        import urllib.request
        etapa("Descargando el detector de caras anime…")
        with urllib.request.urlopen(CARAS_XML, timeout=60) as respuesta:
            datos = respuesta.read()
        if b"<opencv_storage>" not in datos[:4096]:   # va después del comentario con la licencia (~1 KB)
            raise RuntimeError("No se pudo descargar el detector de caras.")
        caras.write_bytes(datos)
    return modelo, tags, caras


# Video ----------------------------------------------------------------------------------------
def bajar_video(url, carpeta):
    """Un archivo local se usa tal cual; un enlace se baja con yt-dlp (solo imagen, hasta 1080p, sin ffmpeg)."""
    if Path(url).is_file():
        return Path(url), Path(url).stem
    import yt_dlp
    etapa("Descargando el video…")
    ultimo = [0.0]

    def avance(d):
        if d.get("status") == "downloading" and time.time() - ultimo[0] > 2:
            ultimo[0] = time.time()
            total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
            if total:
                etapa(f"Descargando el video… {int(d.get('downloaded_bytes', 0) * 100 / total)}%")

    opciones = {
        "format": "bv*[height<=1080][ext=mp4]/bv*[height<=1080]/b[height<=1080]/b",
        "outtmpl": str(carpeta / "video.%(ext)s"), "noplaylist": True, "quiet": True, "no_warnings": True,
        "progress_hooks": [avance], "retries": 5, "concurrent_fragment_downloads": 4,
    }
    with yt_dlp.YoutubeDL(opciones) as ydl:
        info = ydl.extract_info(url, download=True)
        archivo = Path(ydl.prepare_filename(info))
    if not archivo.is_file():
        encontrados = sorted(carpeta.glob("video.*"))
        if not encontrados:
            raise RuntimeError("No se pudo descargar el video.")
        archivo = encontrados[0]
    return archivo, str(info.get("title") or "")


def fotogramas(archivo):
    """(segundo, imagen RGB) cada CADA segundos, leyendo el video con PyAV (viene con ComfyUI)."""
    import av
    with av.open(str(archivo)) as contenedor:
        stream = contenedor.streams.video[0]
        stream.thread_type = "AUTO"
        duracion = float(stream.duration * stream.time_base) if stream.duration else (
            contenedor.duration / 1_000_000 if contenedor.duration else 0)
        paso = CADA if not duracion or duracion <= MAXIMO_MINUTOS * 60 else duracion / (MAXIMO_MINUTOS * 120)
        siguiente = 0.25
        for frame in contenedor.decode(stream):
            if frame.time is None or frame.time < siguiente:
                continue
            siguiente = frame.time + paso
            yield frame.time, duracion, frame.to_ndarray(format="rgb24")


# Etiquetador ----------------------------------------------------------------------------------
class Etiquetador:
    def __init__(self, modelo, tags):
        import onnxruntime as ort
        proveedores = [p for p in ("CUDAExecutionProvider", "CPUExecutionProvider") if p in ort.get_available_providers()]
        self.sesion = ort.InferenceSession(str(modelo), providers=proveedores)
        self.entrada = self.sesion.get_inputs()[0]
        self.lado = int(self.entrada.shape[1])
        with open(tags, encoding="utf-8") as f:
            filas = list(csv.DictReader(f))
        self.nombres = [f["name"] for f in filas]
        self.categorias = [int(f["category"]) for f in filas]

    def __call__(self, rgb):
        import cv2
        import numpy as np
        alto, ancho = rgb.shape[:2]
        lado = max(alto, ancho)
        lienzo = np.full((lado, lado, 3), 255, np.uint8)
        lienzo[(lado - alto) // 2:(lado - alto) // 2 + alto, (lado - ancho) // 2:(lado - ancho) // 2 + ancho] = rgb
        lienzo = cv2.resize(lienzo, (self.lado, self.lado), interpolation=cv2.INTER_AREA)
        entrada = lienzo[:, :, ::-1].astype(np.float32)[None]   # BGR, 0-255, como lo entrenaron
        probs = self.sesion.run(None, {self.entrada.name: entrada})[0][0]
        generales, personajes = {}, {}
        for nombre, categoria, p in zip(self.nombres, self.categorias, probs):
            if categoria == 4 and p >= UMBRAL_PERSONAJE:
                personajes[nombre] = float(p)
            elif categoria == 0 and p >= UMBRAL:
                generales[nombre] = float(p)
        return generales, personajes


# Recortes -------------------------------------------------------------------------------------
def nitidez(gris):
    import cv2
    return float(cv2.Laplacian(gris, cv2.CV_64F).var())


def huella(rgb):
    """dHash de 16×16: dos recortes casi iguales tienen huellas a pocos bits de distancia."""
    import cv2
    import numpy as np
    chico = cv2.resize(cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY), (17, 16), interpolation=cv2.INTER_AREA)
    return np.packbits(chico[:, 1:] > chico[:, :-1]).tobytes()


def distancia(a, b):
    return sum(bin(x ^ y).count("1") for x, y in zip(a, b))


def recortes(rgb, detector):
    """Un cuadrado por cara: la cabeza arriba y el cuerpo debajo, tan grande como entre en el cuadro (un
    primer plano queda de retrato, una figura lejana de cuerpo entero). Si el detector no encuentra ninguna
    cara (estilos muy dibujados, de perfil, de espaldas), tres cuadrados de alto completo: izquierda, centro
    y derecha; el etiquetador decide después en cuál está el personaje solo. Devuelve (recorte, de_cara)."""
    import cv2
    alto, ancho = rgb.shape[:2]
    escala = 960 / max(alto, ancho)
    chico = cv2.resize(rgb, (int(ancho * escala), int(alto * escala)), interpolation=cv2.INTER_AREA)
    gris = cv2.equalizeHist(cv2.cvtColor(chico, cv2.COLOR_RGB2GRAY))
    caras = detector.detectMultiScale(gris, scaleFactor=1.06, minNeighbors=4, minSize=(32, 32))
    salida = []
    for x, y, w, h in (caras if len(caras) else []):
        x, y, w, h = (int(v / escala) for v in (x, y, w, h))
        lado = int(min(alto, ancho, max(LADO_MINIMO, w * 7.5)))
        if lado < LADO_MINIMO:
            continue
        cx = x + w // 2
        x0 = max(0, min(ancho - lado, cx - lado // 2))
        y0 = max(0, min(alto - lado, y - int(lado * 0.12)))
        salida.append((rgb[y0:y0 + lado, x0:x0 + lado].copy(), True))
    if not salida:
        lado = min(alto, ancho)
        for x0 in dict.fromkeys((0, (ancho - lado) // 2, ancho - lado)):
            for y0 in dict.fromkeys((0, (alto - lado) // 2, alto - lado)):
                salida.append((rgb[y0:y0 + lado, x0:x0 + lado].copy(), False))
    return salida


def firma(generales):
    return tuple(sorted(t for t in generales if FIRMA.search(t) and t not in NO_FIRMA))


def elegir_personaje(candidatos, buscado):
    """El personaje del video: el de la etiqueta de personaje buscada si el etiquetador la reconoce, si no el
    color de pelo y ojos que más se repite. Devuelve (firma de pelo y ojos, etiqueta de personaje o "")."""
    buscado = re.sub(r"[^a-z0-9]+", "", (buscado or "").lower())
    personajes = Counter(p for c in candidatos for p in c["personajes"])
    elegido = ""
    if buscado:
        elegido = next((p for p, _ in personajes.most_common()
                        if buscado in re.sub(r"[^a-z0-9]+", "", re.sub(r"_\(.*?\)", "", p))
                        or re.sub(r"[^a-z0-9]+", "", re.sub(r"_\(.*?\)", "", p)) in buscado), "")
    if not elegido and personajes:
        p, n = personajes.most_common(1)[0]
        elegido = p if n >= max(4, len(candidatos) // 5) else ""
    base = [c for c in candidatos if elegido in c["personajes"]] if elegido else candidatos
    colores = Counter(t for c in base for t in c["firma"])
    principales = {t for t, n in colores.most_common(4) if n * 3 >= len(base)}
    return principales, elegido


def leyenda(generales):
    """Las etiquetas del recorte, de la más segura a la menos, con el estilo del video primero."""
    etiquetas = [t for t, _ in sorted(generales.items(), key=lambda kv: -kv[1]) if not FUERA.match(t)]
    return ", ".join(dict.fromkeys(["anime_screencap", *etiquetas]))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", required=True)
    parser.add_argument("--salida", required=True)
    parser.add_argument("--herramientas", required=True)
    parser.add_argument("--personaje", default="")
    parser.add_argument("--cantidad", type=int, default=60)
    o = parser.parse_args()
    import numpy as np

    herramientas = Path(o.herramientas)
    preparar_librerias(herramientas / "lib")
    modelo, tags, caras_xml = preparar_modelos(herramientas / "modelos")
    import cv2
    salida = Path(o.salida)
    salida.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="video-", dir=herramientas))
    try:
        archivo, titulo = bajar_video(o.url.strip(), tmp)
        etiquetador = Etiquetador(modelo, tags)
        detector = cv2.CascadeClassifier(str(caras_xml))
        candidatos, previo, mirados = [], None, 0
        for segundo, duracion, rgb in fotogramas(archivo):
            mirados += 1
            if mirados % 20 == 0:
                avance = f" {int(segundo * 100 / duracion)}%" if duracion else ""
                etapa(f"Buscando al personaje en los fotogramas…{avance} ({len(candidatos)} recortes)")
            gris = cv2.cvtColor(cv2.resize(rgb, (320, 180)), cv2.COLOR_RGB2GRAY)
            if gris.mean() < 30 or gris.std() < 12:
                continue   # negro, fundido o un color liso
            if previo is not None and np.abs(gris.astype(np.int16) - previo).mean() > 70:
                previo = gris.astype(np.int16)
                continue   # destello o corte a mitad de una transición
            previo = gris.astype(np.int16)
            for recorte, de_cara in recortes(rgb, detector):
                gris_r = cv2.cvtColor(cv2.resize(recorte, (512, 512), interpolation=cv2.INTER_AREA), cv2.COLOR_RGB2GRAY)
                generales, personajes = etiquetador(recorte)
                candidatos.append({"segundo": segundo, "cuadro": mirados, "imagen": recorte, "generales": generales,
                                   "personajes": personajes, "firma": firma(generales), "de_cara": de_cara,
                                   "nitidez": nitidez(gris_r), "huella": huella(recorte)})
        if not candidatos:
            raise RuntimeError("No se encontró ninguna cara de anime en el video.")
        etapa(f"Eligiendo al personaje entre {len(candidatos)} recortes…")
        principales, elegido = elegir_personaje(candidatos, o.personaje)
        buenos = []
        for c in candidatos:
            g = c["generales"]
            if elegido and c["personajes"] and elegido not in c["personajes"]:
                continue   # el etiquetador reconoce a otro personaje
            if principales and len(set(c["firma"]) & principales) * 2 < len(principales):
                continue   # otro color de pelo u ojos
            if g.get("chibi", 0) > 0.5 or any(t in g for t in VARIOS):
                continue   # chibi o varios personajes en el recorte
            if g.get("eye_focus", 0) > 0.35 or g.get("close-up", 0) > 0.7:
                continue   # solo los ojos o media cara: no enseña la cara entera
            if not c["de_cara"] and not (g.get("solo", 0) > 0.5 and len(set(c["firma"]) & principales)):
                continue   # cuadrado sin cara detectada: solo si el personaje está entero y solo
            buenos.append(c)
        # De los cuadrados sin cara, uno por fotograma: el que más ve al personaje (el que lo corta por el
        # borde ve menos pelo y ojos y baja la seguridad del etiquetador).
        def puntaje(c):
            g = c["generales"]
            return sum(g.get(t, 0) for t in principales) + g.get("solo", 0) + g.get("1girl", 0) + g.get("1boy", 0)
        mejor = {}
        for c in buenos:
            if not c["de_cara"] and (c["cuadro"] not in mejor or puntaje(c) > puntaje(mejor[c["cuadro"]])):
                mejor[c["cuadro"]] = c
        buenos = [c for c in buenos if c["de_cara"] or mejor.get(c["cuadro"]) is c]
        # Los borrosos fuera (por debajo de la mitad de la nitidez típica) y los casi repetidos, el más nítido gana.
        tipica = float(np.median([c["nitidez"] for c in buenos]))
        buenos = [c for c in buenos if c["nitidez"] >= tipica * 0.45]
        unicos = []
        for c in sorted(buenos, key=lambda c: -c["nitidez"]):
            if all(distancia(c["huella"], u["huella"]) > 26 for u in unicos):
                unicos.append(c)
        unicos.sort(key=lambda c: c["segundo"])
        if len(unicos) < 12:
            raise RuntimeError(f"Solo se encontraron {len(unicos)} fotogramas distintos del personaje; hacen falta "
                               "12. Probá con un video donde aparezca más.")
        # Repartidos en todo el video, con lugar para primeros planos y planos enteros.
        if len(unicos) > o.cantidad:
            indices = np.linspace(0, len(unicos) - 1, o.cantidad).round().astype(int)
            unicos = [unicos[i] for i in dict.fromkeys(indices.tolist())]
        etapa(f"Guardando {len(unicos)} fotogramas con su descripción…")
        for viejo in salida.glob("video-*"):
            viejo.unlink()
        for i, c in enumerate(unicos, 1):
            imagen = c["imagen"]
            if imagen.shape[0] > LADO_GUARDADO:
                imagen = cv2.resize(imagen, (LADO_GUARDADO, LADO_GUARDADO), interpolation=cv2.INTER_AREA)
            nombre = f"video-{i:03d}-{int(c['segundo'] * 10):05d}"
            ok, png = cv2.imencode(".png", imagen[:, :, ::-1])
            if not ok:
                continue
            (salida / f"{nombre}.png").write_bytes(png.tobytes())
            (salida / f"{nombre}.txt").write_text(leyenda(c["generales"]), encoding="utf-8")
        cuenta = Counter(t for c in unicos for t in c["generales"] if not FUERA.match(t))
        base = [t for t, n in cuenta.most_common() if n * 2 >= len(unicos)][:40]
        # el escote del traje se ve en pocos cuadros (capa, pelo, encuadre): con uno de cada siete ya es del diseño
        base += [t for t, n in cuenta.most_common() if ESCOTE.search(t) and n * 7 >= len(unicos) and t not in base][:4]
        print("RESULTADO " + json.dumps({"ok": True, "cantidad": len(unicos), "personaje": elegido,
                                          "titulo": titulo, "base": ", ".join(base)}, ensure_ascii=False),
              flush=True)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    try:
        main()
    except Exception as error:  # noqa: BLE001 — el programa muestra el motivo
        print("RESULTADO " + json.dumps({"ok": False, "error": str(error) or type(error).__name__},
                                        ensure_ascii=False), flush=True)
        sys.exit(1)
