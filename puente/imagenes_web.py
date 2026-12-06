"""Imágenes de internet para armar un dataset de LoRA desde cero (Danbooru, solo contenido general/sensible).

search_images("Romelia", 30, add) busca el personaje, baja las mejores imágenes de una sola persona y las guarda
con su descripción (etiquetas generales, sin las del personaje: el disparador las reemplaza al entrenar).
"""

import hashlib
import io
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urljoin, urlsplit
from urllib.request import Request, urlopen

from puente.danbooru import AGENT
from puente.refinador import DANBOORU, plain, web_character

MAX_IMAGES = 80
DEADLINE = 22          # segundos en total: el celular espera 30 s
MIN_SIDE = 640
MAX_BYTES = 4_000_000
SKIP = {"comic", "4koma", "monochrome", "greyscale", "sketch", "lineart", "multiple_views", "chibi", "cosplay",
        "photo_(medium)", "ai-generated", "ai-assisted", "text_focus", "character_sheet", "reference_sheet",
        "variations", "collage", "split_screen", "silhouette", "pixel_art", "3d", "faceless", "out_of_frame",
        "loli", "shota", "child", "aged_down", "foot_focus", "ass_focus", "thigh_focus", "leg_focus", "breast_focus",
        "ass", "feet", "soles", "pantyshot", "panties", "underwear", "cleavage", "censored", "nude", "bikini"}
VARIANTS = {"alternate_costume", "alternate_hairstyle", "alternate_hair_color", "alternate_eye_color",
            "alternate_universe", "age_progression", "age_regression", "aged_up", "genderbend",
            "fusion", "costume_switch", "style_parody"}
OFFICIAL = {"official_art", "anime_screencap", "game_cg", "official_wallpaper"}
COVERAGE = ("full_body", "upper_body", "portrait", "from_behind", "from_side")
NOISE = {"solo", "highres", "absurdres", "commentary", "commentary_request", "english_commentary", "translated",
         "signature", "watermark", "artist_name", "web_address", "dated", "twitter_username", "simple_background"}


class WebImagesError(Exception):
    pass


def _get(path, params, timeout=8):
    url = f"{DANBOORU}{path}?{urlencode(params)}"
    with urlopen(Request(url, headers={"User-Agent": AGENT}), timeout=timeout) as response:
        return json.loads(response.read(8_000_000))


def _download(url, timeout=12):
    with urlopen(Request(url, headers={"User-Agent": AGENT}), timeout=timeout) as response:
        return response.read(MAX_BYTES + 1)


def caption(post, character, series):
    """Etiquetas generales legibles, sin el personaje ni la serie (el entrenador antepone el disparador)."""
    own = set(character.split("_")) | {character, series}
    tags = []
    for tag in post.get("tag_string_general", "").split():
        if tag in NOISE or tag in own:
            continue
        tags.append(tag)
    subjects = [tag for tag in tags if tag in {"1girl", "1boy", "1other"}]
    details = [tag for tag in tags if tag not in subjects and tag != "adult"]
    return ", ".join([*subjects, "adult", "solo", *details][:40])


LOOK = re.compile(r"(^|_)(hair|bangs|ponytail|twintails|braids?|bun|sidelocks|ahoge|ears|horns|tail|wings|halo|eyes|"
                  r"pupils|heterochromia|skin|mole|freckles|scar|tattoo|fang|breasts|dress|shirt|skirt|shorts|pants|"
                  r"jacket|coat|cape|cloak|uniform|kimono|hoodie|sweater|vest|apron|armor|gloves|sleeves|thighhighs|"
                  r"pantyhose|socks|kneehighs|boots|shoes|hat|cap|beret|hood|ribbon|bow|bowtie|necktie|tie|choker|"
                  r"hairband|hairclip|headband|headwear|hairpin|scrunchie|earrings|necklace|glasses|eyepatch|scarf|"
                  r"collar|belt|leotard|bodysuit|serafuku|hakama|tiara|crown|veil)($|_)")
NOT_LOOK = {"looking_at_viewer", "hair_between_eyes", "closed_eyes", "half-closed_eyes", "one_eye_closed",
            "hand_in_own_hair", "hair_ornament", "hand_on_own_hip", "open_clothes", "long_sleeves", "short_sleeves",
            "wide_sleeves", "sleeves_past_wrists", "puffy_sleeves", "breasts", "medium_breasts", "covered_navel"}
SIZE = {"small_breasts", "medium_breasts", "large_breasts", "huge_breasts", "flat_chest"}


