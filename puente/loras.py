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


def compatible(family, model_family):
    return family in ("", model_family)
