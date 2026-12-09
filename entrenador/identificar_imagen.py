"""Identificar un personaje anime a partir de una imagen, sin internet.

Corre con el Python de ComfyUI, igual que video_dataset.py, y usa sus mismas piezas: el etiquetador WD
(SmilingWolf/wd-vit-tagger-v3, unas 2.900 etiquetas de personajes de Danbooru) y el detector de caras anime. Suma
Camie v2 (Camais03/camie-tagger-v2, unas 70.000 etiquetas, con personajes y series más nuevos), que se descarga
una sola vez; si no está o falla, sigue con WD solo. Mira la imagen entera y cada cara por separado, y se queda
con la probabilidad más alta de cada etiqueta entre los dos etiquetadores.

Termina con una línea «RESULTADO {json}»:
  personajes: [{etiqueta, nombre, serie, prob}] de más a menos probable (hasta 5)
  series: etiquetas de la obra que reconoció aunque no sepa el personaje
  rasgos: pelo y ojos, para buscarlo a mano si no lo reconoce
  etiquetas: {etiqueta: prob} generales (ropa, peinado, accesorios) para que el programa lo busque en internet
  parecidos: [{id, nombre, serie, distancia}] los personajes de la galería CCIP (galeria_ccip.py) que más se le
    parecen, con «umbral» (por debajo es el mismo personaje) y «galeria» (cuántos personajes tiene)

Lo que los etiquetadores no conocen (personajes con pocas imágenes en Danbooru) lo reconoce el parecido visual
contra los retratos oficiales de AniList.
"""
import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import galeria_ccip  # noqa: E402
import video_dataset as vd  # noqa: E402

MINIMO_PERSONAJE = 0.25   # más bajo que en el video: acá se muestran candidatos para que elija la persona
MINIMO_SERIE = 0.3
MINIMO_GENERAL = 0.3
CAMIE = "Camais03/camie-tagger-v2"
CAMIE_CATEGORIAS = {"general": 0, "copyright": 3, "character": 4}


