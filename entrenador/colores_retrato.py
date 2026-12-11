"""Color de pelo y de ojos de cada retrato, leído por el etiquetador WD: para las fichas que no los tienen escritos
(puente/mejorar_fichas los suma a la ficha). Corre con el Python de ComfyUI:
    python colores_retrato.py --lista <json [{id, retrato}]> --herramientas <datos/herramientas>
Termina con «RESULTADO {id: {pelo, ojos}}».
"""
import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

UMBRAL = 0.5
PELO = re.compile(r"^(?:(?:light|dark)_)?(black|blonde|blue|brown|green|grey|orange|pink|purple|red|white|aqua|"
                  r"silver)_hair$")
OJOS = re.compile(r"^(black|blue|brown|green|grey|orange|pink|purple|red|white|yellow|aqua)_eyes$")


def colores(etiquetador, ruta):
    import numpy as np
    from PIL import Image
    with Image.open(ruta) as imagen:
        rgb = np.array(imagen.convert("RGB"))
    probs = etiquetador.probabilidades(rgb)
    generales = {n: float(p) for n, c, p in zip(etiquetador.nombres, etiquetador.categorias, probs) if c == 0}
    resultado = {}
    for clave, patron in (("pelo", PELO), ("ojos", OJOS)):
        if clave == "ojos" and generales.get("heterochromia", 0) >= 0.3:
            continue   # Kurumi: un ojo rojo y otro amarillo; «red_eyes» le borraba el amarillo
        vistos = sorted(((t, p) for t, p in generales.items() if patron.match(t) and p >= UMBRAL), key=lambda x: -x[1])
        if vistos:
            resultado[clave] = vistos[0][0]
    return resultado


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--lista", required=True)
    a.add_argument("--herramientas", required=True)
    o = a.parse_args()
    salida = {}
    try:
        sys.path.append(str(Path(o.herramientas) / "lib"))
        import video_dataset as vd
        modelos = Path(o.herramientas) / "modelos"
        etiquetador = vd.Etiquetador(modelos / "wd-vit-tagger-v3.onnx", modelos / "wd-vit-tagger-v3.csv")
        for item in json.loads(Path(o.lista).read_text(encoding="utf-8")):
            try:
                salida[item["id"]] = colores(etiquetador, item["retrato"])
            except Exception:  # noqa: BLE001 — un retrato roto no frena a los demás
                salida[item["id"]] = {}
    except Exception as error:  # noqa: BLE001
        print("RESULTADO " + json.dumps({"error": f"{type(error).__name__}: {error}"}), flush=True)
        return
    print("RESULTADO " + json.dumps(salida, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