def post_tags(post):
    return set(post.get("tag_string_general", "").split()) | set(post.get("tag_string_meta", "").split())


def design_match(post, character, series, outfit=""):
    tags = post_tags(post)
    characters = set(post.get("tag_string_character", "").split())
    allowed = {character}
    excluded = SKIP | VARIANTS
    if character == PEKORA_TAG:
        allowed.add("don-chan_(usada_pekora)")
        allowed.add(PEKORA_COSTUMES[outfit])
        if PEKORA_COSTUMES[outfit] not in characters:
            return False
        if outfit != "original":
            excluded = excluded - {"alternate_costume", "alternate_hairstyle"}
    return (post.get("rating") in ("g", "s") and not post.get("is_deleted") and not post.get("is_banned")
            and character in characters and characters <= allowed and "solo" in tags and not tags.intersection(excluded)
            and (not series or series in post.get("tag_string_copyright", "").split()))


ROMELIA_SITE = "https://romelia-senki.com/character/"
ROMELIA_TAG = "romelia_von_graham"
ROMELIA_SERIES = "romelia_senki:_maou_wo_taoshita_ato_mo_jinrui_yabasou_dakara_guntai_soshiki_shita"


PEKORA_TAG = "usada_pekora"
PEKORA_COSTUMES = {
    "original": "usada_pekora_(1st_costume)",
    "ano-nuevo": "usada_pekora_(new_year)",
    "prisionera": "usada_pekora_(prisoner)",
}
PEKORA_SITE = "https://hololive.hololivepro.com/en/talents/usada-pekora/"
PEKORA_VISUAL = "https://hololive.hololivepro.com/wp-content/uploads/2020/06/Usada-Pekora_pr-img_01.webp"
OFFICIAL_PROFILES = {ROMELIA_TAG: ROMELIA_SITE, PEKORA_TAG: PEKORA_SITE}


def character_source(query):
    if plain(query) in {"romelia", "romelia von graham", "romelia graham"}:
        return ROMELIA_TAG, ROMELIA_SERIES, ()
    if plain(query) in {"pekora", "usada pekora", "usada pekota", "pekora usada"}:
        return PEKORA_TAG, "hololive", ()
    return web_character(query)


def reference_links(character, series):
    name = character.split("_(", 1)[0].replace("_", " ")
    title = series.replace("_", " ") if series else ""
    pinterest = "https://www.pinterest.com/search/pins/?" + urlencode({"q": f"{name} {title} character design"})
    search = "https://www.google.com/search?" + urlencode({"q": f"{name} {title} official character profile"})
    return {"ficha_oficial": OFFICIAL_PROFILES.get(character, ""),
            "buscar_ficha": search, "pinterest": pinterest}


def official_visual(character):
    if character == PEKORA_TAG:
        return PEKORA_VISUAL
    if character != ROMELIA_TAG:
        return None
    request = Request(urljoin(ROMELIA_SITE, "chara_data.php"), headers={"User-Agent": AGENT})
    with urlopen(request, timeout=4) as response:
        data = json.loads(response.read(512_000))
    for entry in data.get("charas", []):
        if plain(entry.get("name_en", "")) != "romelia von graham":
            continue
        for visual in entry.get("images", {}).get("visuals", []):
            url = urljoin(ROMELIA_SITE, visual.get("image", ""))
            if urlsplit(url).hostname == urlsplit(ROMELIA_SITE).hostname:
                return url
    return None


def official_caption(character):
    if character == PEKORA_TAG:
        return ("usada_pekora_(1st_costume), 1girl, adult, solo, orange_eyes, blue_hair, white_hair, "
                "two-tone_hair, twin_braids, rabbit_ears, carrot_hair_ornament, white_dress, "
                "fur-trimmed_dress, detached_sleeves, black_gloves, pantyhose, full_body, standing")
    return "1girl, adult, solo, full_body, standing"


