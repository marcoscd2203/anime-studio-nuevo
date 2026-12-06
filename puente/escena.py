import random
import re

from puente.danbooru import AGE_ANCHORS, name_guesses, to_tag
from puente.escena_catalogo import CATALOG
from puente.escena_danbooru import TAGS as DANBOORU
from puente.frases import to_tags as to_phrase_tags
from puente.etiquetas import EXPLICIT, split


LEGACY_OPTIONS = {
    "ropa": ("Vestimenta", {
        "Casual": "casual clothes", "Formal": "formal clothes", "Deportiva": "sportswear",
        "Uniforme escolar": "school uniform", "Kimono": "kimono", "Vestido": "dress",
        "Traje de baño": "swimsuit", "Idol": "idol clothes", "Maid": "maid",
        "Armadura": "armor", "Pijama": "pajamas", "Abrigo de invierno": "winter coat",
    }),
    "pose": ("Pose", {
        "De pie": "standing", "Sentada": "sitting", "Caminando": "walking",
        "Corriendo": "running", "Saltando": "jumping", "Acostada": "lying",
        "Brazos arriba": "arms up", "Signo de paz": "peace sign", "Mirando atrás": "looking back",
        "Manos en la cadera": "hands on hips",
    }),
    "expresion": ("Expresión", {
        "Sonrisa": "smile", "Riendo": "laughing, open mouth", "Guiño": "one eye closed, wink",
        "Seria": "serious", "Sonrojada": "blush", "Sorprendida": "surprised",
        "Triste": "sad", "Enojada": "angry", "Tímida": "shy, embarrassed",
    }),
    "camara": ("Cámara", {
        "Primer plano": "close-up", "Retrato": "portrait", "Plano medio": "upper body",
        "Vaquero": "cowboy shot", "Cuerpo entero": "full body", "Desde arriba": "from above",
        "Desde abajo": "from below", "De costado": "from side", "Plano dinámico": "dutch angle",
    }),
    "fondo": ("Fondo", {
        "Estudio": "studio background", "Fondo simple": "simple background, white background",
        "Ciudad": "cityscape", "Calle de noche": "street, night, city lights",
        "Bosque": "forest", "Playa": "beach, ocean", "Aula": "classroom",
        "Habitación": "bedroom, indoors", "Cafetería": "cafe, indoors",
        "Escenario": "stage, concert", "Cielo": "sky, clouds", "Sakura": "cherry blossoms",
    }),
    "luz": ("Iluminación", {
        "Suave": "soft lighting", "Contraluz": "backlighting", "Atardecer": "golden hour",
        "Noche": "night, moonlight", "Neón": "neon lights", "Cinemática": "cinematic lighting",
        "Luz de ventana": "window light, sunlight", "Dramática": "dramatic lighting",
    }),
}

SCENE_OPTIONS = {
    key: (title, {**options, **{name: value for name, value in LEGACY_OPTIONS.get(key, ("", {}))[1].items()
                              if name not in options}})
    for key, (title, options) in CATALOG.items()
}

FORMATS = {
    "cuadrado": "Cuadrado",
    "vertical": "Vertical",
    "horizontal": "Horizontal",
}

CUSTOM_OUTFIT = "Vestimenta personalizada"
CUSTOM_KEY = "ropa_personalizada"
ORIGINAL_OUTFITS = {"Diseño oficial", "Uniforme original"}
# Trajes alternativos de la ficha («Nombre: etiquetas», uno por línea): se resuelven al generar con la ficha elegida.
ALTERNATE_OUTFITS = ("Traje alternativo 1", "Traje alternativo 2", "Traje alternativo 3")
ALTERNATE_RANDOM = "Traje alternativo (aleatorio)"
RANDOM_RANGES = {
    "Outfit de moda (aleatorio)": ("Balletcore", "Estilo costero"),
    "Traje del mundo (aleatorio)": ("Del mundo · Hanbok (Corea)", "Del mundo · Hanfu de la dinastía Tang (China)"),
    "Vestido de idol (aleatorio)": ("Idol · vestido de debut con volados", "Idol · vestido de boda de escenario"),
    "Clase extracurricular · actividad aleatoria": ("Aula de dibujo extracurricular", "Clase extracurricular de robótica"),
    "Club escolar · actividad aleatoria": ("Club escolar de música", "Club escolar de caligrafía"),
}
RANDOM_CHOICES = {
    "Ropa interior (aleatoria)": ("Ropa interior", "Lencería sensual", "Desnuda con lencería sexy",
                                "Ropa interior característica de Miku"),
    "Escuela · lugar aleatorio": ("Aula escolar", "Patio de escuela", "Gimnasio de escuela", "Azotea de escuela",
                                 "Pasillo de escuela", "Biblioteca de escuela", "Comedor escolar",
                                 "Laboratorio de ciencias escolar", "Entrada con casilleros escolares"),
}

