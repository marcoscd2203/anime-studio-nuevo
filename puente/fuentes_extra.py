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
    """[{'nombres': [...], 'series': [...]}] de AniList: nombre completo, nativo, alias y la obra principal."""
    key = plain(query)
    if key in _anilist:
        return _anilist[key]
    gql = ("query($q:String){Page(perPage:4){characters(search:$q,sort:[SEARCH_MATCH,FAVOURITES_DESC]){"
           "name{full first last alternative} media(perPage:2,sort:POPULARITY_DESC){nodes{title{romaji english}}}}}}")
    found = []
    try:
        data = _json(ANILIST, {"query": gql, "variables": {"q": query}}, timeout=6)
        for row in (((data or {}).get("data") or {}).get("Page") or {}).get("characters") or []:
            name = row.get("name") or {}
            names = [name.get("full"), *(name.get("alternative") or [])]
            if name.get("first") and name.get("last"):
                names.append(f"{name['last']} {name['first']}")   # orden japonés, el de Danbooru
            series = []
            for node in ((row.get("media") or {}).get("nodes") or []):
                series += [t for t in (node.get("title") or {}).values() if t]
            found.append({"nombres": list(dict.fromkeys(n for n in names if n)),
                          "series": list(dict.fromkeys(series))})
    except (OSError, ValueError, TypeError, AttributeError):
        pass
    _anilist[key] = found
    return found


def guesses(query):
    """Nombres para volver a probar en Danbooru: lo escrito y lo que dice AniList, sin repetir."""
    out = []
    for entry in anilist(query)[:2]:
        out += entry["nombres"]
    return [name for name in dict.fromkeys(out) if plain(name) and plain(name) != plain(query)][:6]


def _tag_words(query):
    return [w for w in plain(query).replace(":", " ").split() if w]


def booru_tag(query):
    """(etiqueta, imágenes, sitio) del personaje en Safebooru, Konachan o Yande.re, el que más tenga; o None.

    Prueba lo escrito y los nombres de AniList en los dos órdenes (minami_kotori / kotori_minami)."""
    names = [query, *guesses(query)]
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
                    if not best or item[1] > best[1]:
                        best = item
            except (OSError, ValueError, TypeError, KeyError):
                continue
    return best if best and best[1] >= 5 else None


# ---------------------------------------------------------------------------------------------------------------
# Imágenes (solo direcciones: el entrenador baja, etiqueta y filtra)
def _safebooru_posts(tag, limit):
    rows = _json(SAFEBOORU + "?" + urlencode({"page": "dapi", "s": "post", "q": "index", "json": 1, "limit": limit,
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


def _moebooru_posts(site, tag, limit):
    rows = _json(f"{MOEBOORUS[site]}/post.json?" + urlencode({"tags": f"{tag} rating:s", "limit": limit}))
    out = []
    for row in rows if isinstance(rows, list) else []:
        if min(row.get("width") or 0, row.get("height") or 0) < 640:
            continue
        url = row.get("sample_url") or row.get("jpeg_url") or row.get("file_url")
        if url:
            out.append({"url": url, "fuente": site, "id": f"{site}-{row.get('id')}",
                        "etiquetas": str(row.get("tags", "")).split()})
    return out


def _bing(query, limit, only_host=""):
    """Direcciones de imágenes grandes del buscador de imágenes de Bing (búsqueda segura estricta)."""
    params = {"q": query, "first": 0, "count": min(150, limit * 2), "mmasync": 1, "adlt": "strict",
              "qft": "+filterui:imagesize-large"}
    page = html.unescape(_text(f"{BING}?{urlencode(params)}", timeout=10))
    out = []
    for url in dict.fromkeys(MURL.findall(page)):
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


def image_urls(query, tag="", series="", cantidad=40):
    """Direcciones de imágenes del personaje en todas las fuentes extra, intercaladas (para que ninguna domine).

    tag: la etiqueta de booru si se conoce (de Danbooru o de booru_tag); series: la obra, para afinar la web."""
    title = re.sub(r"_\(.*?\)$", "", tag).replace("_", " ") if tag else query
    web_query = " ".join(dict.fromkeys(f"{title} {series.replace('_', ' ')}".split()))[:100]
    per = max(20, cantidad)
    tasks = {"pinterest": lambda: _bing(f"{web_query} pinterest", per, "pinimg.com"),
             "web": lambda: _bing(f"{web_query} anime character", per),
             "web2": lambda: _bing(f"{web_query} official art", per // 2)}
    if tag:
        tasks["safebooru"] = lambda: _safebooru_posts(tag, per * 2)
        for site in MOEBOORUS:
            tasks[site] = lambda site=site: _moebooru_posts(site, tag, per * 2)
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
             "web2": "Web (Bing)", "pinterest": "Pinterest"}
    return ordered, list(dict.fromkeys(names[name] for name in used))


def zip_longest_all(*lists):
    for i in range(max((len(items) for items in lists), default=0)):
        for items in lists:
            if i < len(items):
                yield items[i]