def inspect_image(data, min_side=MIN_SIDE):
    from PIL import Image, ImageOps
    if len(data) > MAX_BYTES:
        raise ValueError("Imagen demasiado grande.")
    with Image.open(io.BytesIO(data)) as image:
        if (min(image.size) < min_side or image.width * image.height > 25_000_000
                or getattr(image, "is_animated", False)):
            raise ValueError("Dimensiones o formato de imagen inválidos.")
        image = ImageOps.exif_transpose(image)
        image.load()
        rgba = image.convert("RGBA")
        bounds = rgba.getchannel("A").getbbox()
        if bounds is None:
            raise ValueError("Imagen transparente.")
        rgba = rgba.crop(bounds)
        rgb = Image.new("RGB", rgba.size, "white")
        rgb.paste(rgba, mask=rgba.getchannel("A"))
        small = rgb.resize((9, 8), Image.Resampling.LANCZOS)
        gray = list(small.convert("L").getdata())
        if max(gray) - min(gray) < 12:
            raise ValueError("Imagen sin detalle visible.")
        visual = sum((gray[y * 9 + x] > gray[y * 9 + x + 1]) << (y * 8 + x)
                     for y in range(8) for x in range(8))
        color = small.resize((1, 1), Image.Resampling.BOX).getpixel((0, 0))
        return visual, rgb.width / rgb.height, color