ICONS = {"ropa": "👗", "expresion": "😊", "pose": "🤸", "fondo": "🏞️", "contexto": "📖", "camara": "📷",
         "luz": "💡", "paleta": "🎨", "efectos": "✨", "clima": "🌦️"}

# «Aleatorio» en una categoría: cada generación sortea una opción nueva (con la semilla de la imagen).
# El sorteo deja afuera las opciones explícitas; esas se eligen a mano.
RANDOM_ANY = "🎲 Aleatorio"
RANDOM_POOL = {
    key: [name for name, value in options.items()
          if name not in (CUSTOM_OUTFIT, *RANDOM_RANGES, *RANDOM_CHOICES, *ALTERNATE_OUTFITS, ALTERNATE_RANDOM)
          and not EXPLICIT.search(value.lower())]
    for key, (_, options) in SCENE_OPTIONS.items()
}


def outfit_list(entry):
    """Trajes alternativos de una ficha: [(nombre, etiquetas)], en el orden en que se escribieron."""
    out = []
    for line in str((entry or {}).get("trajes", "")).splitlines():
        name, sep, tags = line.partition(":")
        if not sep:
            name, tags = "", name
        tags = ", ".join(part for part in split(tags) if part)
        if tags:
            out.append((name.strip() or f"Traje {len(out) + 1}", tags))
    return out


def resolve_alternate(choices, entries, rng):
    """«Traje alternativo N» → la vestimenta N de cada ficha elegida (como vestimenta personalizada).
    Sin trajes cargados en la ficha queda el diseño oficial: nunca una etiqueta vacía que borre la ropa."""
    choice = choices.get("ropa")
    if choice not in (*ALTERNATE_OUTFITS, ALTERNATE_RANDOM):
        return choices
    picked = []
    for entry in entries or []:
        outfits = outfit_list(entry)
        if not outfits:
            continue
        if choice == ALTERNATE_RANDOM:
            picked.append(rng.choice(outfits)[1])
        else:
            index = ALTERNATE_OUTFITS.index(choice)
            picked.append(outfits[min(index, len(outfits) - 1)][1])
    out = dict(choices)
    out.pop(CUSTOM_KEY, None)
    if picked:
        out.update({"ropa": CUSTOM_OUTFIT, CUSTOM_KEY: ", ".join(dict.fromkeys(picked))[:600]})
    else:
        out["ropa"] = "Diseño oficial"
    return out


INDOOR = re.compile(
    r"\b(?:indoors?|interior|inside|room|bedroom|studio|classroom|class|library|caf[eé]|kitchen|bathroom|office|"
    r"hallway|corridor|lockers?|cafeteria|dressing|backstage|attic|museum|theat(?:er|re)|opera|cinema|club|"
    r"restaurant|bakery|shop|store|supermarket|laborator(?:y|ies)|lab|workshop|gym|gymnasium|ballroom|"
    r"cathedral|hotel|cabin|carriage|wagon|train car|bus|subway|metro|airport|hangar|indoor pool|fireplace|"
    r"projection|reading|rehearsal|greenhouse|aquarium)\b", re.I)
OUTDOOR = re.compile(
    r"\b(?:outdoors?|sky|skies|clouds?|cloudy|overcast|sun|sunlight|sunrise|sunset|sunshower|dawn|twilight|"
    r"moon|moonlight|crescent|stars?|starry|starlight|comet|eclipse|aurora|rainbow|lightning|storm|thunderstorm|"
    r"rain|drizzle|hail|snow|snowfall|snowy|blizzard|frost|fog|mist|haze|breeze|sandstorm|fireworks?|"
    r"lanterns?|streetlights?|pavement|street|path|trees|leaves|branches|beach|ocean|sea|shore|field|meadow|"
    r"mountain|landscape|fountain|puddle|footprints|meteor|shooting stars|fireflies|pigeons|terrace|rooftop|"
    r"garden|balcony|courtyard|yard|plaza|park)\b", re.I)
