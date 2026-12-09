"""La parte de internet del identificador de personajes, que corre a la par del etiquetador local.

- iqdb.org (sin clave) busca la imagen en Danbooru y otros boorus. Si la encuentra casi igual, trae el personaje;
  si solo encuentra parecidas, sus etiquetas sirven de pista (un uniforme propio de una serie, por ejemplo).
- trace.moe (sin clave) reconoce la serie si la imagen es una captura del anime.
- Danbooru (API pública, sin cuenta) confirma o descarta a cada candidato: compara el perfil de rasgos del
  personaje (pelo, ojos, peinado, ropa habitual) con lo que el etiquetador vio en la imagen. Con la serie
  conocida, ordena a todos sus personajes por ese mismo perfil.

Solo usa la biblioteca estándar. Guarda los perfiles en un caché en disco para que la segunda vez sea inmediata.
"""
import json
import math
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

UA = {"User-Agent": "KizunaImageForge"}
DANBOORU = "https://danbooru.donmai.us"
PAUSA = 0.3            # entre pedidos a Danbooru: sin cuenta corta con 429 si se le pide muy rápido
VIGENCIA = 30 * 86400  # un perfil cacheado vale un mes

APARIENCIA = re.compile(
    r"_(hair|eyes)$|^(twintails|ponytail|side_ponytail|low_twintails|braid|.*_braid|hair_rings|hair_bun|double_bun|"
    r"ahoge|animal_ears|rabbit_ears|cat_ears|fox_ears|wolf_ears|horns|hair_ribbon|hairband|hair_ornament|hairclip|"
    r"hair_flower|hair_bow|x_hair_ornament|short_hair|very_long_hair|blunt_bangs|crossed_bangs|swept_bangs|"
    r"multicolored_hair|streaked_hair|two-tone_hair|gradient_hair|colored_tips|glasses|mole.*|.*_tail|halo|"
    r"pointy_ears|dark_skin|heterochromia|sidelocks|hair_intakes|drill_hair|single_hair_bun|eyepatch)$")
ROPA = re.compile(r"uniform|shirt|skirt|bowtie|ribbon|necktie|jacket|vest|socks|thighhighs|pantyhose|boots|gloves|"
                  r"dress|collar|epaulettes|belt|sleeves|hat|cape|coat|sailor|serafuku|kimono|armor|leotard|apron|"
                  r"cuffs|scarf|choker|hood|double-breasted|bodysuit|shorts|blazer")
NEUTRAS = re.compile(r"^(long|short|medium)_hair$|^(1girl|solo|breasts|.*_breasts)$")
COLORES = set("aqua black blonde blue brown green grey orange pink purple red silver white light_brown "
              "light_blue dark_blue light_purple".split())


def nombre(etiqueta):
    limpio = re.sub(r"_\(.*?\)", "", etiqueta).replace("_", " ").strip()
    return " ".join(p[:1].upper() + p[1:] for p in limpio.split()) or etiqueta


def titulo_serie(etiqueta):
    return re.sub(r"_\((series|game|anime|manga)\)$", "", etiqueta).replace("_", " ").strip()


