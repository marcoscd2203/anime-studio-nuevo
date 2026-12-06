"""Que un personaje no aparezca dos veces en la misma imagen.

Con Anima Turbo (CFG 1) el negativo no actúa: la defensa va en el positivo. Se cuenta la gente pedida
(1girl, 2girls, 1girl + 1boy…): con una sola persona se refuerza «solo» y se quitan las etiquetas que
invitan a repetirla; con varias se fija la cantidad. El negativo suma lo mismo para los modelos con CFG > 1.
"""

import re

from puente.etiquetas import split

COUNT = re.compile(r"^(\d+|multiple)\s*(girl|boy|other)s?$")
WEIGHTED = re.compile(r"^\((.+):\s*[\d.]+\)$")
# En el positivo repiten al personaje: afuera siempre que haya gente contada.
REPEATS = {"clone", "clones", "duplicate", "multiple persona", "multiple views", "split screen",
           "character sheet", "reference sheet", "variations", "turnaround", "multiple drawings"}
NEGATIVE_ALWAYS = ["clone", "duplicate", "multiple persona", "multiple views", "split screen"]
NEGATIVE_SINGLE = ["multiple girls", "multiple boys", "2girls", "2boys"]
SOLO = "(solo:1.3)"


def bare(part):
    """Etiqueta sin peso ni guiones bajos, en minúsculas: «(Multiple_Girls:1.2)» -> «multiple girls»."""
    match = WEIGHTED.match(part.strip())
    text = match.group(1) if match else part
    return re.sub(r"\s+", " ", text.replace("_", " ").replace("\\", "")).strip().lower()


def people(keys):
    """Cuántas personas pide el prompt: None si no hay etiquetas de cantidad."""
    total, found = 0, False
    for key in keys:
        match = COUNT.match(key)
        if match:
            found = True
            total += 2 if match.group(1) == "multiple" else int(match.group(1))
    return total if found else None


def gender(entry):
    """girl / boy / other según la identidad de la ficha (el prompt Danbooru de Anima no trae 1girl)."""
    tags = {bare(part) for field in ("positivo", "danbooru") for part in split(str(entry.get(field, "")))}
    return "girl" if "1girl" in tags else "boy" if "1boy" in tags else "other"


def count_tags(genders):
    tags = []
    for kind in ("girl", "boy", "other"):
        n = genders.count(kind)
        if n:
            tags.append(f"1{kind}" if n == 1 else f"{n}{kind}s" if n <= 6 else f"multiple {kind}s")
    return tags


def chosen(character_text, fichas, prompt_of):
    """Fichas cuyo prompt está (casi) entero en el texto de personajes que mandó Crear."""
    have = {bare(part) for part in split(character_text)}
    found = []
    for entry in fichas or []:
        tags = {bare(part) for part in split(prompt_of(entry))} if isinstance(entry, dict) else set()
        if len(tags) >= 3 and len(tags & have) >= 0.8 * len(tags):
            found.append(entry)
    return found


def no_clones(positive, negative, genders=()):
    """genders: girl/boy/other de cada personaje elegido; completa la cantidad si el prompt no la trae."""
    parts = split(positive)
    keys = [bare(part) for part in parts]
    count = people(keys)
    if genders and (count is None or count < len(genders)):
        # Menos gente que fichas elegidas: manda la cuenta de las fichas (una «1girl» suelta de una ficha vieja).
        kept = [(part, key) for part, key in zip(parts, keys) if not COUNT.match(key) and key != "solo"]
        parts, keys = [part for part, _ in kept], [key for _, key in kept]
        added = count_tags(list(genders))
        added = added if len(genders) == 1 else [f"({tag}:1.2)" for tag in added]
        parts, keys = added + parts, [bare(tag) for tag in added] + keys
        count = len(genders)
    if count is None:
        return positive, negative
    kept = [(part, key) for part, key in zip(parts, keys) if key not in REPEATS]
    if count == 1:
        kept = [(part, key) for part, key in kept if key != "solo"]
        anchor = next((i for i, (_, key) in enumerate(kept) if COUNT.match(key)), -1)
        kept.insert(anchor + 1, (SOLO, "solo"))
    else:
        kept = [(part, key) for part, key in kept if key not in ("solo", "solo focus")]
    extra = NEGATIVE_ALWAYS + (NEGATIVE_SINGLE if count == 1 else ["solo"])
    have = {bare(part) for part in split(negative)}
    negative = ", ".join(split(negative) + [tag for tag in extra if tag not in have])
    return ", ".join(part for part, _ in kept), negative