# Tomas de grupo: al azar sacaban «1girl» y ponían «multiple girls» con un solo personaje (clones). Se eligen a mano.
GROUP_SHOT = re.compile(r"\b(?:group|multiple (?:girls|boys|people)|[2-9](?:girls|boys)|couple|crowd of friends)\b", re.I)
# Lo que sale de la ventana: con un fondo de interior, el clima elegido a mano se ve afuera, no encima de ella.
THROUGH_WINDOW = "seen through a window, window"


def _scene_text(key, name):
    return (SCENE_OPTIONS.get(key, ("", {}))[1].get(name) or "") if name else ""


def indoor_scene(choices):
    """¿El fondo elegido es un interior? (estudio, aula, habitación, cafetería…)."""
    text = _scene_text("fondo", choices.get("fondo"))
    return bool(text and INDOOR.search(text) and not OUTDOOR.search(text))


def resolve_random(choices, rng):
    """Reemplaza cada «Aleatorio» por una opción concreta, coherente con el fondo.

    El fondo se sortea primero. Si es un interior, lo aleatorio de luz, pose, cámara, clima, efectos y contexto
    deja afuera lo que solo existe al aire libre (cielo, fuegos artificiales, calle, farolitos): con el «Estudio de
    grabación» elegido, «luz de fuegos artificiales» o «iluminar el camino con un farol» arrastraban la imagen a un
    festival nocturno y el estudio no aparecía.
    """
    out = dict(choices)
    if out.get("fondo") == RANDOM_ANY and RANDOM_POOL.get("fondo"):
        out["fondo"] = rng.choice(RANDOM_POOL["fondo"])
    indoor = indoor_scene(out)
    for key, value in choices.items():
        if key == "fondo" or value != RANDOM_ANY or not RANDOM_POOL.get(key):
            continue
        pool = [name for name in RANDOM_POOL[key] if not GROUP_SHOT.search(_scene_text(key, name))] or RANDOM_POOL[key]
        if indoor and key != "ropa":
            pool = [name for name in pool if not OUTDOOR.search(_scene_text(key, name))] or pool
        out[key] = rng.choice(pool)
    return out


OUTFIT_TAG = re.compile(
    r"(^|_)(?:outfit|costume|dress|skirt|uniform|shirt|blouse|jacket|coat|hoodie|"
    r"sweater|cardigan|vest|cape|cloak|kimono|yukata|hanfu|pants|trousers|jeans|shorts|"
    r"leggings|tights|pantyhose|stockings|socks|shoes|boots|sandals|heels|gloves|hat|beret|"
    r"scarf|necktie|bowtie|bikini|swimsuit|leotard|bra|panties|underwear|lingerie|"
    r"pajamas|nude|topless|bottomless|armor)(_|$)"
)

MAIN_GARMENT = re.compile(
    r"(^|_)(?:outfit|costume|clothes|dress|skirt|uniform|shirt|blouse|jacket|coat|hoodie|sweater|cardigan|"
    r"kimono|yukata|hanfu|pants|trousers|jeans|shorts|bikini|swimsuit|leotard|bra|panties|underwear|lingerie|"
    r"pajamas|nude|naked|topless|bottomless|armor|bodysuit|apron|maid|sportswear|gym_uniform)(_|$)"
)
ACCESSORY = re.compile(r"(^|_)(?:ribbon|bow|belt|chain|headphones|choker|necklace|earrings|bracelet|"
                       r"thighhighs|kneehighs|detached_sleeves|sleeves|headdress|headband|hairband|"
                       r"collar|tie|zettai_ryouiki)(_|$)")
# Utilería y prendas sueltas del traje que una ficha vieja (o una LoRA entrenada antes de 1.6.56) dejó en el
# positivo: con otra vestimenta de Escena se van con la ropa (Ayame seguía con la espada y la cuerda en la playa).
OUTFIT_PROP = re.compile(r"(^|_)(?:sword|katana|sheath|sheathed|scabbard|weapon|gun|rifle|staff|spear|polearm|shield|"
                         r"rope|shimenawa|mask|zettai_ryouiki|thighhighs|kneehighs|geta|tabi|zouri|okobo|"
                         r"sleeves|obi|sash|japanese_clothes|clothes)(_|$)")
