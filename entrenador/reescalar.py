"""Reescalado final de una imagen generada a 2K o 4K con un modelo hecho para anime (Real-ESRGAN anime x4, en
models/upscale_models del motor): el modelo agranda ×4 y después se lleva al lado largo pedido con Lanczos. Corre al
final, después del autocontrol y del retoque de caras (que trabajan sobre la imagen de 1080, más rápido). La imagen
reescalada reemplaza a la original y conserva sus datos (prompt, autocontrol, retoque) más «reescalado».

    python reescalar.py --imagen <png> --lado 2560|3840 [--puerto 8188] [--comfy <carpeta de ComfyUI>]
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

MODELO = "RealESRGAN_x4plus_anime_6B.pth"
LADOS = {"2k": 2560, "4k": 3840}


def lado_de(valor):
    """«2k» / «4k» / un número → lado largo en píxeles; 0 = sin reescalar (1080, la imagen como sale)."""
    texto = str(valor or "").strip().lower()
    if texto in LADOS:
        return LADOS[texto]
    try:
        numero = int(float(texto))
    except ValueError:
        return 0
    return numero if 1600 <= numero <= 4096 else 0


def reescalar(ruta, lado, puerto=8188, comfy_dir=None, modelo=MODELO):
    from PIL import Image, PngImagePlugin
    from retocar_caras import Comfy
    if comfy_dir and not (Path(comfy_dir) / "models" / "upscale_models" / modelo).is_file():
        return {"error": f"falta el modelo {modelo}"}
    with Image.open(ruta) as archivo:
        info = dict(archivo.info)
        imagen = archivo.convert("RGB")
    if max(imagen.size) >= lado * 0.98:
        return {"motivo": "ya tiene ese tamaño"}
    escala = lado / max(imagen.size)
    ancho, alto = round(imagen.width * escala / 8) * 8, round(imagen.height * escala / 8) * 8
    comfy = Comfy(puerto)
    subida = comfy.subir(imagen)
    try:
        grafo = {
            "1": {"class_type": "LoadImage", "inputs": {"image": subida}},
            "2": {"class_type": "UpscaleModelLoader", "inputs": {"model_name": modelo}},
            "3": {"class_type": "ImageUpscaleWithModel", "inputs": {"upscale_model": ["2", 0], "image": ["1", 0]}},
            "4": {"class_type": "ImageScale", "inputs": {"image": ["3", 0], "upscale_method": "lanczos",
                                                         "width": ancho, "height": alto, "crop": "disabled"}},
            "5": {"class_type": "PreviewImage", "inputs": {"images": ["4", 0]}},
        }
        grande = comfy.generar(grafo, limite=240)
    finally:
        if comfy_dir:
            (Path(comfy_dir) / "input" / subida).unlink(missing_ok=True)
    datos = PngImagePlugin.PngInfo()
    for clave, valor in info.items():
        if isinstance(valor, str) and clave != "reescalado":
            datos.add_text(clave, valor)
    datos.add_text("reescalado", json.dumps({"lado": lado, "modelo": modelo, "original": list(imagen.size)}))
    temporal = Path(ruta).with_suffix(".reescalado.png")
    grande.save(temporal, "PNG", pnginfo=datos, compress_level=4)
    temporal.replace(ruta)
    return {"tamano": [grande.width, grande.height]}


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--imagen", required=True)
    a.add_argument("--lado", required=True)
    a.add_argument("--puerto", type=int, default=8188)
    a.add_argument("--comfy")
    o = a.parse_args()
    lado = lado_de(o.lado)
    try:
        resultado = reescalar(o.imagen, lado, o.puerto, o.comfy) if lado else {"motivo": "sin reescalar"}
    except Exception as error:  # noqa: BLE001 — la imagen queda en 1080
        resultado = {"error": f"{type(error).__name__}: {error}"}
    print(json.dumps(resultado, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
