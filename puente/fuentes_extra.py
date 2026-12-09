"""Más fuentes para el buscador de LoRAs, cuando Danbooru no encuentra al personaje o tiene pocas imágenes.

1. Nombres: AniList da el nombre completo, el orden japonés y los alias, y con eso se vuelve a probar Danbooru.
2. Etiquetas: Safebooru, Konachan y Yande.re tienen sus propias etiquetas de personaje (a veces el que falta en
   Danbooru está ahí, o con más imágenes).
3. Imágenes: de esos tres boorus y de la web (buscador de imágenes de Bing, que también trae lo de Pinterest,
   Zerochan, Pixiv y las wikis). Nada de esto llega con etiquetas fiables: el entrenador las etiqueta con el
   etiquetador WD y descarta lo que no es el personaje solo (entrenador/imagenes_dataset.py).

Google no entra directo: corta las búsquedas automáticas (pantalla de consentimiento o captcha) y su API pide clave
de pago. Pinterest tampoco responde a programas (403); sus pines llegan por el buscador de imágenes.
"""

import hashlib
import html
import json
import re
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen

from puente.danbooru import AGENT
from puente.refinador import plain

BROWSER = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
           "Chrome/131.0 Safari/537.36")
ANILIST = "https://graphql.anilist.co"
SAFEBOORU = "https://safebooru.org/index.php"
MOEBOORUS = {"konachan": "https://konachan.net", "yandere": "https://yande.re"}
BING = "https://www.bing.com/images/async"
BING_SEARCH = "https://www.bing.com/images/search"
TIMEOUT = 8
MURL = re.compile(r'"murl":"([^"]+)"')
IMAGE_EXT = (".jpg", ".jpeg", ".png", ".webp")
# en la web: lo que es foto, merchandising o captura de video no sirve
WEB_SKIP = re.compile(r"(cosplay|figure|figma|nendoroid|plush|merch|keychain|acrylic|shirt|poster|wallpaper.*\d{3,}x|"
                      r"youtube|ytimg|tiktok|amazon|ebay|aliexpress|etsy|mercari|redbubble)", re.IGNORECASE)


def _json(url, data=None, agent=AGENT, timeout=TIMEOUT):
    headers = {"User-Agent": agent}
    if data is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(data).encode()
    with urlopen(Request(url, data=data, headers=headers), timeout=timeout) as response:
        return json.loads(response.read(6_000_000) or b"null")


def _text(url, timeout=TIMEOUT):
    with urlopen(Request(url, headers={"User-Agent": BROWSER, "Accept-Language": "en"}), timeout=timeout) as response:
        return response.read(3_000_000).decode("utf-8", "replace")


# ---------------------------------------------------------------------------------------------------------------
# Nombres
_anilist = {}


def anilist(query):
    """[{'nombres', 'nativo', 'series', 'imagen', 'favoritos', 'exacto'}] de AniList: nombre completo, orden
    japonés, apodos y nombres alternativos (también los de spoiler), y la obra principal.

    exacto: lo escrito es uno de sus nombres o apodos entero («Genesis» es Tenchi Kaibyaku, no «Mother of
    Genesis»)."""
    key = plain(query)
    if key in _anilist:
        return _anilist[key]
    gql = ("query($q:String){Page(perPage:15){characters(search:$q,sort:[SEARCH_MATCH,FAVOURITES_DESC]){"
           "favourites name{full first last native alternative alternativeSpoiler} image{large} "
           "media(perPage:2,sort:POPULARITY_DESC){nodes{title{romaji english native}}}}}}")
    found = []
    try:
        data = _json(ANILIST, {"query": gql, "variables": {"q": query}}, timeout=6)
        for row in (((data or {}).get("data") or {}).get("Page") or {}).get("characters") or []:
            name = row.get("name") or {}
            names = [name.get("full"), *(name.get("alternative") or []), *(name.get("alternativeSpoiler") or [])]
            if name.get("first") and name.get("last"):
                names.append(f"{name['last']} {name['first']}")   # orden japonés, el de Danbooru
            names = [n for n in dict.fromkeys(names) if n and plain(n)]
            series = []
            for node in ((row.get("media") or {}).get("nodes") or []):
                series += [t for t in (node.get("title") or {}).values() if t]
            image = (row.get("image") or {}).get("large") or ""
            found.append({"nombres": names, "nativo": name.get("native") or "",
                          "series": list(dict.fromkeys(series)), "imagen": "" if "/default." in image else image,
                          "favoritos": row.get("favourites") or 0,
                          "exacto": any(plain(n) == key for n in names + [name.get("native") or ""])})
    except (OSError, ValueError, TypeError, AttributeError):
        pass
    _anilist[key] = found
    return found