HAIRSTYLE = re.compile(r"^(?:ponytail|high_ponytail|low_ponytail|side_ponytail|twintails|low_twintails|"
                       r"short_twintails|braid|single_braid|twin_braids|french_braid|hair_bun|double_bun|"
                       r"single_hair_bun|bob_cut|hime_cut|drill_hair|twin_drills|short_hair|medium_hair|"
                       r"long_hair|very_long_hair|absurdly_long_hair|bald|buzz_cut|pixie_cut|messy_hair|"
                       r"straight_hair|wavy_hair|curly_hair|hair_down|hair_up)$")
HAIR_LENGTH = {"short_hair", "medium_hair", "long_hair", "very_long_hair", "absurdly_long_hair"}
HAIR_COLOR = re.compile(r"^(?!multicolored|streaked|gradient|two-tone)[a-z]+_hair$")
EYE_COLOR = re.compile(r"^[a-z]+_eyes$")
EYE_COLORS = {"red", "blue", "green", "yellow", "purple", "pink", "brown", "black", "grey", "white", "orange",
              "aqua", "golden", "amber", "silver"}
HAIR_COLORS = EYE_COLORS | {"blonde", "light_brown", "light_blue", "dark_blue", "light_purple"}
# Lo que la gente escribe y no es una etiqueta → la etiqueta de Danbooru que quería decir.
CORRECTIONS = {
    "pony_tail": "ponytail", "pony_tails": "ponytail", "twin_tails": "twintails", "twintail": "twintails",
    "pig_tails": "twintails", "pigtails": "twintails", "showed_panty": "pantyshot", "showing_panty": "pantyshot",
    "showing_panties": "pantyshot", "panty_shot": "pantyshot", "panty": "panties", "pantie": "panties",
    "without_pantyhose": "bare_legs", "no_pantyhose": "bare_legs", "no_stockings": "bare_legs",
    "without_stockings": "bare_legs", "no_shoes": "barefoot", "without_shoes": "barefoot",
    "no_bra": "no_bra", "without_bra": "no_bra", "naked": "nude", "big_breast": "large_breasts",
    "big_breasts": "large_breasts", "huge_breast": "huge_breasts", "small_breast": "small_breasts",
    "blond_hair": "blonde_hair", "golden_hair": "blonde_hair", "gray_hair": "grey_hair", "gray_eyes": "grey_eyes",
    "smiling": "smile", "blushing": "blush", "crying": "crying", "sit": "sitting", "stand": "standing",
    "legs_extended": "outstretched_legs", "skirt_hitched_up": "skirt_lift", "lifting_skirt": "skirt_lift",
    "hand_on_hips": "hands_on_own_hips", "hands_on_hips": "hands_on_own_hips", "school_girl": "school_uniform",
    "swim_suit": "swimsuit", "bunny_girl": "playboy_bunny", "thigh_highs": "thighhighs", "thigh_high": "thighhighs",
    "knee_highs": "kneehighs", "pantyhoses": "pantyhose", "bikini_swimsuit": "bikini", "eye_closed": "closed_eyes",
    "eyes_close": "closed_eyes", "close_eyes": "closed_eyes", "open_mouth_smile": "open_mouth, smile",
}


def correct(text):
    """Corrige las etiquetas mal escritas del prompt (respeta pesos y mayúsculas de las demás)."""
    out = []
    for part in split(text):
        key = to_tag(part)
        fixed = CORRECTIONS.get(key)
        if fixed and fixed != key and "(" not in part:
            out.append(fixed.replace("_", " "))
        else:
            out.append(part)
    return ", ".join(out)


def _hair_kind(tag):
    if tag in HAIR_LENGTH:
        return "largo"
    if HAIRSTYLE.match(tag):
        return "peinado"
    if HAIR_COLOR.match(tag) and tag[:-5] in HAIR_COLORS:
        return "color_pelo"
    if EYE_COLOR.match(tag) and tag[:-5] in EYE_COLORS:
        return "color_ojos"
    return None


CHARACTER_COUNT = re.compile(r"(?:\d\+?(?:girls?|boys?|others?)|multiple_(?:girls|boys|others)|solo|solo_focus)")
GROUP_POSES = {
    "Vals en pareja", "Espalda con espalda", "Besándose", "Abrazadas", "Caminando de la mano con su pareja",
    "Chocando los cinco", "Selfie en grupo", "Brindando con vasos", "Susurrándose al oído",
    "Tomadas del brazo caminando", "Apoyadas hombro con hombro", "Formación de equipo heroica",
}


