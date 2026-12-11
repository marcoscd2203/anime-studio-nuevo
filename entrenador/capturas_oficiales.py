"""Capturas del anime sacadas de la web oficial: recorta cada figura de las escenas y se queda con las del personaje.

La web oficial de un anime trae escenas de cada episodio (historia, especiales, noticias) con el trazo y los colores
exactos del anime, pero con varios personajes. Por cada imagen: la imagen entera y un recorte por cara (de cuerpo y,
si la cara está lejos, de retrato, como el armado por video); CCIP compara cada uno con las referencias del dataset
(«oficial-web-», «oficial-anime-», «referencia-») y queda el más parecido si está bajo el umbral y no hay otra
persona en el recorte. Se guardan como «captura-oficial-*.png» (pesan como capturas) con su descripción del
etiquetador WD. Sin referencias no hace nada: no hay contra qué comparar.

Uso: python capturas_oficiales.py --herramientas H --carpeta DATASET --urls lista.json [--umbral 0.12] [--maximo 30]
"""
import argparse
import hashlib
import json
import sys
import urllib.request
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))

UMBRAL = 0.15        # distancia CCIP a la referencia más cercana (el de «mismo personaje» es 0,178). Probado con
#                      Amasawa (11-12-2026): a 0,15 las 3 que pasan los filtros de otra persona y texto son ella
MAXIMO = 30
LADO_MINIMO = 320
DUPLICADA = 0.02     # dos recortes más cerca que esto son el mismo cuadro
OTRAS_PERSONAS = {"1boy", "2boys", "multiple_boys", "2girls", "3girls", "multiple_girls", "multiple_others"}
REFERENCIAS = ("oficial-web-", "oficial-anime-", "referencia-")


def etapa(texto):
    print("ETAPA: " + texto, flush=True)


def bajar(url):
    pedido = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"})
    with urllib.request.urlopen(pedido, timeout=20) as respuesta:
        return respuesta.read()


def imagen_de(datos):
    import io
    import numpy as np
    from PIL import Image
    with Image.open(io.BytesIO(datos)) as archivo:
        img = archivo.convert("RGBA")
    fondo = Image.new("RGB", img.size, "white")
    fondo.paste(img, mask=img.getchannel("A"))
    return np.asarray(fondo)


def grande(url):
    """Muchas webs sirven la miniatura «…t.webp» o «…_th.png» y la grande sin la marca: primero la grande."""
    carpeta, archivo = url.rsplit("/", 1)
    if archivo.endswith("t.webp"):
        return [f"{carpeta}/{archivo[:-6]}.webp", url]
    if "_th." in archivo:
        return [f"{carpeta}/{archivo.replace('_th.', '.')}", url]
    return [url]


def main():
    args = argparse.ArgumentParser()
    args.add_argument("--herramientas", required=True)
    args.add_argument("--carpeta", required=True)
    args.add_argument("--urls", required=True)
    args.add_argument("--umbral", type=float, default=UMBRAL)
    args.add_argument("--maximo", type=int, default=MAXIMO)
    o = args.parse_args()
    herramientas, carpeta = Path(o.herramientas), Path(o.carpeta)
    sys.path.append(str(herramientas / "lib"))
    import cv2
    import numpy as np
    import galeria_ccip
    import video_dataset as vd

    refs = [p for p in sorted(carpeta.iterdir()) if p.name.startswith(REFERENCIAS)
            and p.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp")]
    if not refs:
        etapa("Capturas de la web oficial: no hay referencias del diseño en el dataset para compararlas.")
        return
    urls = [u for u in json.loads(Path(o.urls).read_text(encoding="utf-8")) if isinstance(u, str)]
    ya = {p.stem for p in carpeta.glob("captura-oficial-*.png")}
    ccip = galeria_ccip.Ccip(galeria_ccip.carpeta_de(herramientas))
    vr = ccip.vectores([imagen_de(r.read_bytes()) for r in refs])
    detector = cv2.CascadeClassifier(str(herramientas / "modelos" / "animeface.xml"))
    etiquetador = vd.Etiquetador(herramientas / "modelos" / "wd-vit-tagger-v3.onnx",
                                 herramientas / "modelos" / "wd-vit-tagger-v3.csv")
    hallados = []   # (distancia, nombre, recorte, vector)
    for i, url in enumerate(urls, 1):
        if i % 25 == 0:
            etapa(f"Buscando al personaje en las escenas de la web oficial… {i} de {len(urls)} "
                  f"({len(hallados)} halladas)")
        nombre = "captura-oficial-" + hashlib.md5(url.encode()).hexdigest()[:10]
        hoja = url.startswith("file:")
        if nombre in ya or (hoja and any(y.startswith(nombre) for y in ya)):
            continue
        rgb = None
        for opcion in grande(url):
            try:
                rgb = imagen_de(bajar(opcion))
                break
            except Exception:  # noqa: BLE001 — la que no baja o no es imagen se saltea
                continue
        if rgb is None or min(rgb.shape[:2]) < LADO_MINIMO:
            continue
        candidatos = [rgb] if min(rgb.shape[:2]) >= LADO_MINIMO else []
        candidatos += [r for r, tipo in vd.recortes(rgb, detector) if tipo != "sin_cara"]
        if not candidatos:
            continue
        v = ccip.vectores(candidatos)
        d = ((1 - v @ vr.T) / 2).min(axis=1)
        if hoja:
            # una hoja de personaje trae varias vistas del diseño (frente, espalda, caras): cada una que se parezca
            for k in np.argsort(d)[:8]:
                if d[k] <= o.umbral:
                    hallados.append((float(d[k]), f"{nombre}-h{int(k)}", candidatos[int(k)], v[int(k)]))
            continue
        j = int(np.argmin(d))
        if d[j] <= o.umbral:
            hallados.append((float(d[j]), nombre, candidatos[j], v[j]))
    hallados.sort(key=lambda h: h[0])
    guardados, vectores = 0, []
    for distancia, nombre, recorte, vector in hallados:
        if guardados >= o.maximo:
            break
        if any((1 - float(vector @ w)) / 2 < DUPLICADA for w in vectores):
            continue
        generales, _ = etiquetador(recorte)
        if OTRAS_PERSONAS & set(generales):
            continue
        if vd.con_texto(generales):
            continue
        ok, png = cv2.imencode(".png", recorte[:, :, ::-1])
        if not ok:
            continue
        (carpeta / f"{nombre}.png").write_bytes(png.tobytes())
        (carpeta / f"{nombre}.txt").write_text(vd.leyenda(generales, None), encoding="utf-8")
        vectores.append(vector)
        guardados += 1
    etapa(f"Capturas de la web oficial: {guardados} del personaje (de {len(urls)} escenas, "
          f"parecido CCIP ≤ {o.umbral}).")
    print(json.dumps({"guardadas": guardados}), flush=True)


if __name__ == "__main__":
    main()