class Camie:
    """Etiquetador Camie v2: 512 px con relleno gris, normalización ImageNet, salida «refined» con sigmoide."""

    def __init__(self, carpeta):
        import onnxruntime as ort
        carpeta.mkdir(parents=True, exist_ok=True)
        modelo, meta = carpeta / "camie-tagger-v2.onnx", carpeta / "camie-tagger-v2-metadata.json"
        if not (modelo.is_file() and meta.is_file()):
            vd.etapa("Descargando el etiquetador Camie (una sola vez, 790 MB)…")
            import shutil
            import tempfile
            from huggingface_hub import hf_hub_download
            with tempfile.TemporaryDirectory(dir=carpeta) as tmp:
                shutil.move(hf_hub_download(CAMIE, meta.name, local_dir=tmp), meta)
                shutil.move(hf_hub_download(CAMIE, modelo.name, local_dir=tmp), modelo)
        mapa = json.loads(meta.read_text(encoding="utf-8"))["dataset_info"]["tag_mapping"]
        indices = mapa["idx_to_tag"]
        self.nombres = [indices[str(i)] for i in range(len(indices))]
        self.categorias = [CAMIE_CATEGORIAS.get(mapa["tag_to_category"].get(n), -1) for n in self.nombres]
        proveedores = [p for p in ("CUDAExecutionProvider", "CPUExecutionProvider") if p in ort.get_available_providers()]
        self.sesion = ort.InferenceSession(str(modelo), providers=proveedores)

    def probabilidades(self, rgb):
        import numpy as np
        from PIL import Image
        imagen = Image.fromarray(rgb)
        escala = 512 / max(imagen.size)
        imagen = imagen.resize((max(1, round(imagen.width * escala)), max(1, round(imagen.height * escala))),
                               Image.Resampling.LANCZOS)
        lienzo = Image.new("RGB", (512, 512), (124, 116, 104))
        lienzo.paste(imagen, ((512 - imagen.width) // 2, (512 - imagen.height) // 2))
        datos = (np.asarray(lienzo, dtype=np.float32) / 255 - (0.485, 0.456, 0.406)) / (0.229, 0.224, 0.225)
        salida = self.sesion.run(None, {self.sesion.get_inputs()[0].name: datos.transpose(2, 0, 1)[None].astype(np.float32)})
        return 1 / (1 + np.exp(-salida[1][0]))


def nombre(etiqueta):
    limpio = re.sub(r"_\(.*?\)", "", etiqueta).replace("_", " ").strip()
    return " ".join(p[:1].upper() + p[1:] for p in limpio.split()) or etiqueta


def serie_de(etiqueta):
    m = re.search(r"_\(([^)]*)\)$", etiqueta)
    return m.group(1).replace("_", " ") if m else ""


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--imagen", required=True, action="append",
                        help="una o varias (repetido): los modelos se cargan una sola vez")
    parser.add_argument("--herramientas", required=True)
    args = parser.parse_args()
    try:
        herramientas = Path(args.herramientas)
        vd.preparar_librerias(herramientas / "lib")
        modelo, tags, caras = vd.preparar_modelos(herramientas / "modelos")
        import cv2
        etiquetadores = [vd.Etiquetador(modelo, tags)]
        try:
            etiquetadores.append(Camie(herramientas / "modelos" / "camie"))
        except Exception as error:  # sin Camie sigue con WD: identifica menos, pero identifica
            vd.etapa(f"Sin el etiquetador Camie ({error or type(error).__name__}); sigo con WD.")
        detector = cv2.CascadeClassifier(str(caras))
    except Exception as error:  # el programa muestra el motivo
        print("RESULTADO " + json.dumps({"ok": False, "error": str(error) or type(error).__name__},
                                        ensure_ascii=False), flush=True)
        return
    ccip = [None]
    for ruta in args.imagen:
        try:
            salida = identificar(ruta, herramientas, etiquetadores, detector, ccip)
        except Exception as error:  # el programa muestra el motivo
            salida = {"ok": False, "error": str(error) or type(error).__name__}
        salida["imagen"] = ruta
        print("RESULTADO " + json.dumps(salida, ensure_ascii=False), flush=True)


def identificar(ruta, herramientas, etiquetadores, detector, ccip_):
    import cv2
    import numpy as np
    from PIL import Image
    vd.etapa("Mirando la imagen…")
    with Image.open(ruta) as imagen:
        imagen = imagen.convert("RGBA")
        fondo = Image.new("RGBA", imagen.size, (255, 255, 255, 255))
        rgb = np.array(Image.alpha_composite(fondo, imagen).convert("RGB"))
    vistas = [rgb]
    try:
        vistas += [r for r, de_cara in vd.recortes(rgb, detector) if de_cara][:6]
    except cv2.error:
        pass
    personajes, series, rasgos, generales = {}, {}, {}, {}
    for etiquetador in etiquetadores:
        for vista in vistas:
            probs = etiquetador.probabilidades(vista)
            for i in np.flatnonzero(probs >= min(MINIMO_PERSONAJE, MINIMO_SERIE, MINIMO_GENERAL)):
                etiqueta, categoria, p = etiquetador.nombres[i], etiquetador.categorias[i], float(probs[i])
                if categoria == 4 and p >= MINIMO_PERSONAJE:
                    personajes[etiqueta] = max(p, personajes.get(etiqueta, 0))
                elif categoria == 3 and p >= MINIMO_SERIE:
                    series[etiqueta] = max(p, series.get(etiqueta, 0))
                elif categoria == 0 and p >= MINIMO_GENERAL:
                    generales[etiqueta] = max(p, generales.get(etiqueta, 0))
                    if p >= 0.4 and vd.FIRMA.search(etiqueta) and etiqueta not in vd.NO_FIRMA:
                        rasgos[etiqueta] = max(p, rasgos.get(etiqueta, 0))
    parecidos, umbral, galeria = [], None, 0
    try:
        carpeta = galeria_ccip.carpeta_de(herramientas)
        galeria = len(galeria_ccip.Galeria(carpeta))
        if galeria or (carpeta / "aprendidos.npy").is_file():
            vd.etapa("Comparando con la galería de personajes…")
            if ccip_[0] is None:
                ccip_[0] = galeria_ccip.Ccip(carpeta)
            umbral = ccip_[0].umbral
            parecidos = galeria_ccip.parecidos(carpeta, ccip_[0].vectores(vistas[:3]))
    except Exception as error:  # sin galería quedan los etiquetadores
        vd.etapa(f"Sin la galería de parecidos ({error or type(error).__name__}).")
    orden = sorted(personajes.items(), key=lambda kv: -kv[1])[:5]
    return {
        "ok": True,
        "personajes": [{"etiqueta": e, "nombre": nombre(e), "serie": serie_de(e), "prob": round(p, 3)}
                       for e, p in orden],
        "series": [e.replace("_", " ") for e, _ in sorted(series.items(), key=lambda kv: -kv[1])[:3]],
        "series_prob": {e: round(p, 3) for e, p in sorted(series.items(), key=lambda kv: -kv[1])[:5]},
        "rasgos": [e for e, _ in sorted(rasgos.items(), key=lambda kv: -kv[1])[:4]],
        "etiquetas": {e: round(p, 3) for e, p in sorted(generales.items(), key=lambda kv: -kv[1])[:80]},
        "parecidos": parecidos, "umbral": umbral, "galeria": galeria,
    }


if __name__ == "__main__":
    main()