def valid_scene(choices):
    if not isinstance(choices, dict) or choices.keys() - (SCENE_OPTIONS.keys() | {CUSTOM_KEY}):
        return False
    custom = choices.get(CUSTOM_KEY, "")
    return (isinstance(custom, str) and len(custom) <= 600
            and (not custom or choices.get("ropa") == CUSTOM_OUTFIT)
            and all(isinstance(value, str) and (not value or value == RANDOM_ANY or value in SCENE_OPTIONS[key][1])
                    for key, value in choices.items() if key != CUSTOM_KEY))


def scene_tags(choices, rng=None):
    if not valid_scene(choices):
        raise ValueError("Opción de escena inválida.")
    tags = {}
    for key, (_, options) in SCENE_OPTIONS.items():
        choice = choices.get(key)
        if not choice:
            continue
        if choice == RANDOM_ANY:
            if rng is None:
                continue        # vista previa: se sortea al generar
            choice = rng.choice(RANDOM_POOL[key])
        if key == "ropa" and (choice in ORIGINAL_OUTFITS or choice in (*ALTERNATE_OUTFITS, ALTERNATE_RANDOM)):
            continue  # la ropa de la ficha queda tal cual: no hay etiqueta que la nombre
        if choice == CUSTOM_OUTFIT:
            tags[key] = choices.get(CUSTOM_KEY, "").strip() or options[choice]
        elif rng is not None and choice in RANDOM_RANGES:
            first, last = RANDOM_RANGES[choice]
            names = list(options)
            names = names[names.index(first):names.index(last) + 1]
            tags[key] = options[rng.choice(names)]
        elif rng is not None and choice in RANDOM_CHOICES:
            tags[key] = options[rng.choice(RANDOM_CHOICES[choice])]
        else:
            tags[key] = options[choice]
    return tags


def scene_prompt(positive, choices):
    return ", ".join(part for part in (positive.strip(), *scene_tags(choices).values()) if part)


ORDER_WEIGHT = 1.15


def weighted(part, weight=ORDER_WEIGHT):
    """Refuerza una etiqueta (no toca las que ya tienen peso ni las frases largas)."""
    text = part.strip()
    if not text or text.startswith(("(", "[", "<")) or len(text.split()) > 6:
        return text
    return f"({text}:{weight})"


def arrange(parts, character_text, scene_parts):
    """Orden final, como lo esperan los modelos entrenados con Danbooru:
    cantidad y edad → quién es (nombre, serie, pelo, ojos de la ficha) → escena (reforzada) →
    lo que escribió el usuario (reforzado) → ropa y accesorios de la ficha.

    El nombre del personaje al final (después de 30 o 40 etiquetas) casi no pesa: salía cualquiera.
    """
    character = {to_tag(part) for part in split(character_text)} if character_text else set()
    count, identity, user, outfit = [], [], [], []
    seen = {to_tag(part) for part in scene_parts}
    for part in parts:
        key = to_tag(part)
        if key in seen:
            continue  # repetida (dos fichas con el mismo tag, o el usuario la escribió de nuevo)
        seen.add(key)
        if CHARACTER_COUNT.fullmatch(key) or key in AGE_ANCHORS:
            count.append(part)   # cantidad y ancla de edad: zona de sujeto, al principio
        elif character and key not in character:
            user.append(weighted(part, 1.1))
        elif OUTFIT_TAG.search(key) or MAIN_GARMENT.search(key) or ACCESSORY.search(key):
            outfit.append(part)
        else:
            identity.append(part)
    return [*count, *identity, *(weighted(part) for part in scene_parts), *user, *outfit]


def phrases_to_tags(positive, character_text=""):
    """A cada frase escrita en Crear (4 palabras o más) se le suman sus etiquetas de Danbooru justo detrás.
    Illustrious/NoobAI no entienden frases; Anima sí, y la frase queda."""
    character = {to_tag(part) for part in split(character_text)}
    out = []
    for part in split(positive):
        out.append(part)
        if to_tag(part) not in character and len(part.split()) >= 4 and not part.startswith(("(", "[", "<")):
            out.extend(tag.replace("_", " ") for tag in to_phrase_tags(part))
    return ", ".join(dict.fromkeys(out))