class Danbooru:
    def __init__(self, cache=None):
        self.cache_ruta = Path(cache) if cache else None
        self.cerrojo = threading.Lock()
        self.ultimo = 0.0
        self.pedidos = 0
        self.cache = {}
        if self.cache_ruta and self.cache_ruta.is_file():
            try:
                ahora = time.time()
                self.cache = {k: v for k, v in json.loads(self.cache_ruta.read_text(encoding="utf-8")).items()
                              if ahora - v.get("t", 0) < VIGENCIA}
            except (OSError, ValueError):
                self.cache = {}

    def guardar(self):
        if self.cache_ruta:
            try:
                self.cache_ruta.parent.mkdir(parents=True, exist_ok=True)
                temporal = self.cache_ruta.with_suffix(".tmp")
                temporal.write_text(json.dumps(self.cache, ensure_ascii=False), encoding="utf-8")
                temporal.replace(self.cache_ruta)
            except OSError:
                pass

    def get(self, ruta, **params):
        url = f"{DANBOORU}{ruta}?{urllib.parse.urlencode(params)}"
        for intento in range(4):
            with self.cerrojo:
                espera = self.ultimo + PAUSA - time.monotonic()
                if espera > 0:
                    time.sleep(espera)
                self.ultimo = time.monotonic()
            try:
                self.pedidos += 1
                with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=25) as r:
                    return json.loads(r.read())
            except urllib.error.HTTPError as error:
                if error.code not in (429, 500, 502, 503) or intento == 3:
                    raise
                time.sleep(2 * (intento + 1))
        return None

    def cacheado(self, clave, calcular):
        if clave in self.cache:
            return self.cache[clave]["v"]
        valor = calcular()
        self.cache[clave] = {"t": time.time(), "v": valor}
        return valor

    def relacionadas(self, consulta, categoria, limite):
        datos = self.get("/related_tag.json", query=consulta, category=categoria, limit=limite) or {}
        return datos.get("related_tags") or []

    def etiquetas(self, nombres):
        """{nombre: (categoría, publicaciones)} de hasta 100 etiquetas por pedido."""
        salida, faltan = {}, []
        for n in dict.fromkeys(nombres):
            if f"tag:{n}" in self.cache:
                salida[n] = tuple(self.cache[f"tag:{n}"]["v"])
            else:
                faltan.append(n)
        for i in range(0, len(faltan), 100):
            lote = faltan[i:i + 100]
            for t in self.get("/tags.json", **{"search[name_comma]": ",".join(lote), "only": "name,category,post_count",
                                               "limit": 100}) or []:
                salida[t["name"]] = (t["category"], t["post_count"])
            for n in lote:
                self.cache[f"tag:{n}"] = {"t": time.time(), "v": list(salida.get(n, (-1, 0)))}
        return salida

    def perfil(self, personaje):
        """{etiqueta: frecuencia} de pelo, ojos, peinado y ropa del personaje en sus publicaciones."""
        def calcular():
            return {r["tag"]["name"]: round(r["frequency"], 3) for r in self.relacionadas(personaje, 0, 250)
                    if r["frequency"] >= 0.15 and (APARIENCIA.search(r["tag"]["name"]) or ROPA.search(r["tag"]["name"]))
                    and not NEUTRAS.match(r["tag"]["name"])}
        return self.cacheado(f"perfil:{personaje}", calcular)

    def serie_de(self, personaje):
        def calcular():
            for r in self.relacionadas(personaje, 3, 4):
                if r["frequency"] >= 0.5 and r["tag"]["name"] != "original":
                    return r["tag"]["name"]
            return ""
        return self.cacheado(f"serie:{personaje}", calcular)

    def personajes_de(self, serie):
        def calcular():
            return [r["tag"]["name"] for r in self.relacionadas(serie, 4, 30) if r["tag"]["post_count"] >= 5][:16]
        return self.cacheado(f"personajes:{serie}", calcular)

    def serie_de_pista(self, etiqueta):
        """La serie a la que pertenece una etiqueta muy propia (un uniforme, un arma), si casi siempre va con ella."""
        def calcular():
            for r in self.relacionadas(etiqueta, 3, 3):
                if r["frequency"] >= 0.6 and r["tag"]["name"] != "original":
                    return [r["tag"]["name"], round(r["frequency"], 3)]
            return None
        return self.cacheado(f"pista:{etiqueta}", calcular)

    def serie_por_titulo(self, titulo):
        """La etiqueta de Danbooru de un título de AniList (trace.moe): por nombre exacto o por autocompletado."""
        def calcular():
            base = re.sub(r"[^\w!.:'-]+", "_", titulo.lower()).strip("_")
            for candidato, (categoria, n) in self.etiquetas([base, base + "_(series)"]).items():
                if categoria == 3 and n:
                    return candidato
            for r in self.get("/autocomplete.json", **{"search[query]": base[:40], "search[type]": "tag_query",
                                                       "limit": 5}) or []:
                if r.get("category") == 3:
                    return r.get("value") or r.get("label", "").replace(" ", "_")
            return ""
        return self.cacheado(f"titulo:{titulo}", calcular)

    def etiqueta_de_anilist(self, personaje):
        """La etiqueta de Danbooru de un personaje de AniList («Yachiho Azuma» de «Mato Seihei no Slave» →
        azuma_yachiho): apellido_nombre o nombre_apellido, con la serie entre paréntesis si Danbooru la usa para
        distinguirlo. Si Danbooru no lo tiene, el nombre al estilo Danbooru igual sirve para buscarlo."""
        def calcular():
            nombres = [personaje.get("nombre") or ""] + list(personaje.get("otros") or [])
            formas = []
            for completo in nombres:
                partes = re.sub(r"[^\w' -]+", "", completo.lower()).split()
                if not partes:
                    continue
                formas += ["_".join(reversed(partes)), "_".join(partes)] if len(partes) > 1 else [partes[0]]
            formas = list(dict.fromkeys(formas))
            if not formas:
                return ""
            series = [s for s in dict.fromkeys(self.serie_por_titulo(t) for t in
                                               (personaje.get("serie"), personaje.get("serie_en")) if t) if s]
            pruebas = [f"{f}_({s})" for f in formas[:2] for s in series] + formas
            info = self.etiquetas(pruebas)
            for prueba in pruebas:   # primero la forma con la serie: la etiqueta sola puede ser de otro personaje
                categoria, publicaciones = info.get(prueba, (-1, 0))
                if categoria == 4 and publicaciones:
                    if "_(" in prueba or not series or self.serie_de(prueba) in series:
                        return prueba
            for forma in formas[:2]:
                for r in self.get("/autocomplete.json", **{"search[query]": forma, "search[type]": "tag_query",
                                                           "limit": 6}) or []:
                    valor = r.get("value") or ""
                    if r.get("category") == 4 and (valor == forma or valor.startswith(forma + "_(")) and                             (not series or self.serie_de(valor) in series):
                        return valor
            return formas[0]
        return self.cacheado(f"anilist:{personaje.get('id')}", calcular)