def by_alias(query):
    """El personaje cuyo nombre o apodo es exactamente lo escrito (el más conocido si hay varios), o None."""
    exact = [entry for entry in anilist(query) if entry["exacto"]]
    return max(exact, key=lambda entry: entry["favoritos"]) if exact else None


SEPARATORS = (" - ", " – ", " — ", " / ", " | ", ", ", " de ", " del ", " from ", " of ", " en ", " in ")
_resolved = {}


def split_query(query):
    """[(nombre, serie)] que puede haber escrito el usuario: «Genesis (Tensei Goblin…)», «Genesis - Tensei…»,
    «Genesis de Tensei…». Lo confirma después AniList: un nombre con «de» adentro no se rompe si la serie no existe."""
    text = " ".join(str(query or "").split())
    out = []
    match = re.match(r"^(.+?)\s*[(\[](.+?)[)\]]?\s*$", text)
    if match:
        out.append((match.group(1).strip(), match.group(2).strip()))
    low = text.lower()
    for sep in SEPARATORS:
        start = low.find(sep)
        while start > 0:
            name, series = text[:start].strip(" (["), text[start + len(sep):].strip(" )]")
            if len(plain(name)) >= 2 and len(plain(series)) >= 3:
                out.append((name, series))
            start = low.find(sep, start + 1)
    return list(dict.fromkeys(out))


def _same_name(wanted, name):
    have = plain(name).replace(":", " ").split()
    return bool(wanted) and bool(have) and (wanted == have or set(wanted) <= set(have) or set(have) <= set(wanted)
                                            and len(have) >= 2)


def anilist_in_series(name, series):
    """El personaje dentro de la obra, en AniList: {'nombres', 'nativo', 'series', 'imagen'} o None.

    Sirve para los que se buscan por un apodo o un título traducido («Genesis» es Tenchi Kaibyaku en
    «Tensei Goblin dakedo Shitsumon Aru?»): con el nombre solo, AniList devuelve personajes de otras obras."""
    gql = ("query($s:String){Page(perPage:3){media(search:$s,sort:[SEARCH_MATCH,POPULARITY_DESC]){"
           "title{romaji english native} characters(perPage:50,sort:[ROLE,FAVOURITES_DESC]){nodes{"
           "name{full first last native alternative alternativeSpoiler} image{large}}}}}}")
    wanted = plain(name).replace(":", " ").split()
    data = _json(ANILIST, {"query": gql, "variables": {"s": series}}, timeout=8)
    for media in (((data or {}).get("data") or {}).get("Page") or {}).get("media") or []:
        titles = [t for t in (media.get("title") or {}).values() if t]
        for node in ((media.get("characters") or {}).get("nodes") or []):
            row = node.get("name") or {}
            names = [row.get("full"), *(row.get("alternative") or []), *(row.get("alternativeSpoiler") or [])]
            if row.get("first") and row.get("last"):
                names.append(f"{row['last']} {row['first']}")
            names = [n for n in dict.fromkeys(names) if n and plain(n)]
            if any(_same_name(wanted, n) for n in names):
                image = (node.get("image") or {}).get("large") or ""
                return {"nombres": names, "nativo": row.get("native") or "", "series": titles,
                        "imagen": "" if "/default." in image else image}
    return None


