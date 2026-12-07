"""Familia de cada LoRA según sus metadatos: Civitai (.civitai.json) o la cabecera del safetensors."""
import json
import struct
from pathlib import Path

from puente.perfiles import lora_family

ANIMA = ("anima",)
SDXL = ("illustrious", "noobai", "sdxl", "pony", "sd_xl", "stable-diffusion-xl")
SD15 = ("sd 1.5", "sd1.5", "sd_v1", "stable-diffusion-v1", "sd 1.4")
NAMES = {"anima": "Anima", "checkpoint": "Illustrious / NoobAI", "sd15": "SD 1.5", "": "Sin datos"}

_cache = {}


def classify(text):
    text = (text or "").lower()
    if any(mark in text for mark in ANIMA):
        return "anima"
    if any(mark in text for mark in SDXL):
        return "checkpoint"
    if any(mark in text for mark in SD15):
        return "sd15"
    return ""


def family_of(folder, name):
    """'anima', 'checkpoint' (Illustrious/NoobAI/SDXL), 'sd15' o '' si no se sabe."""
    path = Path(folder) / name if folder else None
    if path is None or not path.is_file():
        return lora_family(name)
    stamp = path.stat().st_mtime
    key = str(path).lower()
    if key in _cache and _cache[key][0] == stamp:
        return _cache[key][1]
    family = ""
    sidecar = path.with_name(path.name + ".civitai.json")
    try:
        if sidecar.is_file():
            data = json.loads(sidecar.read_text(encoding="utf-8"))
            family = classify(data.get("base_model") or data.get("baseModel"))
    except (OSError, ValueError):
        pass
    if not family and path.suffix.lower() == ".safetensors":
        try:
            with open(path, "rb") as file:
                size = struct.unpack("<Q", file.read(8))[0]
                if size < 50_000_000:
                    meta = json.loads(file.read(size)).get("__metadata__", {})
                    family = classify(" ".join(str(meta.get(field, "")) for field in (
                        "modelspec.architecture", "ss_base_model_version", "ss_sd_model_name")))
        except (OSError, ValueError, struct.error):
            pass
    family = family or lora_family(name)
    _cache[key] = (stamp, family)
    return family


# Etiquetas de presentación que un LoRA entrenado con sprites o fichas de personaje trae en casi todas sus imágenes
# (fondo gris liso, «character sprite»): con un fondo o lugar de Escena empujan a un sprite de pie sobre gris.
PRESENTATION = {"simple background", "grey background", "gray background", "white background", "transparent background",
                "gradient background", "character sprite", "game character art", "reference sheet", "turnaround",
                "character sheet", "multiple views", "official art", "promotional art"}
_bias = {}


def training_bias(folder, name, share=0.8):
    """Etiquetas de PRESENTATION presentes en al menos el 80 % de las imágenes de entrenamiento del LoRA."""
    path = Path(folder) / name if folder else None
    if path is None or not path.is_file() or path.suffix.lower() != ".safetensors":
        return ()
    key, stamp = str(path).lower(), path.stat().st_mtime
    if key in _bias and _bias[key][0] == stamp:
        return _bias[key][1]
    found = ()
    try:
        with open(path, "rb") as file:
            size = struct.unpack("<Q", file.read(8))[0]
            if size < 50_000_000:
                meta = json.loads(file.read(size)).get("__metadata__", {})
                folders = json.loads(meta.get("ss_tag_frequency") or "{}")
                total = sum(int(info.get("img_count", 0)) for info in json.loads(meta.get("ss_dataset_dirs") or "{}").values())
                counts = {}
                for tags in folders.values():
                    for tag, count in tags.items():
                        tag = tag.strip().lower().replace("_", " ")
                        counts[tag] = counts.get(tag, 0) + int(count)
                total = total or max(counts.values(), default=0)
                if total:
                    found = tuple(sorted(tag for tag, count in counts.items() if tag in PRESENTATION and count >= share * total))
    except (OSError, ValueError, TypeError, AttributeError, struct.error):
        found = ()
    _bias[key] = (stamp, found)
    return found


def compatible(family, model_family):
    return family in ("", model_family)