def parecido(perfil, etiquetas):
    """Qué tanto calza el perfil de un personaje con la imagen, de -0,6 a 1. Penaliza que falte un rasgo que el
    personaje casi siempre tiene (color de pelo u ojos) y premia que esté; la ropa pesa la mitad."""
    puntos = norma = 0.0
    for etiqueta, frecuencia in perfil.items():
        peso = 1.0 if APARIENCIA.search(etiqueta) else 0.5
        p = etiquetas.get(etiqueta, 0.0)
        norma += frecuencia * peso
        puntos += frecuencia * peso * p
        if frecuencia >= 0.4:
            puntos -= frecuencia * peso * 0.6 * (1 - p)
    return puntos / norma if norma else 0.0


def color_choca(perfil, etiquetas, parte, minimo=0.6):
    """El color principal de pelo u ojos del personaje no está en la imagen, que muestra otro con claridad."""
    def es_color(e):
        return e.endswith(parte) and e[:-len(parte)] in COLORES
    del_personaje = [e for e, f in perfil.items() if es_color(e) and f >= 0.45]
    visto = max((e for e in etiquetas if es_color(e)), key=lambda e: etiquetas[e], default=None)
    if not del_personaje or not visto or etiquetas[visto] < minimo:
        return False
    return all(etiquetas.get(e, 0) < 0.3 for e in del_personaje) and perfil.get(visto, 0) < 0.2


def de_distancia(distancia, umbral):
    """La distancia CCIP llevada a confianza: muy por debajo del umbral es el mismo personaje sin duda; en el
    umbral, probable; un poco más arriba, apenas un candidato."""
    return max(0.0, min(0.97, 0.97 - (distancia - umbral * 0.62) * 4.5))


def de_parecido(valor):
    """El parecido llevado a 0–1: 0,45 o más ya es un calce claro."""
    return max(0.0, min(1.0, (valor + 0.05) / 0.5))


