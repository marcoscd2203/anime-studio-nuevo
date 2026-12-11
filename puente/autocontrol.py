"""Autocontrol de las imágenes, del lado del programa: qué tiene que mostrar cada imagen y qué aprendió de cada ficha.

El control en sí (mirar la imagen terminada, rehacerla o borrar una firma) lo hace entrenador/autocontrol.py con el
Python de ComfyUI. Este módulo le arma lo «esperado» (colores de pelo y ojos de la ficha, cuántas personas, si se
pidió cuerpo entero) y, antes de generar, aplica lo aprendido: si a una ficha le falla seguido el mismo rasgo (el
violeta de Amasawa sale lavanda, la LoRA de Horikita dibuja firmas), la imagen ya sale con ese rasgo reforzado y, en
Turbo, a CFG 2 con la falla en el negativo, sin que nadie toque la ficha.
"""
import json
import re
from pathlib import Path

from puente.danbooru import to_tag
from puente.etiquetas import split

PELO = re.compile(r"^(?:(?:light|dark)_)?(black|blonde|blue|brown|green|grey|orange|pink|purple|red|white|aqua|silver)_hair$"
                  r"|^strawberry_blonde$")
OJOS = re.compile(r"^(?:(?:light|dark)_)?(black|blue|brown|green|grey|orange|pink|purple|red|yellow|aqua|white|amber|gold)_eyes$")
CUERPO_ENTERO = re.compile(r"\bfull[ _]body\b", re.IGNORECASE)
VARIAS = re.compile(r"\b([2-6])(?:girls|boys)\b|\b1girl, 1boy\b", re.IGNORECASE)

# Lo aprendido se aplica cuando la falla se repite: al menos MINIMO imágenes de la ficha y la falla en PARTE de ellas.
MINIMO = 4
PARTE = 0.3
CFG_APRENDIDO = 2.0
NEGATIVO_FALLA = {   # el mismo de entrenador/autocontrol.py
    "texto": "signature, artist name, watermark, text, english text, copyright notice, username, logo",
    "clon": "multiple views, zoom layer, clone, split screen, reference sheet, multiple girls",
    "dos_colores": "gradient hair, multicolored hair, two-tone hair, colored tips, streaked hair",
    "encuadre": "cowboy shot, upper body, close-up, cropped legs, head out of frame",
}
ARCHIVO = "autocontrol.json"


def _etiquetas(texto):
    return [to_tag(re.sub(r"^\(+|:[\d.]+\)+$|\)+$", "", parte.strip())) for parte in split(texto or "") if parte.strip()]


def esperado(fichas, positivo):
    """Lo que la imagen tiene que mostrar, para el control: {fichas: [{nombre, pelo, ojos, todo}], personas,
    cuerpo_entero}."""
    lista = []
    for ficha in fichas or []:
        todo = _etiquetas(ficha.get("positivo", ""))
        lista.append({"nombre": str(ficha.get("nombre", "")), "pelo": [t for t in todo if PELO.match(t)],
                      "ojos": [t for t in todo if OJOS.match(t)], "todo": todo})
    varias = VARIAS.search(positivo or "")
    personas = max(len(lista), int(varias.group(1)) if varias and varias.group(1) else 2 if varias else 1)
    return {"fichas": lista, "personas": personas, "cuerpo_entero": bool(CUERPO_ENTERO.search(positivo or ""))}


def memoria(carpeta_datos):
    return Path(carpeta_datos) / ARCHIVO if carpeta_datos else None


def aprendido(ruta, nombre):
    """(etiquetas a reforzar, negativo extra) de las fallas que esta ficha repite. ([], []) si no hay nada."""
    try:
        datos = json.loads(Path(ruta).read_text(encoding="utf-8")).get(nombre) if ruta else None
    except (OSError, ValueError, AttributeError):
        datos = None
    if not datos or datos.get("imagenes", 0) < MINIMO:
        return [], []
    refuerzos, negativo = [], []
    for clave, veces in (datos.get("fallas") or {}).items():
        if veces / datos["imagenes"] < PARTE:
            continue
        tipo, _, etiqueta = clave.partition(":")
        if etiqueta:
            refuerzos.append(etiqueta)
        if tipo == "encuadre":
            refuerzos.extend(["full_body", "standing"])
        if tipo in NEGATIVO_FALLA:
            negativo.append(NEGATIVO_FALLA[tipo])
    return list(dict.fromkeys(refuerzos)), list(dict.fromkeys(negativo))


def reforzar(texto, etiqueta, extra=0.2, tope=1.5):
    """Sube el peso de la etiqueta en el positivo (o la agrega con peso si no estaba)."""
    palabras = r"[ _]".join(map(re.escape, etiqueta.split("_")))
    patron = re.compile(r"\(\s*" + palabras + r"\s*:\s*([\d.]+)\s*\)|(?<![\w(])" + palabras + r"(?![\w:])", re.IGNORECASE)
    hallada = patron.search(texto)
    nombre = etiqueta.replace("_", " ")
    if not hallada:
        return f"({nombre}:{1 + extra:.2f}), " + texto
    actual = float(hallada.group(1)) if hallada.group(1) else 1.0
    return texto[:hallada.start()] + f"({nombre}:{min(tope, actual + extra):.2f})" + texto[hallada.end():]


def aplicar(positivo, negativo, refuerzos, extra_negativo):
    for etiqueta in refuerzos:
        positivo = reforzar(positivo, etiqueta)
    if extra_negativo:
        tiene = {t.strip().lower() for t in negativo.split(",")}
        nuevas = [t.strip() for parte in extra_negativo for t in parte.split(",") if t.strip().lower() not in tiene]
        negativo = ", ".join([negativo.strip().rstrip(",")] + nuevas) if negativo.strip() else ", ".join(nuevas)
    return positivo, negativo
