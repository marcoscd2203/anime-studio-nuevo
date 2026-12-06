"""Importación de fichas del Anime Studio anterior y de retratos en ZIP."""
import json
import re
import zipfile
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QImage

from puente.biblioteca import normalize  # noqa: F401  (se reexporta)
from puente.etiquetas import storage

PORTRAIT_SIDE = 512


def key(name):
    return re.sub(r"[^0-9a-z]+", "", name.casefold().replace(":", "_"))


def save_portrait(image, folder, identifier):
    if image.isNull():
        return ""
    if max(image.width(), image.height()) > PORTRAIT_SIDE:
        image = image.scaled(PORTRAIT_SIDE, PORTRAIT_SIDE, Qt.AspectRatioMode.KeepAspectRatio,
                             Qt.TransformationMode.SmoothTransformation)
    folder.mkdir(parents=True, exist_ok=True)
    name = f"{identifier}.png"
    return name if image.save(str(folder / name), "PNG") else ""


def portraits_from_zip(path):
    """{clave del nombre: bytes} de las imágenes del ZIP."""
    found = {}
    with zipfile.ZipFile(path) as archive:
        for info in archive.infolist():
            name = Path(info.filename).name
            if info.is_dir() or Path(name).suffix.lower() not in (".png", ".jpg", ".jpeg", ".webp"):
                continue
            if info.file_size > 20_000_000:
                continue
            found[key(Path(name).stem)] = archive.read(info)
    return found


def merge(entries, imported):
    """Suma o actualiza por nombre. Devuelve (fichas, nuevas, actualizadas)."""
    result = [normalize(entry) for entry in entries]
    index = {key(entry["nombre"]): position for position, entry in enumerate(result)}
    added = updated = 0
    for entry in imported:
        position = index.get(key(entry["nombre"]))
        if position is None:
            index[key(entry["nombre"])] = len(result)
            result.append(entry)
            added += 1
        else:
            current = result[position]
            entry["id"] = current["id"]
            if not entry["retrato"]:
                entry["retrato"] = current["retrato"]
            result[position] = entry
            updated += 1
    return result, added, updated


def import_old_library(characters_json, entries, data_dir, portraits_zip=None):
    """Lee el characters.json del programa anterior con sus retratos."""
    source = Path(characters_json)
    data = json.loads(source.read_text(encoding="utf-8"))
    zipped = portraits_from_zip(portraits_zip) if portraits_zip else {}
    folder = Path(data_dir) / "retratos"
    imported = []
    for item in data.get("characters", []):
        name = str(item.get("name", "")).strip()
        if not name:
            continue
        entry = normalize({"nombre": name, "positivo": storage(item.get("tags", "")),
                           "ropa": storage(item.get("outfit", "")),
                           "negativo": storage(item.get("negative", "")),
                           "ropa_negativo": storage(item.get("outfit_negative", "")),
                           "loras": [{"nombre": lora.get("name", ""), "fuerza": lora.get("strength", 1.0)}
                                     for lora in item.get("loras", []) if isinstance(lora, dict)],
                           "notas": item.get("notes", "")})
        image = QImage()
        if key(name) in zipped:
            image.loadFromData(zipped[key(name)])
        if image.isNull() and item.get("thumbnail"):
            image = QImage(str(source.parent / item["thumbnail"]))
        entry["retrato"] = save_portrait(image, folder, entry["id"])
        imported.append(entry)
    merged, added, updated = merge(entries, imported)
    return merged, {"nuevas": added, "actualizadas": updated,
                    "sin_retrato": [entry["nombre"] for entry in imported if not entry["retrato"]]}


def import_portraits(portraits_zip, entries, data_dir):
    """Asigna los retratos del ZIP a las fichas con el mismo nombre."""
    zipped = portraits_from_zip(portraits_zip)
    folder = Path(data_dir) / "retratos"
    result = [normalize(entry) for entry in entries]
    assigned = 0
    for entry in result:
        payload = zipped.get(key(entry["nombre"]))
        if payload is None:
            continue
        image = QImage()
        image.loadFromData(payload)
        name = save_portrait(image, folder, entry["id"])
        if name:
            entry["retrato"] = name
            assigned += 1
    return result, assigned, len(zipped) - assigned