# Búsquedas de imagen ------------------------------------------------------------------------
def iqdb(datos):
    """[(parecido 0–100, [etiquetas])] de las imágenes más parecidas en iqdb.org."""
    limite = "----KizunaImageForge" + str(int(time.time() * 1000))
    cuerpo = (f"--{limite}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"imagen\"\r\n"
              "Content-Type: application/octet-stream\r\n\r\n").encode() + bytes(datos) + f"\r\n--{limite}--\r\n".encode()
    pedido = urllib.request.Request("https://iqdb.org/", data=cuerpo, headers={
        **UA, "Content-Type": f"multipart/form-data; boundary={limite}"})
    with urllib.request.urlopen(pedido, timeout=60) as r:
        html = r.read().decode("utf-8", "replace")
    salida = []
    for tabla in re.findall(r"<table>(.*?)</table>", html, re.S)[1:]:
        sim = re.search(r"(\d+)% similarity", tabla)
        alt = re.search(r'alt="([^"]*)"', tabla)
        if sim and alt and "Tags:" in alt.group(1):
            etiquetas = [t for t in alt.group(1).split("Tags:", 1)[1].split() if t]
            salida.append((int(sim.group(1)), etiquetas))
    return salida[:8]


def trace_moe(datos):
    """[{titulo, parecido, episodio}] si la imagen es una captura de anime (parecido ≥ 0,85)."""
    pedido = urllib.request.Request("https://api.trace.moe/search?anilistInfo&cutBorders", data=bytes(datos),
                                    headers={**UA, "Content-Type": "application/octet-stream"})
    with urllib.request.urlopen(pedido, timeout=40) as r:
        respuesta = json.loads(r.read().decode("utf-8", "replace"))
    salida = []
    for r in respuesta.get("result") or []:
        info = r.get("anilist") if isinstance(r.get("anilist"), dict) else {}
        titulos = info.get("title") or {}
        titulo = titulos.get("romaji") or titulos.get("english") or titulos.get("native") or ""
        valor = float(r.get("similarity") or 0)
        if titulo and valor >= 0.85 and titulo not in [s["titulo"] for s in salida]:
            salida.append({"titulo": titulo, "parecido": round(valor, 3), "episodio": r.get("episode")})
    return salida[:3]


def buscar_imagen(datos):
    """Lanza iqdb y trace.moe en paralelo; devuelve un futuro con {"iqdb": [...], "anime": [...]}. Se llama antes
    de correr el etiquetador local, para que las dos partes trabajen al mismo tiempo."""
    grupo = ThreadPoolExecutor(max_workers=2)
    tareas = {"iqdb": grupo.submit(iqdb, datos), "anime": grupo.submit(trace_moe, datos)}
    grupo.shutdown(wait=False)

    def juntar(espera=70):
        limite = time.monotonic() + espera
        salida = {}
        for clave, tarea in tareas.items():
            try:
                salida[clave] = tarea.result(timeout=max(1, limite - time.monotonic()))
            except Exception:  # sin internet o el servicio no responde: sigue con lo que haya
                salida[clave] = []
        return salida
    return juntar


# Combinar todo ------------------------------------------------------------------------------
def asignar_figuras(figuras: list, minimo: float = 0.25) -> list:
    """En una imagen de grupo cada figura es un personaje distinto: si dos figuras tienen el mismo primero (pasa
    con hermanas o con el mismo peinado), se lo queda la que está más segura y la otra pasa a su siguiente
    candidato que no esté tomado, si tiene al menos «minimo». Sin un segundo razonable se deja como estaba (puede
    ser el mismo personaje dos veces: cosplay, antes y después)."""
    def clave(personaje):
        return str(personaje.get("etiqueta") or personaje.get("nombre") or "").lower()
    orden = sorted(range(len(figuras)), key=lambda i: -((figuras[i].get("personajes") or [{}])[0].get("prob", 0)))
    tomados = set()
    for i in orden:
        lista = list(figuras[i].get("personajes") or [])
        if not lista:
            continue
        if clave(lista[0]) in tomados:
            libre = next((k for k, p in enumerate(lista[1:], 1)
                          if clave(p) not in tomados and p.get("prob", 0) >= minimo), None)
            if libre is not None:
                lista.insert(0, lista.pop(libre))
                figuras[i]["personajes"] = lista
                figuras[i]["reasignada"] = True
        tomados.add(clave(lista[0]))
    return figuras