def to_danbooru(value, family="anima"):
    """Frase del catálogo → etiquetas reales de Danbooru.

    Anima entiende frases: recibe la frase y además las etiquetas. Illustrious/NoobAI no entienden frases:
    reciben solo las etiquetas (la frase queda únicamente si no hay ninguna traducción)."""
    out = []
    for part in split(value):
        tags = DANBOORU.get(to_tag(part))
        if tags is None:
            out.append(part)  # ya es una etiqueta de Danbooru
            continue
        if family == "anima" or not tags:
            out.append(part)
        out.extend(split(tags))
    return ", ".join({to_tag(part): part for part in reversed(out)}[key] for key in dict.fromkeys(map(to_tag, out)))


def condition_scene(positive, negative, choices, seed, original_outfit="", character_text="", fichas=None,
                    family="anima", original_outfit_negative=""):
    """Escena y lo escrito en Crear mandan sobre la ficha, al pie de la letra.

    - Lo que el usuario escribió (todo lo que no viene de la ficha) nunca se quita y va reforzado.
    - Si escribió ropa, la ropa de la ficha sale; si escribió una pose, expresión, lugar, etc. de las
      categorías de Escena, salen las de la ficha de esa misma categoría.
    - Ningún tag pedido (escena o texto) queda anulado por el negativo de la ficha.
    """
    positive = correct(positive)
    positive = phrases_to_tags(positive, character_text)  # Anima entiende frases, pero las etiquetas además
    # sirven para sacar lo de la ficha que contradice lo pedido («standing» si pediste «sitting on a bench»).
    foreign = foreign_character_tags(positive, fichas, character_text)
    if foreign:  # un personaje anterior pegado no puede pasar como «escrito por el usuario»
        positive = ", ".join(part for part in split(positive) if to_tag(part) not in foreign)
    rng = random.Random(seed)
    choices = resolve_random(choices, rng)
    selected = {key: to_danbooru(value, family) for key, value in scene_tags(choices, rng).items()}
    if "clima" in selected and indoor_scene(choices) and OUTDOOR.search(_scene_text("clima", choices.get("clima"))):
        selected["clima"] = f"{selected['clima']}, {THROUGH_WINDOW}"

    def tag_set(text):
        return {to_tag(part) for part in split(text)}

    character = tag_set(character_text) if character_text else set()
    written = {tag for tag in tag_set(positive) if character and tag not in character}
    user = {tag for tag in written if tag not in AGE_ANCHORS and not CHARACTER_COUNT.fullmatch(tag)}
    required = {tag for value in selected.values() for tag in tag_set(value)}
    asked = required | written
    keys = {key for key in selected if key != "ropa"}
    keys |= {key for key, tags in OPTION_TAGS.items() if key != "ropa" and tags & user}
    replaced = set().union(*(OPTION_TAGS[key] for key in keys)) - asked - AGE_ANCHORS
    user_outfit = any(MAIN_GARMENT.search(tag) for tag in user)  # un accesorio suelto no cambia el traje
    replace_outfit = ("ropa" in selected and choices["ropa"] not in ORIGINAL_OUTFITS) or user_outfit
    original = tag_set(original_outfit) - asked if replace_outfit else set()
    user_hair = {_hair_kind(tag) for tag in user} - {None}
    has_count = any(CHARACTER_COUNT.fullmatch(tag) for tag in asked)
    group_pose = choices.get("pose") in GROUP_POSES
    base = []
    for part in split(positive):
        tag = to_tag(part)
        if tag in required:
            continue  # va con la escena, reforzado
        if tag not in written:  # solo se recorta lo que vino de la ficha
            if tag in original or (tag in replaced and not CHARACTER_COUNT.fullmatch(tag)):
                continue
            if replace_outfit and (OUTFIT_TAG.search(tag) or (OUTFIT_PROP.search(tag) and "hair" not in tag))                     and "(" not in tag:
                continue
            if _hair_kind(tag) in user_hair:
                continue  # el usuario pidió otro peinado / color: el de la ficha sale
            if (has_count and CHARACTER_COUNT.fullmatch(tag) and tag not in asked) or (group_pose and tag in {"solo", "solo_focus"}):
                continue
        base.append(part)
    # «pony tail» pedido tiene que ganarle a «ponytail» del negativo de la ficha: se compara sin _ ni espacios.
    loose = {tag.replace("_", "") for tag in asked}
    # Con otra vestimenta, el negativo de la ropa de la ficha («school uniform», «sneakers»…) peleaba con lo pedido.
    if replace_outfit:
        loose |= {to_tag(part).replace("_", "") for part in split(original_outfit_negative)}
    negative_tags = [part for part in split(negative) if to_tag(part).replace("_", "") not in loose]
    scene_parts = [part for value in selected.values() for part in split(value)]
    if not selected and not character_text:
        return positive, ", ".join(negative_tags)
    return ", ".join(arrange(base, character_text, scene_parts)), ", ".join(negative_tags)