def resolve(query):
    """{'nombre', 'serie', 'nombres', 'nativo', 'series', 'imagen'} de lo escrito.

    Si trae la obra («Genesis (Tensei Goblin dakedo Shitsumon Aru?)») y AniList la confirma, o si lo escrito es un
    apodo o nombre alternativo exacto, el nombre real, los alias, la obra y la imagen oficial; si no, lo escrito tal
    cual y la serie vacía."""
    key = plain(query)
    if key in _resolved:
        return _resolved[key]
    found = {"nombre": " ".join(str(query or "").split()), "serie": "", "nombres": [], "nativo": "", "series": [],
             "imagen": ""}
    for name, series in split_query(query):
        try:
            hit = anilist_in_series(name, series)
        except (OSError, ValueError, TypeError, AttributeError):
            hit = None
        if hit:
            found = {"nombre": name, "serie": hit["series"][0] if hit["series"] else series, **hit}
            break
    else:
        # sin la obra: un apodo o nombre alternativo exacto («Genesis», «Emilia-tan», «Rem-rin»)
        hit = by_alias(found["nombre"])
        if hit:
            found.update({field: hit[field] for field in ("nombres", "nativo", "series", "imagen")})
            found["serie"] = hit["series"][0] if hit["series"] else ""
    _resolved[key] = found
    return found


def series_words(found):
    """Palabras de la obra (todas las formas del título) para comparar con etiquetas y series de los boorus."""
    from puente.refinador import SERIES_SMALL
    words = set()
    for title in found.get("series") or [found.get("serie") or ""]:
        words |= set(plain(title).replace(":", " ").split())
    return words - SERIES_SMALL


def resolve_for(query, tag="", series=""):
    """resolve(query), pero vacío si ya se conoce el personaje (tag/series de los boorus) y AniList habla de otra
    obra: «Miku» es hatsune_miku en Danbooru, no la Miku de Gokushufudou."""
    found = resolve(query)
    known = set(re.split(r"[_():\s]+", f"{tag} {series}".lower())) - {""}
    if tag and found["serie"] and not series_words(found) & known:
        return {**found, "nombre": found["nombre"], "serie": "", "nombres": [], "nativo": "", "series": [],
                "imagen": ""}
    return found


def guesses(query):
    """Nombres para volver a probar en Danbooru: los de AniList (dentro de la obra si se escribió), sin repetir."""
    found = resolve(query)
    out = list(found["nombres"])
    if not out:
        for entry in anilist(found["nombre"])[:2]:
            out += entry["nombres"]
    if found["serie"] and plain(found["nombre"]) != plain(query):
        out.insert(0, found["nombre"])
    return [name for name in dict.fromkeys(out) if plain(name) and plain(name) != plain(query)][:6]


def _tag_words(query):
    return [w for w in plain(query).replace(":", " ").split() if w]


def booru_tag(query):
    """(etiqueta, imágenes, sitio) del personaje en Safebooru, Konachan o Yande.re, el que más tenga; o None.

    Prueba lo escrito y los nombres de AniList en los dos órdenes (minami_kotori / kotori_minami)."""
    found = resolve(query)
    series = series_words(found)
    names = [found["nombre"], *guesses(query)]
    wanted = []
    for name in names:
        words = _tag_words(name)
        if words:
            wanted.append(words)
            if len(words) == 2:
                wanted.append(words[::-1])
    best = None

    def safebooru(words):
        rows = _json(SAFEBOORU.replace("index.php", "autocomplete.php") + "?" + urlencode({"q": "_".join(words)}))
        out = []
        for row in rows if isinstance(rows, list) else []:
            match = re.match(r"^(.*) \((\d+)\)$", str(row.get("label", "")))
            if match and set(words) <= set(re.split(r"[_():]+", match.group(1))):
                out.append((match.group(1), int(match.group(2)), "safebooru"))
        return out

    def moebooru(site, words):
        rows = _json(f"{MOEBOORUS[site]}/tag.json?" + urlencode({"name": "_".join(words), "type": 4,
                                                                  "order": "count", "limit": 10}))
        return [(row["name"], int(row.get("count") or 0), site) for row in rows if isinstance(row, dict)
                and set(words) <= set(re.split(r"[_():]+", str(row.get("name", ""))))]

    jobs = []
    with ThreadPoolExecutor(6) as pool:
        for words in wanted[:6]:
            jobs.append(pool.submit(safebooru, words))
            for site in MOEBOORUS:
                jobs.append(pool.submit(moebooru, site, words))
        for job in jobs:
            try:
                for item in job.result():
                    # Safebooru mezcla etiquetas generales: solo vale si el nombre entero coincide
                    if item[2] == "safebooru" and not any("_".join(w) == item[0].split("_(")[0] for w in wanted):
                        continue
                    # «genesis_(elsword)» no es la Genesis de otra obra: el calificador tiene que ser de la serie
                    qualifier = re.findall(r"_\(([^)]*)\)", item[0])
                    if series and qualifier and not series & set(re.split(r"[_:]+", qualifier[-1])):
                        continue
                    # con la obra conocida, un apodo de una palabra («genesis») sin calificador es de cualquiera
                    if series and not qualifier and "_" not in item[0]:
                        continue
                    if not best or item[1] > best[1]:
                        best = item
            except (OSError, ValueError, TypeError, KeyError):
                continue
    return best if best and best[1] >= 5 else None