def es_seguro(personajes: list) -> bool:
    """Si el primero se puede usar solo (la LoRA va a la cola sin preguntar). Medido con
    pruebas/banco_identificador.py: con un solo etiquetador local de acuerdo, por debajo de 90 % se
    equivocaba 1 de cada 3 veces (personajes nuevos que confunde con otros del mismo pelo); con otra
    fuente que lo confirma (serie, parecido, iqdb, trace.moe) alcanza con 70 %."""
    primero, segundo = (list(personajes) + [{}, {}])[:2]
    if not primero:
        return False
    minimo = 0.9 if primero.get("fuente", "local") == "local" else 0.7
    return primero["prob"] >= minimo and primero["prob"] - segundo.get("prob", 0) >= 0.12


def combinar(local, web, cache=None, avisar=None):
    """Junta lo que vio el etiquetador local con iqdb, trace.moe y Danbooru. Devuelve la lista final de
    candidatos [{etiqueta, nombre, serie, prob, fuente}] (prob = confianza 0–1) y las series encontradas."""
    db = Danbooru(cache)
    etiquetas = dict(local.get("etiquetas") or {})
    personajes = {p["etiqueta"]: p["prob"] for p in local.get("personajes") or []}
    candidatos = {}   # etiqueta → {"local", "iqdb", "serie"} puntajes por fuente
    series = {}       # etiqueta de serie → confianza

    def sumar(diccionario, clave, valor):
        diccionario[clave] = max(valor, diccionario.get(clave, 0))

    for etiqueta, p in personajes.items():
        candidatos.setdefault(etiqueta, {})["local"] = p

    # parecido visual con la galería de retratos (CCIP): reconoce a los que los etiquetadores no conocen
    umbral = local.get("umbral") or 0.178
    for parecido_ in local.get("parecidos") or []:
        confianza = de_distancia(parecido_["distancia"], umbral)
        if confianza < 0.15:
            continue
        try:
            etiqueta = parecido_.get("etiqueta") or db.etiqueta_de_anilist(parecido_)
            serie = parecido_.get("serie", "") if parecido_.get("etiqueta") else                 db.serie_por_titulo(parecido_["serie"]) if parecido_.get("serie") else ""
        except (OSError, ValueError):
            etiqueta = serie = ""
        if not etiqueta:
            continue
        sumar(candidatos.setdefault(etiqueta, {}), "parecido", confianza)
        candidatos[etiqueta].setdefault("anilist", parecido_)
        if parecido_.get("etiqueta"):   # retrato aprendido de un dataset: la distancia más chica
            previa = candidatos[etiqueta].get("aprendido", 9)
            candidatos[etiqueta]["aprendido"] = min(previa, parecido_["distancia"])
        if serie and confianza >= 0.5:
            sumar(series, serie, confianza * 0.8)
    for etiqueta, p in (local.get("series_prob") or {}).items():
        if p >= 0.6 and etiqueta != "original":
            sumar(series, etiqueta, p * 0.8)   # el etiquetador local a veces nombra una serie parecida

    # iqdb: personajes y series de las imágenes parecidas; de las flojas, etiquetas raras como pista
    coincidencias = [(s, t) for s, t in web.get("iqdb") or [] if s >= 45]
    pistas = {}
    if coincidencias:
        info = db.etiquetas([t for _, ts in coincidencias for t in ts])
        for similitud, lista in coincidencias:
            for etiqueta in lista:
                categoria, publicaciones = info.get(etiqueta, (-1, 0))
                if categoria == 4 and similitud >= 80:
                    sumar(candidatos.setdefault(etiqueta, {}), "iqdb", similitud / 100)
                elif categoria == 3 and etiqueta != "original":
                    sumar(series, etiqueta, (similitud / 100) ** 2 if similitud >= 80 else similitud / 250)
                elif categoria == 0 and 30 <= publicaciones <= 30000:
                    sumar(pistas, etiqueta, similitud / 100 * (1 - math.log10(publicaciones) / 6))
    for anime in web.get("anime") or []:
        try:
            serie = db.serie_por_titulo(anime["titulo"])
        except (OSError, ValueError):
            serie = ""
        if serie:
            sumar(series, serie, anime["parecido"])

    # pistas propias de una serie, también de las etiquetas locales poco comunes
    raras = [e for e, p in etiquetas.items() if p >= 0.5 and (APARIENCIA.search(e) is None) and ROPA.search(e)]
    if raras:
        info = db.etiquetas(raras)
        for e in raras:
            n = info.get(e, (-1, 0))[1]
            if 30 <= n <= 8000:
                sumar(pistas, e, etiquetas[e] * (1 - math.log10(n) / 6))
    for pista, peso in sorted(pistas.items(), key=lambda kv: -kv[1])[:5]:
        try:
            hallada = db.serie_de_pista(pista)
        except (OSError, ValueError):
            hallada = None
        if hallada:
            sumar(series, hallada[0], min(0.9, hallada[1] * (0.6 + peso)))

    evaluados = {}

    def evaluar(etiqueta):
        if etiqueta in evaluados:
            return
        fuentes = candidatos[etiqueta]
        try:
            perfil = db.perfil(etiqueta)
        except (OSError, ValueError):
            perfil = None
        if perfil:
            valor = parecido(perfil, etiquetas)
            calce = de_parecido(valor)
            if color_choca(perfil, etiquetas, "_hair"):
                calce *= 0.35
            if color_choca(perfil, etiquetas, "_eyes", 0.7):
                calce *= 0.7
        else:
            valor, calce = None, 0.5
        confianza = max(fuentes.get("local", 0) * (0.35 + 0.65 * calce),
                        fuentes.get("iqdb", 0) * (0.7 + 0.3 * calce),
                        fuentes.get("serie", 0) * calce * 0.85)
        visual = fuentes.get("parecido", 0)
        if visual:   # el parecido es visual: los rasgos de Danbooru solo lo corrigen un poco
            visual *= 0.85 + 0.15 * calce if perfil else 1.0
            # si los etiquetadores reconocen con fuerza a otro, el parecido es de alguien que no está en la galería
            # salvo un retrato aprendido casi idéntico: ahí el etiquetador confunde a uno nuevo con uno conocido
            freno = 0.8 if fuentes.get("aprendido", 9) >= 0.08 else 0.8 * max(0.0, fuentes["aprendido"] - 0.03) / 0.05
            visual *= 1 - freno * max([p for e, p in personajes.items() if e != etiqueta], default=0)
            confianza = 1 - (1 - confianza) * (1 - visual)
        origen = [f for f in ("local", "iqdb", "parecido", "serie") if fuentes.get(f)]
        evaluados[etiqueta] = {"etiqueta": etiqueta, "nombre": nombre(etiqueta),
                               "parecido": None if valor is None else round(valor, 3),
                               "prob": round(confianza, 3), "fuente": "+".join(origen)}

    # primero lo que vieron el etiquetador local e iqdb: Danbooru confirma o descarta con el perfil de rasgos
    for etiqueta in list(candidatos):
        evaluar(etiqueta)
    mejor = max((c["prob"] for c in evaluados.values()), default=0)

    # si nadie quedó confirmado, todos los personajes de la serie encontrada entran como candidatos
    if mejor < 0.85:
        for serie, confianza in sorted(series.items(), key=lambda kv: -kv[1])[:2]:
            if confianza < 0.3 or confianza * 0.85 < mejor * 0.8:
                continue
            if avisar:
                avisar(f"Buscando entre los personajes de {titulo_serie(serie)}…")
            try:
                for personaje in db.personajes_de(serie):
                    sumar(candidatos.setdefault(personaje, {}), "serie", confianza)
                    evaluados.pop(personaje, None)
                    evaluar(personaje)
            except (OSError, ValueError):
                pass
    finales = list(evaluados.values())
    finales.sort(key=lambda c: -c["prob"])
    finales = [c for c in finales if c["prob"] >= 0.12][:6]
    for c in finales[:3]:
        try:
            c["serie"] = titulo_serie(db.serie_de(c["etiqueta"]))
        except (OSError, ValueError):
            c["serie"] = ""
        c["serie"] = c["serie"] or (candidatos[c["etiqueta"]].get("anilist") or {}).get("serie", "")
    for c in finales[3:]:
        c["serie"] = ""
    db.guardar()
    return finales, [titulo_serie(s) for s, v in sorted(series.items(), key=lambda kv: -kv[1]) if v >= 0.3][:3], db.pedidos
