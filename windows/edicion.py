"""Motor del editor de imágenes: todas las operaciones con Pillow sobre un «estado» serializable.

El estado describe la edición completa y se aplica siempre desde el original, así la vista previa (imagen chica)
y el guardado (resolución completa) dan el mismo resultado y deshacer es volver a un estado anterior.
"""
import copy
import math

from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps

ADJUSTMENTS = [
    # clave, nombre, mínimo, máximo
    ("exposicion", "Exposición", -100, 100),
    ("brillo", "Brillo", -100, 100),
    ("contraste", "Contraste", -100, 100),
    ("luces", "Luces", -100, 100),
    ("sombras", "Sombras", -100, 100),
    ("saturacion", "Saturación", -100, 100),
    ("intensidad", "Intensidad (vibrance)", -100, 100),
    ("calidez", "Temperatura", -100, 100),
    ("tinte", "Tinte (verde ↔ magenta)", -100, 100),
    ("nitidez", "Nitidez", 0, 100),
    ("desenfoque", "Desenfoque", 0, 100),
    ("claridad", "Claridad", -100, 100),
    ("desvanecer", "Desvanecer", 0, 100),
    ("vineta", "Viñeta", -100, 100),
    ("grano", "Grano", 0, 100),
]

FILTERS = ["Original", "Blanco y negro", "Sepia", "Vintage", "Vívido", "Anime vívido", "Cálido", "Frío", "Dramático",
           "Suave", "Noche", "Atardecer", "Pastel", "Cine", "Desaturado", "Cómic", "Boceto", "Relieve", "Bordes neón",
           "Pixel art", "Invertir"]

RATIOS = {"Libre": None, "Original": "original", "1:1": 1.0, "4:5": 0.8, "3:4": 0.75, "2:3": 2 / 3, "9:16": 9 / 16,
          "16:9": 16 / 9, "3:2": 1.5, "4:3": 4 / 3}

POSITIONS = ["Arriba izquierda", "Arriba", "Arriba derecha", "Izquierda", "Centro", "Derecha",
             "Abajo izquierda", "Abajo", "Abajo derecha"]


def new_state():
    return {
        "rotacion": 0,            # múltiplos de 90
        "enderezar": 0.0,         # grados finos, -45 a 45
        "espejo_h": False, "espejo_v": False,
        "recorte": None,          # (x0, y0, x1, y1) en fracciones de la imagen ya girada
        "tamano": None,           # (ancho, alto) final o None
        "filtro": "Original", "filtro_fuerza": 100,
        "ajustes": {key: 0 for key, *_ in ADJUSTMENTS},
        "texto": {"texto": "", "tamano": 6, "color": "#ffffff", "posicion": "Abajo", "sombra": True, "opacidad": 100},
        "marco": {"ancho": 0, "color": "#ffffff", "redondeo": 0},
    }


def clone(state):
    return copy.deepcopy(state)


# Geometría -----------------------------------------------------------------------------------------------------------
def geometry(image, state, crop=True):
    if state["rotacion"] % 360:
        image = image.rotate(-state["rotacion"] % 360, expand=True)
    if state["enderezar"]:
        angle = state["enderezar"]
        w, h = image.size
        image = image.rotate(-angle, resample=Image.Resampling.BICUBIC, expand=False)
        # Recorta al rectángulo más grande sin bordes vacíos.
        a = math.radians(abs(angle))
        scale = 1 / (math.cos(a) + max(w / h, h / w) * math.sin(a))
        cw, ch = w * scale, h * scale
        image = image.crop((int((w - cw) / 2), int((h - ch) / 2), int((w + cw) / 2), int((h + ch) / 2)))
    if state["espejo_h"]:
        image = ImageOps.mirror(image)
    if state["espejo_v"]:
        image = ImageOps.flip(image)
    if crop and state["recorte"]:
        x0, y0, x1, y1 = state["recorte"]
        w, h = image.size
        box = (round(x0 * w), round(y0 * h), max(round(x0 * w) + 1, round(x1 * w)), max(round(y0 * h) + 1, round(y1 * h)))
        image = image.crop(box)
    return image


# Ajustes -------------------------------------------------------------------------------------------------------------
def _lut(function):
    return [max(0, min(255, int(round(function(i / 255) * 255)))) for i in range(256)]


def _channels(image, red, green, blue):
    r, g, b = image.split()
    return Image.merge("RGB", (r.point(red), g.point(green), b.point(blue)))


