"""Mejoras a las fichas que ya existen, sin reentrenar: lo que se corrigió a mano en las fichas de Classroom of the
Elite (11-12-2026), pasado a regla para toda la biblioteca.

- Negativo contra firmas y textos: «signature, watermark, artist_name, text» (una firma japonesa salía en la esquina).
- Color de ojos con peso 1,2: el ojo es chico y el color se perdía (rojo que salía violeta, violeta que salía rosa).
- El traje alternativo con el nombre del original («Uniforme escolar») es el original completo, la ropa de la ficha
  (el de Horikita venía del dataset sin blazer).
- Color de pelo u ojos que falta en la ficha: el del retrato, leído por el etiquetador (entrenador/colores_retrato.py).

Cada ficha se mejora una vez por versión de las reglas (registro en «fichas_mejoradas.json»): si el usuario después
saca algo a mano, no vuelve. La ficha original queda respaldada antes del primer cambio.
"""
import json
import re
import shutil
import time
from pathlib import Path

VERSION = 1
REGISTRO = "fichas_mejoradas.json"
NEGATIVO_TEXTO = ("signature", "watermark", "artist_name", "text")
PESO_OJOS = 1.2
COLORES = r"(?:black|blonde|blue|brown|green|grey|gray|orange|pink|purple|red|white|aqua|silver|yellow|amber|" \
          r"violet|golden|gold|crimson|magenta|teal|cyan|heterochromia)"
OJO = re.compile(rf"^(?:(?:light|dark|deep|pale)[ _])?{COLORES}[ _]eyes$", re.I)
PELO = re.compile(rf"^(?:(?:light|dark)[ _])?{COLORES}[ _]hair$|^strawberry[ _]blonde$|^platinum[ _]blonde[ _]hair$",
                  re.I)
ORIGINAL = re.compile(r"^(uniforme(?: escolar)?|traje original|ropa original)$", re.I)


def _partes(texto):
    return [p.strip() for p in str(texto or "").split(",") if p.strip()]


def _tag(parte):
    return re.sub(r"^\(+|:[\d.]+\)+$|\)+$", "", parte.strip()).strip().lower().replace(" ", "_")


def _con_negativo_texto(negativo):
    partes = _partes(negativo)
    tiene = {_tag(p) for p in partes}
    faltan = [t for t in NEGATIVO_TEXTO if t not in tiene]
    return (", ".join(partes + faltan), faltan) if faltan else (negativo, [])


def _con_peso_ojos(positivo):
    """El primer color de ojos sin peso pasa a «(color_eyes:1.2)»; si ya hay uno con peso, nada."""
    partes = _partes(positivo)
    if any(OJO.match(_tag(p)) for p in partes if "(" in p):
        return positivo, None
    for i, parte in enumerate(partes):
        if "(" not in parte and OJO.match(parte):
            partes[i] = f"({parte}:{PESO_OJOS})"
            return ", ".join(partes), parte
    return positivo, None


def _con_colores(positivo, colores):
    """Suma el color de pelo y el de ojos del retrato si la ficha no tiene ninguno: delante de lo primero que hable
    del pelo (orden cara, pelo)."""
    partes = _partes(positivo)
    tags = {_tag(p) for p in partes}
    sumar = []
    estilo = (lambda t: t) if "_" in positivo else (lambda t: t.replace("_", " "))   # el de la ficha
    if colores.get("ojos") and not any(OJO.match(t) for t in tags):
        sumar.append(f"({estilo(colores['ojos'])}:{PESO_OJOS})")
    if colores.get("pelo") and not any(PELO.match(t) for t in tags):
        sumar.append(estilo(colores["pelo"]))
    if not sumar:
        return positivo, []
    donde = next((i for i, p in enumerate(partes) if "hair" in p.lower() and "between" not in p.lower()), len(partes))
    return ", ".join(partes[:donde] + sumar + partes[donde:]), sumar