# ---------------------------------------------------------------------------------------------------------------
# Imágenes (solo direcciones: el entrenador baja, etiqueta y filtra)
def _safebooru_posts(tag, limit, page=0):
    rows = _json(SAFEBOORU + "?" + urlencode({"page": "dapi", "s": "post", "q": "index", "json": 1, "limit": limit,
                                              "pid": page,
                                              "tags": f"{tag} solo -comic -monochrome -multiple_views"}))
    out = []
    for row in rows if isinstance(rows, list) else []:
        if row.get("rating") not in ("general", "safe", "sensitive") or min(row.get("width") or 0,
                                                                            row.get("height") or 0) < 640:
            continue
        url = row.get("sample_url") if row.get("sample") else row.get("file_url")
        if url:
            out.append({"url": url, "fuente": "safebooru", "id": f"safebooru-{row.get('id')}",
                        "etiquetas": str(row.get("tags", "")).split()})
    return out


def _moebooru_posts(site, tag, limit, page=0):
    rows = _json(f"{MOEBOORUS[site]}/post.json?" + urlencode({"tags": f"{tag} rating:s", "limit": limit,
                                                              "page": page + 1}))
    out = []
    for row in rows if isinstance(rows, list) else []:
        if min(row.get("width") or 0, row.get("height") or 0) < 640:
            continue
        url = row.get("sample_url") or row.get("jpeg_url") or row.get("file_url")
        if url:
            out.append({"url": url, "fuente": site, "id": f"{site}-{row.get('id')}",
                        "etiquetas": str(row.get("tags", "")).split()})
    return out


def _bing_pages(query, limit, first=0):
    """Direcciones originales («murl») de Bing Imágenes: el pedido «async» y, si vuelve vacío (pasa desde fines de
    2026), una vez la página de búsqueda común. Bing a veces responde sin resultados: no se insiste, las otras
    fuentes cubren lo que falte."""
    urls = []
    for url in (f"{BING}?" + urlencode({"q": query, "first": first, "count": min(150, limit * 2), "mmasync": 1,
                                         "adlt": "strict", "qft": "+filterui:imagesize-large"}),
                f"{BING_SEARCH}?" + urlencode({"q": query, "qft": "+filterui:imagesize-large",
                                               **({"first": first + 1} if first else {})})):
        try:
            urls = MURL.findall(html.unescape(_text(url, timeout=10)))
        except OSError:
            continue
        if urls:
            break
    return list(dict.fromkeys(urls))