def _vignette(image, amount):
    w, h = image.size
    small = Image.new("L", (256, 256))
    pixels = small.load()
    for y in range(256):
        for x in range(256):
            d = math.hypot((x - 127.5) / 127.5, (y - 127.5) / 127.5) / math.sqrt(2)
            pixels[x, y] = int(255 * max(0.0, min(1.0, (d - 0.35) / 0.65)) ** 1.6)
    mask = small.resize((w, h), Image.Resampling.BILINEAR).point(lambda v: int(v * abs(amount) / 100))
    tone = Image.new("RGB", (w, h), (0, 0, 0) if amount > 0 else (255, 255, 255))
    return Image.composite(tone, image, mask)


def _grain(image, amount, seed=7):
    w, h = image.size
    noise = Image.effect_noise((w, h), 64).convert("RGB")
    return Image.blend(image, ImageChops.overlay(image, noise), amount / 100 * 0.6)


def adjust(image, values, scale=1.0):
    v = values
    if v["exposicion"]:
        factor = 2 ** (v["exposicion"] / 100)
        image = image.point(_lut(lambda x: x * factor) * 3)
    if v["brillo"]:
        image = ImageEnhance.Brightness(image).enhance(1 + v["brillo"] / 100)
    if v["contraste"]:
        image = ImageEnhance.Contrast(image).enhance(1 + v["contraste"] / 100)
    if v["luces"] or v["sombras"]:
        hi, sh = v["luces"] / 100, v["sombras"] / 100

        def tone(x):
            x = x + sh * 0.5 * (1 - x) ** 2 * x * 4 * 0.5 if sh else x
            x = x + hi * 0.5 * x ** 2 * (1 - x) * 4 * 0.5 if hi else x
            return x
        image = image.point(_lut(tone) * 3)
    if v["saturacion"]:
        image = ImageEnhance.Color(image).enhance(1 + v["saturacion"] / 100)
    if v["intensidad"]:
        # Vibrance: satura más los colores apagados que los ya intensos.
        saturated = ImageEnhance.Color(image).enhance(1 + v["intensidad"] / 100 * 1.2)
        hsv = image.convert("HSV").split()[1]
        mask = hsv.point(lambda s: 255 - s)
        image = Image.composite(saturated, image, mask)
    if v["calidez"] or v["tinte"]:
        t, g = v["calidez"] / 100, v["tinte"] / 100
        image = _channels(image, _lut(lambda x: x * (1 + 0.18 * t) + 0.02 * t),
                          _lut(lambda x: x * (1 - 0.12 * g)),
                          _lut(lambda x: x * (1 - 0.18 * t) - 0.02 * t))
    if v["claridad"]:
        radius = max(1, int(round(12 * scale)))
        amount = abs(v["claridad"]) * 1.2
        if v["claridad"] > 0:
            image = image.filter(ImageFilter.UnsharpMask(radius=radius, percent=int(amount), threshold=2))
        else:
            image = Image.blend(image, image.filter(ImageFilter.GaussianBlur(radius)), abs(v["claridad"]) / 150)
    if v["nitidez"]:
        image = image.filter(ImageFilter.UnsharpMask(radius=max(1, 2 * scale), percent=int(v["nitidez"] * 2.5),
                                                     threshold=1))
    if v["desenfoque"]:
        image = image.filter(ImageFilter.GaussianBlur(v["desenfoque"] / 10 * scale))
    if v["desvanecer"]:
        image = Image.blend(image, Image.new("RGB", image.size, (128, 124, 132)), v["desvanecer"] / 100 * 0.45)
    if v["vineta"]:
        image = _vignette(image, v["vineta"])
    if v["grano"]:
        image = _grain(image, v["grano"])
    return image


# Filtros -------------------------------------------------------------------------------------------------------------
def _sepia(image):
    return ImageOps.colorize(ImageOps.grayscale(image), "#2b1a0f", "#f3dfc1", mid="#a9825a")