def base_description(query):
    """Descripción base del personaje desde Danbooru: 1girl/1boy, solo, rasgos fijos y ropa canónica.

    Devuelve {'personaje', 'serie', 'descripcion'}; el nombre del personaje no va (lo reemplaza el disparador).
    """
    query = " ".join(str(query or "").split())[:80]
    if not query:
        raise WebImagesError("Escribí el nombre del personaje.")
    found = character_source(query)
    if not found:
        raise WebImagesError(f"No encontré a «{query}» en Danbooru (o no hay conexión a internet).")
    character, series, traits = found
    own = set(character.split("_")) | {character, series}
    try:
        rows = candidates(character, 30, series)
    except (HTTPError, URLError, TimeoutError, OSError, ValueError) as error:
        raise WebImagesError(f"No se pudieron verificar las referencias de «{query}».") from error
    official = [row for row in rows if post_tags(row) & OFFICIAL]
    rows = official if len(official) >= 3 else rows
    links = reference_links(character, series)
    if len(rows) < 3:
        return {"personaje": character, "serie": series, "descripcion": "", "referencias": len(rows), **links}
    counts = {}
    for row in rows:
        for tag in set(row.get("tag_string_general", "").split()):
            counts[tag] = counts.get(tag, 0) + 1
    subject = "1boy" if counts.get("1boy", 0) > counts.get("1girl", 0) or "1boy" in traits else "1girl"
    tags = [subject, "adult", "solo"]
    # Los rasgos se infieren del mismo conjunto filtrado que alimenta el dataset.
    floor = max(2, (len(rows) * 2 + 2) // 3)
    common = sorted((tag for tag, n in counts.items() if n >= floor), key=lambda tag: (-counts[tag], tag))
    for tag in common:
        if tag in tags or tag in own or tag in NOISE or tag in SKIP or tag in NOT_LOOK or tag in SIZE:
            continue
        if LOOK.search(tag):
            tags.append(tag)
    tags = tags[:24]
    text = ", ".join(tags)
    return {"personaje": character, "serie": series, "descripcion": text, "referencias": len(rows), "solo_oficiales": len(official) >= 3, **links}


def candidates(character, wanted, series="", outfit="original", pages=5):
    """Posts de Danbooru del personaje solo, aptos (g/s), grandes, sin cómics ni bocetos, mejor puntaje primero."""
    found, seen = [], set()
    query_tag = PEKORA_COSTUMES[outfit] if character == PEKORA_TAG else character
    for page in range(1, pages + 1):
        rows = _get("/posts.json", {"tags": f"{query_tag} solo", "limit": 200, "page": page,
                                    "only": "id,rating,score,image_width,image_height,file_ext,file_size,file_url,"
                                            "large_file_url,tag_string_general,tag_string_meta,tag_string_character,tag_string_copyright,is_deleted,is_banned"})
        if not isinstance(rows, list) or not rows:
            break
        for post in rows:
            if not isinstance(post, dict) or post.get("id") in seen:
                continue
            seen.add(post.get("id"))
            if (not design_match(post, character, series, outfit)
                    or post.get("file_ext") not in ("jpg", "jpeg", "png", "webp")
                    or min(post.get("image_width") or 0, post.get("image_height") or 0) < MIN_SIDE
                    or not (post.get("file_url") or post.get("large_file_url"))):
                continue
            found.append({**post, "outfit": outfit})
        if len(found) >= wanted * 3:
            break
    found.sort(key=lambda post: (not bool(post_tags(post) & OFFICIAL), post.get("rating") != "g",
                                 -(post.get("score") or 0), post["id"]))
    # Adelanta encuadres distintos dentro de cada grupo de procedencia.
    ordered = []
    for official in (True, False):
        group = [post for post in found if bool(post_tags(post) & OFFICIAL) == official]
        selected = set()
        for angle in COVERAGE:
            post = next((post for post in group if post["id"] not in selected and angle in post_tags(post)), None)
            if post:
                ordered.append(post)
                selected.add(post["id"])
        ordered.extend(post for post in group if post["id"] not in selected)
    return ordered


def search_images(query, count, add, existing=(), outfit="original"):
    """Busca y guarda hasta `count` imágenes. add(nombre, bytes, descripcion) -> nombre guardado.

    Devuelve {'personaje', 'serie', 'agregadas', 'omitidas', 'disponibles'}.
    """
    start = time.monotonic()
    count = max(1, min(MAX_IMAGES, int(count or 30)))
    query = " ".join(str(query or "").split())[:80]
    if not query:
        raise WebImagesError("Escribí el nombre del personaje a buscar.")
    found = character_source(query)
    if not found:
        raise WebImagesError(f"No encontré a «{query}» en Danbooru (o no hay conexión a internet). "
                             "Probá con el nombre completo o en inglés.")
    character, series, _traits = found
    try:
        posts = candidates(character, count, series, outfit)
        if character == PEKORA_TAG and outfit == "original" and count >= 8:
            # Reserva una minoría de referencias para outfits alternativos identificables.
            quota = max(1, count // 8)
            alternate = []
            for variant in ("ano-nuevo", "prisionera"):
                try:
                    alternate.extend(candidates(character, quota, series, variant, pages=1)[:quota])
                except (OSError, ValueError):
                    continue
            split_at = max(1, count - 1 - len(alternate))
            posts = posts[:split_at] + alternate + posts[split_at:]
    except (HTTPError, URLError, TimeoutError, OSError, ValueError) as error:
        raise WebImagesError(f"No se pudo consultar Danbooru: {error}") from error
    existing = {str(name).rsplit(".", 1)[0] for name in existing}
    posts = [post for post in posts if f"danbooru-{post['id']}" not in existing]
    added, skipped = [], 0
    verified = {}
    fingerprints = []
    official_name = "oficial-" + character.replace("_", "-")
    if outfit == "original" and official_name not in existing:
        try:
            url = official_visual(character)
            if url:
                data = _download(url, timeout=4)
                fingerprints.append(inspect_image(data, min_side=192))
                added.append(add(official_name, data, official_caption(character)))
        except (OSError, ValueError, TypeError, KeyError):
            skipped += 1

    def fetch(post):
        url = post.get("file_url") if (post.get("file_size") or 0) <= MAX_BYTES else post.get("large_file_url")
        data = _download(url or post.get("large_file_url"))
        if len(data) > MAX_BYTES:
            data = _download(post.get("large_file_url"))
        return post, data, inspect_image(data)

    pool = ThreadPoolExecutor(6)
    futures = [pool.submit(fetch, post) for post in posts[:count + 10]]
    try:
        for future in as_completed(futures, timeout=max(1.0, DEADLINE - (time.monotonic() - start))):
            try:
                post, data, fingerprint = future.result()
                verified[post["id"]] = (data, fingerprint)
            except (HTTPError, URLError, TimeoutError, OSError, ValueError, TypeError):
                skipped += 1
    except TimeoutError:
        pass   # lo que llegó a tiempo queda; se puede volver a buscar para sumar más
    finally:
        pool.shutdown(wait=False, cancel_futures=True)
    hashes = set()
    for post in posts:
        if len(added) >= count:
            break
        result = verified.get(post["id"])
        if result is None:
            continue
        data, (visual, ratio, color) = result
        digest = hashlib.sha256(data).digest()
        duplicate = any((visual ^ previous).bit_count() <= 4 and abs(ratio - shape) < 0.08
                        and max(abs(a - b) for a, b in zip(color, palette)) < 16
                        for previous, shape, palette in fingerprints)
        if digest in hashes or duplicate:
            skipped += 1
            continue
        hashes.add(digest)
        fingerprints.append((visual, ratio, color))
        description = caption(post, character, series)
        if character == PEKORA_TAG:
            description = f"{PEKORA_COSTUMES[post['outfit']]}, {description}"
        added.append(add(f"danbooru-{post['id']}", data, description))
    return {"personaje": character, "serie": series, "agregadas": len(added), "archivos": added,
            "omitidas": skipped, "disponibles": len(posts), **reference_links(character, series)}