def _bing(query, limit, only_host="", first=0):
    """Direcciones de imágenes grandes del buscador de imágenes de Bing (búsqueda segura estricta).
    first: desde qué resultado (las rondas siguientes piden otra página)."""
    out = []
    for url in _bing_pages(query, limit * (3 if only_host else 1), first):
        url = url.replace("\\/", "/")
        host = urlsplit(url).hostname or ""
        if (not url.startswith("https://") or WEB_SKIP.search(url) or (only_host and only_host not in host)
                or not urlsplit(url).path.lower().endswith(IMAGE_EXT)):
            continue
        source = "pinterest" if "pinimg.com" in host else "web"
        row = {"url": url, "fuente": source, "id": f"{source}-{hashlib.md5(url.encode()).hexdigest()[:12]}",
               "etiquetas": []}
        if source == "pinterest":
            # el pin en tamaño original; si no existe, el de 736 que dio el buscador
            row["url"], row["alterna"] = re.sub(r"/(?:\d+x|\d+x\d+)/", "/originals/", url, count=1), url
        out.append(row)
    return out[:limit]


def image_urls(query, tag="", series="", cantidad=40, ronda=0):
    """Direcciones de imágenes del personaje en todas las fuentes extra, intercaladas (para que ninguna domine).

    tag: la etiqueta de booru si se conoce (de Danbooru o de booru_tag); series: la obra, para afinar la web.
    ronda: 0 la primera búsqueda; 1 y 2 piden las páginas siguientes y otras frases (fan art, capturas del anime,
    el nombre japonés), para sumar más cuando el filtro deja pocas (de la web pasa una de cada cuatro)."""
    found = resolve_for(query, tag, series)
    if tag:
        title = re.sub(r"_\(.*?\)$", "", tag).replace("_", " ")
    else:
        title = found["nombres"][0] if found["nombres"] else found["nombre"]
    series = series.replace("_", " ") or found["serie"]
    web_query = " ".join(dict.fromkeys(f"{title} {series}".split()))[:100]
    per = max(20, cantidad)
    first = ronda * per * 2
    if ronda == 0:
        tasks = {"pinterest": lambda: _bing(f"{web_query} pinterest", per, "pinimg.com"),
                 "web": lambda: _bing(f"{web_query} anime character", per),
                 "web2": lambda: _bing(f"{web_query} official art", per // 2)}
    else:
        tasks = {"pinterest": lambda: _bing(f"{web_query} pinterest", per, "pinimg.com", first),
                 "web": lambda: _bing(f"{web_query} {'fanart' if ronda == 1 else 'wallpaper'}", per),
                 "web2": lambda: _bing(f"{web_query} {'anime screenshot' if ronda == 1 else 'illustration'}", per),
                 "web5": lambda: _bing(f"{web_query} anime character", per, "", first)}
    # obra confirmada por AniList: también con el apodo y el título en inglés, y en japonés
    alias = next((n for n in found["nombres"] if plain(n) != plain(title)), "")
    english = next((t for t in found["series"][1:2] if plain(t)), "")
    if alias and english:
        tasks["web3"] = lambda: _bing(f"{alias} {english}"[:100], per // 2 if not ronda else per, "", first)
    native_title = next((t for t in found["series"] if not plain(t)), "")
    if found["nativo"] and native_title:
        tasks["web4"] = lambda: _bing(f"{found['nativo']} {native_title}" + (" イラスト" if ronda else ""),
                                      per // 2 if not ronda else per, "", first if ronda > 1 else 0)
    if tag:   # cada ronda, la página siguiente de los boorus (las ya bajadas no se repiten)
        tasks["safebooru"] = lambda: _safebooru_posts(tag, per * 2, ronda)
        for site in MOEBOORUS:
            tasks[site] = lambda site=site: _moebooru_posts(site, tag, per * 2, ronda)
    lists, used = {}, []
    with ThreadPoolExecutor(len(tasks)) as pool:
        futures = {name: pool.submit(job) for name, job in tasks.items()}
        for name, future in futures.items():
            try:
                lists[name] = future.result()
                if lists[name]:
                    used.append(name)
            except (OSError, ValueError, TypeError, KeyError):
                lists[name] = []
    ordered, seen = [], set()
    for row in zip_longest_all(*lists.values()):
        if row and row["url"] not in seen:
            seen.add(row["url"])
            ordered.append(row)
    names = {"safebooru": "Safebooru", "konachan": "Konachan", "yandere": "Yande.re", "web": "Web (Bing)",
             "web2": "Web (Bing)", "web3": "Web (Bing)", "web4": "Web (Bing)", "web5": "Web (Bing)",
             "pinterest": "Pinterest"}
    return ordered, list(dict.fromkeys(names[name] for name in used))


def zip_longest_all(*lists):
    for i in range(max((len(items) for items in lists), default=0)):
        for items in lists:
            if i < len(items):
                yield items[i]


_series = {}


def series_characters(query):
    """Los personajes de una obra, para elegir a cuál crearle la LoRA: {'serie', 'titulos', 'otras', 'personajes':
    [{'nombre', 'alias', 'rol', 'favoritos', 'imagen', 'consulta'}]}. 'consulta' es «Nombre (Serie)», lo que el
    entrenador automático resuelve sin confundirse de personaje; principales primero, después los más conocidos."""
    key = plain(query)
    if len(key) < 2:
        return {"serie": "", "titulos": [], "otras": [], "personajes": []}
    if key in _series:
        return _series[key]
    gql = ("query($s:String){Page(perPage:6){media(search:$s,sort:[SEARCH_MATCH,POPULARITY_DESC]){title{romaji english "
           "native} characters(perPage:50,sort:[ROLE,FAVOURITES_DESC]){edges{role node{favourites "
           "name{full alternative} image{large}}}}}}}")
    data = _json(ANILIST, {"query": gql, "variables": {"s": query}}, timeout=10)
    works = (((data or {}).get("data") or {}).get("Page") or {}).get("media") or []
    # la misma obra viene como anime y como manga: se toma la primera y se le suman los personajes de las otras
    # versiones con el mismo título (el manga suele tener más)
    first = next((work for work in works if ((work.get("characters") or {}).get("edges"))), None)
    if not first:
        result = {"serie": "", "titulos": [], "otras": [], "personajes": []}
        _series[key] = result
        return result
    title = first.get("title") or {}
    main = title.get("romaji") or title.get("english") or title.get("native") or query
    same = {plain(t) for t in title.values() if t}
    rows, seen, others = [], set(), []
    for work in works:
        titles = work.get("title") or {}
        if work is not first and not same & {plain(t) for t in titles.values() if t}:
            name = titles.get("romaji") or titles.get("english")
            if name and plain(name) not in {plain(o) for o in others} and plain(name) not in same:
                others.append(name)
            continue
        for edge in ((work.get("characters") or {}).get("edges") or []):
            node = edge.get("node") or {}
            name = ((node.get("name") or {}).get("full") or "").strip()
            if not name or plain(name) in seen:
                continue
            seen.add(plain(name))
            image = (node.get("image") or {}).get("large") or ""
            rows.append({"nombre": name, "alias": [a for a in (node.get("name") or {}).get("alternative") or [] if a][:4],
                         "rol": {"MAIN": "principal", "SUPPORTING": "secundario"}.get(edge.get("role"), "de fondo"),
                         "favoritos": node.get("favourites") or 0,
                         "imagen": "" if "/default." in image else image,
                         "consulta": f"{name} ({main})"})
    order = {"principal": 0, "secundario": 1, "de fondo": 2}
    rows.sort(key=lambda row: (order[row["rol"]], -row["favoritos"]))
    result = {"serie": main, "titulos": [t for t in dict.fromkeys(title.values()) if t], "otras": others[:4],
              "personajes": rows[:80]}
    _series[key] = result
    return result


def character_image(url):
    """La imagen de un personaje de AniList (para las miniaturas de la lista del celular); solo de su CDN."""
    host = urlsplit(str(url or "")).hostname or ""
    if urlsplit(str(url or "")).scheme != "https" or not (host == "anilist.co" or host.endswith(".anilist.co")):
        raise ValueError("Imagen de origen no permitido.")
    with urlopen(Request(url, headers={"User-Agent": AGENT}), timeout=15) as response:
        data = response.read(3_000_001)
    if len(data) > 3_000_000:
        raise ValueError("La imagen es demasiado grande.")
    return data