def apply_filter(image, name, scale=1.0):
    if name == "Blanco y negro":
        return ImageOps.autocontrast(ImageOps.grayscale(image), cutoff=0.5).convert("RGB")
    if name == "Sepia":
        return _sepia(image)
    if name == "Vintage":
        warm = Image.blend(image, _sepia(image), 0.45)
        warm = Image.blend(warm, Image.new("RGB", image.size, (120, 108, 96)), 0.15)
        return _vignette(ImageEnhance.Contrast(warm).enhance(0.9), 45)
    if name == "Vívido":
        return ImageEnhance.Contrast(ImageEnhance.Color(image).enhance(1.45)).enhance(1.12)
    if name == "Anime vívido":
        image = ImageEnhance.Color(image).enhance(1.35)
        image = image.filter(ImageFilter.UnsharpMask(radius=max(1, 2 * scale), percent=90, threshold=2))
        return ImageEnhance.Brightness(ImageEnhance.Contrast(image).enhance(1.08)).enhance(1.04)
    if name == "Cálido":
        return adjust(image, {**{k: 0 for k, *_ in ADJUSTMENTS}, "calidez": 45, "saturacion": 8})
    if name == "Frío":
        return adjust(image, {**{k: 0 for k, *_ in ADJUSTMENTS}, "calidez": -45, "tinte": 6})
    if name == "Dramático":
        image = ImageEnhance.Contrast(ImageEnhance.Color(image).enhance(0.8)).enhance(1.45)
        return _vignette(image, 55)
    if name == "Suave":
        soft = image.filter(ImageFilter.GaussianBlur(2.5 * scale))
        image = Image.blend(image, ImageChops.screen(image, soft), 0.45)
        return ImageEnhance.Contrast(image).enhance(0.92)
    if name == "Noche":
        image = ImageEnhance.Brightness(ImageEnhance.Color(image).enhance(0.7)).enhance(0.75)
        return _channels(image, _lut(lambda x: x * 0.85), _lut(lambda x: x * 0.95), _lut(lambda x: x * 1.12 + 0.03))
    if name == "Atardecer":
        image = _channels(image, _lut(lambda x: x * 1.12 + 0.03), _lut(lambda x: x * 0.98), _lut(lambda x: x * 0.85))
        glow = Image.new("RGB", image.size, (255, 140, 90))
        return Image.blend(image, ImageChops.soft_light(image, glow), 0.5)
    if name == "Pastel":
        image = ImageEnhance.Color(image).enhance(0.65)
        return Image.blend(ImageEnhance.Brightness(image).enhance(1.08), Image.new("RGB", image.size, (236, 226, 240)), 0.18)
    if name == "Cine":
        image = ImageEnhance.Contrast(image).enhance(1.15)
        image = _channels(image, _lut(lambda x: x * 1.04 if x > 0.5 else x * 0.92),
                          _lut(lambda x: x), _lut(lambda x: x * 0.9 + 0.08 if x < 0.5 else x * 0.95))
        w, h = image.size
        bar = int(h * 0.1)
        draw = ImageDraw.Draw(image)
        draw.rectangle((0, 0, w, bar), fill=(0, 0, 0))
        draw.rectangle((0, h - bar, w, h), fill=(0, 0, 0))
        return image
    if name == "Desaturado":
        return ImageEnhance.Contrast(ImageEnhance.Color(image).enhance(0.35)).enhance(1.05)
    if name == "Cómic":
        poster = ImageOps.posterize(ImageEnhance.Color(image).enhance(1.4), 3)
        edges = ImageOps.invert(ImageOps.grayscale(image).filter(ImageFilter.FIND_EDGES)).point(lambda v: 0 if v < 200 else 255)
        return ImageChops.multiply(poster, edges.convert("RGB"))
    if name == "Boceto":
        gray = ImageOps.grayscale(image).filter(ImageFilter.SMOOTH_MORE)
        lines = ImageOps.invert(gray.filter(ImageFilter.FIND_EDGES)).point(lambda v: max(0, 255 - (255 - v) * 3))
        shade = ImageOps.autocontrast(gray).point(lambda v: 170 + v // 3)
        return ImageChops.multiply(lines, shade).convert("RGB")
    if name == "Relieve":
        return image.filter(ImageFilter.EMBOSS)
    if name == "Bordes neón":
        edges = image.filter(ImageFilter.FIND_EDGES)
        edges = ImageEnhance.Brightness(ImageEnhance.Color(edges).enhance(2.2)).enhance(2.4)
        return ImageChops.screen(ImageEnhance.Brightness(image).enhance(0.35), edges)
    if name == "Pixel art":
        w, h = image.size
        block = max(2, int(min(w, h) / 96))
        small = image.resize((max(1, w // block), max(1, h // block)), Image.Resampling.BILINEAR)
        small = ImageOps.posterize(small, 4)
        return small.resize((w, h), Image.Resampling.NEAREST)
    if name == "Invertir":
        return ImageOps.invert(image)
    return image


# Texto y marco -------------------------------------------------------------------------------------------------------
def _font(size):
    for name in ("seguisb.ttf", "segoeuib.ttf", "arialbd.ttf", "arial.ttf", "DejaVuSans-Bold.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default()


def _hex(color, alpha=255):
    color = color.lstrip("#")
    return tuple(int(color[i:i + 2], 16) for i in (0, 2, 4)) + (alpha,)


def draw_text(image, options):
    text = options.get("texto", "").strip()
    if not text:
        return image
    w, h = image.size
    font = _font(max(8, int(min(w, h) * options.get("tamano", 6) / 100)))
    layer = Image.new("RGBA", image.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    box = draw.multiline_textbbox((0, 0), text, font=font, align="center")
    tw, th = box[2] - box[0], box[3] - box[1]
    margin = int(min(w, h) * 0.04)
    index = POSITIONS.index(options.get("posicion", "Abajo")) if options.get("posicion") in POSITIONS else 7
    col, rowi = index % 3, index // 3
    x = (margin, (w - tw) / 2, w - tw - margin)[col] - box[0]
    y = (margin, (h - th) / 2, h - th - margin)[rowi] - box[1]
    alpha = int(255 * options.get("opacidad", 100) / 100)
    if options.get("sombra", True):
        offset = max(1, int(font.size * 0.06)) if hasattr(font, "size") else 2
        draw.multiline_text((x + offset, y + offset), text, font=font, fill=(0, 0, 0, int(alpha * 0.7)), align="center")
    draw.multiline_text((x, y), text, font=font, fill=_hex(options.get("color", "#ffffff"), alpha), align="center")
    return Image.alpha_composite(image.convert("RGBA"), layer).convert("RGB")


def add_frame(image, options):
    width_pct = options.get("ancho", 0)
    radius_pct = options.get("redondeo", 0)
    if not width_pct and not radius_pct:
        return image
    w, h = image.size
    if radius_pct:
        radius = int(min(w, h) * radius_pct / 200)
        mask = Image.new("L", image.size, 0)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, w - 1, h - 1), radius=radius, fill=255)
        background = Image.new("RGB", image.size, _hex(options.get("color", "#ffffff"))[:3])
        image = Image.composite(image, background, mask)
    if width_pct:
        border = max(1, int(min(w, h) * width_pct / 100))
        image = ImageOps.expand(image, border=border, fill=_hex(options.get("color", "#ffffff"))[:3])
    return image


# Todo junto ----------------------------------------------------------------------------------------------------------
def render(original, state, preview_scale=1.0, crop=True):
    """original: imagen RGB (completa o reducida para la vista previa). preview_scale: tamaño relativo al original
    completo, para que radios de desenfoque y nitidez se vean igual en la vista previa."""
    image = geometry(original.convert("RGB"), state, crop=crop)
    if crop and state["tamano"]:
        target = (max(1, int(state["tamano"][0] * preview_scale)), max(1, int(state["tamano"][1] * preview_scale)))
        if target != image.size:
            image = image.resize(target, Image.Resampling.LANCZOS)
    if state["filtro"] != "Original" and state["filtro_fuerza"]:
        filtered = apply_filter(image, state["filtro"], preview_scale)
        if filtered.size == image.size:
            image = Image.blend(image, filtered, state["filtro_fuerza"] / 100)
    image = adjust(image, state["ajustes"], preview_scale)
    if crop:
        image = draw_text(image, state["texto"])
        image = add_frame(image, state["marco"])
    return image


def cropped_size(size, state):
    """Tamaño (en píxeles del original completo) después de girar y recortar, antes de redimensionar."""
    w, h = size
    if state["rotacion"] % 180:
        w, h = h, w
    if state["enderezar"]:
        a = math.radians(abs(state["enderezar"]))
        scale = 1 / (math.cos(a) + max(w / h, h / w) * math.sin(a))
        w, h = int(w * scale), int(h * scale)
    if state["recorte"]:
        x0, y0, x1, y1 = state["recorte"]
        w, h = max(1, round((x1 - x0) * w)), max(1, round((y1 - y0) * h))
    return w, h
