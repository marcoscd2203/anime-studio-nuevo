"""Marco de los retratos del catálogo, con el diseño de los retratos que pinta el entrenador: cuadrado, esquinas
redondeadas y borde de neón rosa (ojos cálidos) o violeta (ojos fríos). Se aplica al mostrar, nunca al archivo:
el retrato original queda como está. Los que ya vienen enmarcados (esquinas transparentes) se muestran tal cual."""
import io
import re

ROSA, VIOLETA = (255, 72, 190), (172, 88, 255)
CALIDOS = re.compile(r"\b(red|pink|orange|yellow|amber|gold|golden)[ _]eyes\b")
VERSION = 1   # sube si cambia el dibujo: invalida las miniaturas guardadas


def color_de(entry):
    """Rosa si la ficha dice ojos de color cálido; violeta en los demás casos."""
    texto = " ".join(str((entry or {}).get(k) or "") for k in ("positivo", "danbooru")).lower()
    return ROSA if CALIDOS.search(texto) else VIOLETA


def ya_enmarcado(imagen):
    """True si es un retrato del entrenador: RGBA con las cuatro esquinas transparentes."""
    if imagen.mode != "RGBA":
        return False
    w, h = imagen.size
    return all(imagen.getpixel((x, y))[3] < 16 for x, y in ((1, 1), (w - 2, 1), (1, h - 2), (w - 2, h - 2)))


def cuadrado(imagen):
    """El cuadrado de arriba si es vertical (cabeza y torso), el del centro si es apaisada."""
    w, h = imagen.size
    lado = min(w, h)
    if h > w:
        arriba = min(round(h * 0.02), h - lado)
        return imagen.crop((0, arriba, lado, arriba + lado))
    izquierda = (w - lado) // 2
    return imagen.crop((izquierda, 0, izquierda + lado, lado))


def enmarcar(imagen, color, lado=512):
    """La imagen dentro de un cuadrado redondeado con borde de neón; las esquinas quedan transparentes (RGBA)."""
    from PIL import Image, ImageChops, ImageDraw, ImageFilter
    foto = cuadrado(imagen.convert("RGB")).resize((lado, lado), Image.LANCZOS)
    margen, radio, linea = round(lado * 0.022), round(lado * 0.115), max(2, round(lado * 0.006))
    caja = (margen, margen, lado - 1 - margen, lado - 1 - margen)
    mascara = Image.new("L", (lado, lado), 0)
    ImageDraw.Draw(mascara).rounded_rectangle(caja, radio, fill=255)
    lienzo = Image.new("RGBA", (lado, lado), (0, 0, 0, 0))
    lienzo.paste(foto, (0, 0), mascara)
    borde = Image.new("L", (lado, lado), 0)
    ImageDraw.Draw(borde).rounded_rectangle(caja, radio, outline=255, width=linea * 3)
    halo = ImageChops.add(borde.filter(ImageFilter.GaussianBlur(lado * 0.014)),
                          borde.filter(ImageFilter.GaussianBlur(lado * 0.005)))
    lienzo = Image.alpha_composite(lienzo, Image.merge("RGBA", (*Image.new("RGB", (lado, lado), color).split(), halo)))
    claro = tuple(round(c + (255 - c) * 0.55) for c in color)
    fina = Image.new("L", (lado, lado), 0)
    ImageDraw.Draw(fina).rounded_rectangle(caja, radio, outline=255, width=linea)
    return Image.alpha_composite(lienzo, Image.merge("RGBA", (*Image.new("RGB", (lado, lado), claro).split(), fina)))


def retrato_catalogo(path, color, lado=512, formato="PNG"):
    """Bytes del retrato listo para la grilla: enmarcado (o tal cual si ya lo estaba) y del lado pedido.
    En JPEG las esquinas van en negro, como los retratos de ejemplo. b"" si no se puede leer."""
    from PIL import Image, ImageOps
    try:
        with Image.open(path) as original:
            imagen = ImageOps.exif_transpose(original)
            imagen.load()
    except (OSError, ValueError):
        return b""
    if ya_enmarcado(imagen):
        final = cuadrado(imagen).resize((lado, lado), Image.LANCZOS)
    else:
        final = enmarcar(imagen, color, lado)
    salida = io.BytesIO()
    if formato.upper() == "WEBP":   # celular 2.32+: esquinas transparentes y liviano
        final.save(salida, "WEBP", quality=86, method=4)
    elif formato.upper() in ("JPG", "JPEG"):
        fondo = Image.new("RGB", final.size, (0, 0, 0))
        fondo.paste(final, (0, 0), final)
        fondo.save(salida, "JPEG", quality=88)
    else:
        final.save(salida, "PNG", optimize=True)
    return salida.getvalue()