def _clothing(tag):
    return bool(OUTFIT_TAG.search(tag) or MAIN_GARMENT.search(tag) or ACCESSORY.search(tag))


# Por categoría: qué etiquetas de la ficha reemplaza una elección de Escena. Una pose o cámara que
# nombra una prenda («skirt flaring out») no le quita la falda a la ficha: eso solo lo hace «ropa».
OPTION_TAGS = {
    key: {tag for value in options.values() for part in split(to_danbooru(value))
          if (tag := to_tag(part)) and (key == "ropa" or not _clothing(tag))}
    for key, (_, options) in SCENE_OPTIONS.items()
}
# La expresión por defecto de la ficha (la que trae una LoRA entrenada: «light_smile, closed_mouth») también la
# reemplaza la expresión elegida en Escena; si no, la «Riendo» o la «Enojada» peleaban con la boca cerrada fija.
DEFAULT_EXPRESSIONS = {
    "light_smile", "closed_mouth", "smile", "grin", "smirk", "smug", "teeth", "upper_teeth_only", "parted_lips",
    "open_mouth", ":d", ":3", ":o", ";d", "happy", "expressionless", "light_blush", "blush", "fang_out", ":p",
}
OPTION_TAGS["expresion"] |= DEFAULT_EXPRESSIONS


def _ficha_tags(entry):
    return {to_tag(part) for key in ("positivo", "ropa", "danbooru") for part in split(entry.get(key, ""))} - {""}


def _ficha_names(entry, shared):
    """Lo que nombra al personaje: los tags del principio de su ficha (antes del ancla de edad) que no
    comparte con otras fichas — «hatsune_miku», «udagawa_ako», el disparador de su LoRA."""
    title = entry.get("nombre", "")
    called = {to_tag(title), *name_guesses(title)} - {""}
    names = []
    for index, part in enumerate(split(entry.get("positivo", ""))):
        tag = to_tag(part)
        if tag in AGE_ANCHORS or index >= 5:
            break
        if tag and not CHARACTER_COUNT.fullmatch(tag) and (shared.get(tag, 0) == 1 or tag in called):
            names.append(tag)
    return set(names)


def foreign_character_tags(positive, fichas, character_text):
    """Tags de un personaje NO elegido que quedaron pegados en el prompt (de una ficha anterior,
    de «usar ajustes» de otra imagen o de un prompt guardado).

    Una ficha cuenta como «pegada» si su nombre está en el prompt o si está más de la mitad de su texto.
    De esa ficha se sacan nombre, serie, pelo, ojos y ropa; nunca lo que también tiene la ficha elegida
    ni lo general (poses, expresiones, lugares, luz, cantidad, edad).
    """
    if not fichas or not character_text:
        return set()
    present = {to_tag(part) for part in split(positive)}
    keep = {to_tag(part) for part in split(character_text)}
    generic = set().union(*(tags for key, tags in OPTION_TAGS.items() if key != "ropa")) | AGE_ANCHORS
    sets = [(entry, _ficha_tags(entry)) for entry in fichas]
    shared = {}
    for _, tags in sets:
        for tag in tags:
            shared[tag] = shared.get(tag, 0) + 1
    foreign = set()
    for entry, tags in sets:
        own = tags - keep
        if not own or not (own & present):
            continue
        specific = {tag for tag in own if tag not in generic and not CHARACTER_COUNT.fullmatch(tag)}
        names = _ficha_names(entry, shared) - keep
        stuck = names & present or (len(specific) >= 4 and len(specific & present) * 2 > len(specific))
        if stuck:
            foreign |= specific & present
    return foreign