def _traje_original_completo(entry):
    ropa = str(entry.get("ropa") or "").strip()
    if not ropa or "school_uniform" not in ropa.replace(" ", "_"):
        return entry.get("trajes", ""), None
    lineas = str(entry.get("trajes") or "").splitlines()
    for i, linea in enumerate(lineas):
        nombre, _, tags = linea.partition(":")
        if ORIGINAL.match(nombre.strip()) and tags.strip() and {_tag(t) for t in tags.split(",")} != \
                {_tag(t) for t in ropa.split(",")}:
            lineas[i] = f"{nombre.strip()}: {ropa}"
            return "\n".join(lineas), nombre.strip()
    return entry.get("trajes", ""), None


def mejorar(entry, colores=None):
    """(ficha mejorada, [cambios en palabras]). No toca la ficha recibida."""
    entry, cambios = dict(entry), []
    entry["negativo"], faltan = _con_negativo_texto(entry.get("negativo", ""))
    if faltan:
        cambios.append("negativo contra firmas: " + ", ".join(faltan))
    if colores:
        entry["positivo"], sumados = _con_colores(entry.get("positivo", ""), colores)
        if sumados:
            cambios.append("color del retrato: " + ", ".join(sumados))
    entry["positivo"], ojo = _con_peso_ojos(entry.get("positivo", ""))
    if ojo:
        cambios.append(f"color de ojos con peso {PESO_OJOS}: {ojo}")
    entry["trajes"], traje = _traje_original_completo(entry)
    if traje:
        cambios.append(f"«{traje}» con la ropa completa de la ficha")
    return entry, cambios


def sin_colores(library):
    """[{id, retrato}] de las fichas sin color de pelo o de ojos que todavía no se leyeron de su retrato."""
    hechas = registro(library.data_dir)
    lista = []
    for entry in library.characters():
        if hechas.get(f"colores-{entry.get('id')}"):
            continue
        tags = {_tag(p) for p in _partes(entry.get("positivo", ""))}
        if any(OJO.match(t) for t in tags) and any(PELO.match(t) for t in tags):
            continue
        ruta = library.portrait_path(entry)
        if ruta and Path(ruta).is_file():
            lista.append({"id": entry.get("id"), "retrato": str(ruta)})
    return lista


def registro(data_dir):
    try:
        return json.loads((Path(data_dir) / REGISTRO).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def mejorar_biblioteca(library, colores_por_id=None):
    """Aplica las mejoras a las fichas que todavía no las tienen (o a las que llegan con colores del retrato).
    Devuelve {nombre: [cambios]}."""
    data_dir = Path(library.data_dir)
    hechas = registro(data_dir)
    colores_por_id = colores_por_id or {}
    fichas = library.characters()
    resultado, nuevas = {}, []
    for entry in fichas:
        ident = entry.get("id")
        clave = f"colores-{ident}"
        pendiente = hechas.get(ident, 0) < VERSION
        probado = ident in colores_por_id and not hechas.get(clave)
        colores = colores_por_id.get(ident) or {} if probado else None
        if not pendiente and not probado:
            nuevas.append(entry)
            continue
        if pendiente:
            mejorada, cambios = mejorar(entry, colores)
        else:
            positivo, sumados = _con_colores(entry.get("positivo", ""), colores)
            mejorada, cambios = dict(entry, positivo=positivo), (["color del retrato: " + ", ".join(sumados)]
                                                                  if sumados else [])
        hechas[ident] = VERSION
        if probado:
            hechas[clave] = 1   # probado una vez: si el retrato no dice el color, no se vuelve a leer
        if cambios:
            resultado[entry.get("nombre", ident)] = cambios
        nuevas.append(mejorada)
    if resultado:
        respaldo = data_dir / f"personajes.json.antes-mejoras-{time.strftime('%Y%m%d-%H%M%S')}"
        try:
            shutil.copy2(library.characters_file, respaldo)
        except OSError:
            pass
        library.save_characters(nuevas)
    try:
        (data_dir / REGISTRO).write_text(json.dumps(hechas, ensure_ascii=False, indent=1), encoding="utf-8")
    except OSError:
        pass
    return resultado
