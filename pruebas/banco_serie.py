"""Banco del identificador con todos los personajes de una serie (por defecto K-ON!).

A diferencia de banco_identificador.py (personajes sueltos de muchas series), acá todos comparten estilo, uniforme
y a veces la cara (Hirasawa Yui y su hermana Ui): mide si distingue a los de un mismo elenco, de los protagonistas
a los secundarios con pocas imágenes, y en imágenes grupales REALES de Danbooru (no armadas lado a lado).

  1. elige los personajes de la serie (etiquetas relacionadas de Danbooru) y baja imágenes solas de cada uno:
     unas para enseñarle («aprender») y otras para probar, que nunca aprende;
  2. baja imágenes grupales de la serie donde todos los personajes etiquetados son del elenco elegido;
  3. identifica todo como el programa (etiquetadores + galería + combinar, sin búsqueda inversa: las imágenes son
     de Danbooru y iqdb las encontraría de memoria), le enseña las imágenes de «aprender» y vuelve a identificar.

  python pruebas/banco_serie.py [--serie k-on!] [--aprender 8] [--probar 6] [--grupos 40]
  python pruebas/banco_serie.py --solo-informe        (reusa las identificaciones guardadas)

Deja todo en %LOCALAPPDATA%/Anime Studio Nuevo/banco_identificador/serie_<serie>: imágenes, resultados e informe.md.
"""
import argparse
import json
import random
import re
import sys
import time
import urllib.parse
from collections import Counter
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "pruebas"))
import banco_identificador as b  # noqa: E402
from windows import identificar_web as web  # noqa: E402

FUERA = {"comic", "monochrome", "greyscale", "cosplay", "photo_(medium)", "4koma", "multiple_views", "chibi",
         "text_focus", "parody", "crossover", "genderswap", "genderswap_(mtf)", "genderswap_(ftm)", "real_life"}


def utilizable(post):
    etiquetas = set(post.get("tag_string", "").split())
    return (post.get("rating") in ("g", "s") and post.get("large_file_url")
            and post.get("file_ext") in ("jpg", "jpeg", "png", "webp") and not FUERA & etiquetas)


def elenco(serie, minimo):
    """Personajes de la serie: los que salen en al menos «minimo» imágenes de ella (sin cruces con otras obras)."""
    datos = b.danbooru("/related_tag.json", query=serie, category=4, limit=60)
    salida = []
    for item in datos.get("related_tags", []) if isinstance(datos, dict) else []:
        nombre = item["tag"]["name"]
        conteo = b.danbooru("/counts/posts.json", tags=f"{nombre} {serie}")
        juntos = (conteo.get("counts") or {}).get("posts", 0) if isinstance(conteo, dict) else 0
        # de la serie: la mayoría de sus imágenes son de esta obra (Miku o Haruhi aparecen por cruces)
        if juntos >= minimo and juntos >= item["tag"]["post_count"] * 0.4:
            salida.append({"etiqueta": nombre, "posts": juntos})
        time.sleep(0.4)
    return salida


def solas(etiqueta, cuantas, azar):
    """Imágenes de una sola chica (1girl, un solo personaje etiquetado), de varias páginas para variar estilo."""
    buenas, vistas = [], set()
    paginas = list(range(1, 8))
    azar.shuffle(paginas)
    for pagina in paginas:
        if len(buenas) >= cuantas * 2:
            break
        posts = b.danbooru("/posts.json", tags=f"{etiqueta} solo", limit=100, page=pagina)
        if not posts:   # página más allá de las que tiene: las otras al azar pueden tener
            continue
        for p in posts:
            if (utilizable(p) and p["id"] not in vistas and " 1girl " in f" {p['tag_string']} "
                    and p["tag_string_character"].split() == [etiqueta]):
                vistas.add(p["id"])
                buenas.append(p)
        time.sleep(0.4)
    azar.shuffle(buenas)
    return buenas[:cuantas]


def grupales(serie, nombres, cuantas, usadas, azar):
    """Imágenes de 2 a 5 chicas de la serie, todas del elenco elegido y todas etiquetadas."""
    buenas = []
    paginas = list(range(1, 30))
    azar.shuffle(paginas)
    for pagina in paginas:
        if len(buenas) >= cuantas:
            break
        posts = b.danbooru("/posts.json", tags=f"{serie} multiple_girls", limit=100, page=pagina)
        for p in posts:
            personajes = p["tag_string_character"].split()
            chicas = re.search(r"\b([2-5])girls\b", p["tag_string"])
            if (utilizable(p) and p["id"] not in usadas and 2 <= len(personajes) <= 5 and set(personajes) <= nombres
                    and chicas and int(chicas.group(1)) == len(personajes) and "1boy" not in p["tag_string"].split()):
                usadas.add(p["id"])
                buenas.append({"id": p["id"], "url": p["large_file_url"], "verdad": personajes})
        time.sleep(0.4)
    azar.shuffle(buenas)
    return buenas[:cuantas]


def preparar(carpeta, serie, por_aprender, por_probar, cuantos_grupos, minimo, semilla):
    archivo = carpeta / "personajes.json"
    if archivo.is_file():
        return json.loads(archivo.read_text(encoding="utf-8"))
    azar = random.Random(semilla)
    print(f"Elenco de {serie}…", flush=True)
    lista = elenco(serie, minimo)
    usadas = set()
    for p in lista:
        posts = solas(p["etiqueta"], por_aprender + por_probar, azar)
        usadas |= {x["id"] for x in posts}
        probar = min(por_probar, max(0, len(posts) - 1) // 2 + 1) if len(posts) < por_aprender + por_probar \
            else por_probar
        destino = carpeta / "imagenes" / p["etiqueta"]
        p["aprender"], p["probar"] = [], []
        for i, post in enumerate(posts):
            parte = "probar" if i < probar else "aprender"
            ruta = destino / parte / f"{post['id']}.{post['file_ext']}"
            ruta.parent.mkdir(parents=True, exist_ok=True)
            if ruta.is_file() or b.bajar(post["large_file_url"], ruta):
                p[parte].append(str(ruta))
        p["serie"] = serie
        p["carpeta"] = str(destino)
        print(f"  {p['etiqueta']} ({p['posts']}): {len(p['aprender'])} para aprender, {len(p['probar'])} de prueba",
              flush=True)
    lista = [p for p in lista if p["probar"]]
    print("Grupales…", flush=True)
    grupos = grupales(serie, {p["etiqueta"] for p in lista}, cuantos_grupos, usadas, azar)
    for g in grupos:
        ruta = carpeta / "grupos" / f"{g['id']}{Path(urllib.parse.urlparse(g['url']).path).suffix}"
        ruta.parent.mkdir(parents=True, exist_ok=True)
        g["imagen"] = str(ruta) if ruta.is_file() or b.bajar(g["url"], ruta) else ""
    datos = {"serie": serie, "personajes": lista, "grupos": [g for g in grupos if g["imagen"]]}
    archivo.write_text(json.dumps(datos, ensure_ascii=False, indent=1), encoding="utf-8")
    return datos


def nivel(posts):
    return "conocidos" if posts >= 3000 else "medianos" if posts >= 400 else "poco_dibujados"


def evaluar_solas(datos, locales, cache):
    filas = []
    for p in datos["personajes"]:
        for ruta in p["probar"]:
            local = locales.get(ruta) or {}
            if not local.get("ok"):
                filas.append({"nivel": nivel(p["posts"]), "verdad": p["etiqueta"], "dijo": "", "prob": 0,
                              "acierto": False, "entre_3": False, "seguro": False, "imagen": ruta})
                continue
            finales, _, _ = web.combinar(local, {}, cache)
            top = finales[0] if finales else {}
            filas.append({"nivel": nivel(p["posts"]), "imagen": ruta, "verdad": p["etiqueta"],
                          "dijo": top.get("etiqueta", ""), "prob": round(top.get("prob", 0), 3),
                          "fuente": top.get("fuente"), "acierto": b.misma(top.get("etiqueta"), p["etiqueta"]),
                          "entre_3": any(b.misma(c["etiqueta"], p["etiqueta"]) for c in finales[:3]),
                          "seguro": web.es_seguro(finales)})
    return filas


def evaluar_grupos(datos, locales, cache):
    """Por imagen: cuántas figuras encontró y, de cada personaje real, si alguna figura lo nombró primero."""
    filas = []
    for g in datos["grupos"]:
        local = locales.get(g["imagen"]) or {}
        figuras = local.get("figuras") or [] if local.get("ok") else []
        dichos = []
        for figura in figuras:
            finales = b.figura_final(figura, local, cache)
            if finales:
                dichos.append({"etiqueta": finales[0]["etiqueta"], "prob": finales[0]["prob"],
                               "seguro": web.es_seguro(finales)})
        if not figuras and local.get("ok"):   # una sola figura detectada: vale la lista de la imagen entera
            finales, _, _ = web.combinar(local, {}, cache)
            dichos = [{"etiqueta": f["etiqueta"], "prob": f["prob"], "seguro": False} for f in finales[:1]]
        verdad = g["verdad"]
        bien = [d for d in dichos if any(b.misma(d["etiqueta"], v) for v in verdad)]
        filas.append({"imagen": g["imagen"], "verdad": verdad, "personas": len(verdad), "figuras": len(figuras),
                      "dichos": dichos, "encontrados": len({d["etiqueta"] for d in bien}),
                      "falsos": len(dichos) - len(bien),
                      "seguros": sum(d["seguro"] for d in dichos),
                      "seguros_bien": sum(d["seguro"] for d in bien)})
    return filas


def tabla_solas(filas):
    lineas = ["| Nivel | Imágenes | Acierta | Entre los 3 | «Seguro» | Seguro y bien |", "|---|---|---|---|---|---|"]
    for n in ("conocidos", "medianos", "poco_dibujados", "total"):
        grupo = [f for f in filas if n == "total" or f["nivel"] == n]
        if not grupo:
            continue
        seguros = [f for f in grupo if f["seguro"]]
        lineas.append(f"| {n} | {len(grupo)} | {sum(f['acierto'] for f in grupo) * 100 // len(grupo)} % | "
                      f"{sum(f['entre_3'] for f in grupo) * 100 // len(grupo)} % | "
                      f"{len(seguros) * 100 // len(grupo)} % | "
                      f"{(sum(f['acierto'] for f in seguros) * 100 // len(seguros)) if seguros else '-'} % |")
    return "\n".join(lineas)


def tabla_grupos(filas):
    personas = sum(f["personas"] for f in filas) or 1
    dichos = sum(len(f["dichos"]) for f in filas) or 1
    seguros = sum(f["seguros"] for f in filas)
    return "\n".join([
        "| Medida | Valor |", "|---|---|",
        f"| Imágenes grupales reales | {len(filas)} ({personas} personajes) |",
        f"| Cantidad bien contada | {sum(f['figuras'] == f['personas'] for f in filas) * 100 // max(1, len(filas))} % |",
        f"| Personajes reconocidos | {sum(f['encontrados'] for f in filas) * 100 // personas} % |",
        f"| Nombres equivocados (de los dichos) | {sum(f['falsos'] for f in filas) * 100 // dichos} % |",
        f"| «Seguro» y bien | {(sum(f['seguros_bien'] for f in filas) * 100 // seguros) if seguros else '-'} % "
        f"({seguros} seguros) |"])


def confusiones(filas):
    pares = Counter((web.nombre(f["verdad"]), web.nombre(f["dijo"]) if f["dijo"] else "nada")
                    for f in filas if not f["acierto"])
    return [f"- {v} → {d}: {n}" for (v, d), n in pares.most_common()]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--serie", default="k-on!")
    parser.add_argument("--aprender", type=int, default=8)
    parser.add_argument("--probar", type=int, default=6)
    parser.add_argument("--grupos", type=int, default=40)
    parser.add_argument("--minimo", type=int, default=600, help="imágenes de la serie para entrar al elenco")
    parser.add_argument("--semilla", type=int, default=11)
    parser.add_argument("--solo-informe", action="store_true")
    parser.add_argument("--solo-bajar", action="store_true", help="elegir y bajar, sin identificar")
    parser.add_argument("--sin-aprender", action="store_true")
    args = parser.parse_args()
    carpeta = b.CARPETA / ("serie_" + re.sub(r"[^a-z0-9]+", "_", args.serie.lower()).strip("_"))
    carpeta.mkdir(parents=True, exist_ok=True)
    b.CARPETA = carpeta   # aprender() deja ahí su lista de trabajos
    datos = preparar(carpeta, args.serie, args.aprender, args.probar, args.grupos, args.minimo, args.semilla)
    print(f"{len(datos['personajes'])} personajes, "
          f"{sum(len(p['probar']) for p in datos['personajes'])} imágenes de prueba, {len(datos['grupos'])} grupales.",
          flush=True)
    if args.solo_bajar:
        return
    cache = b.HERRAMIENTAS / "identificar_cache.json"
    rutas = [r for p in datos["personajes"] for r in p["probar"]] + [g["imagen"] for g in datos["grupos"]]
    informe = [f"# Banco de {args.serie} ({time.strftime('%d/%m/%Y %H:%M')})", "",
               ", ".join(f"{web.nombre(p['etiqueta'])} ({p['posts']})" for p in datos["personajes"]), ""]
    for etapa in (["antes"] if args.sin_aprender else ["antes", "despues"]):
        guardado = carpeta / f"locales_{etapa}.json"
        if args.solo_informe and guardado.is_file():
            locales = json.loads(guardado.read_text(encoding="utf-8"))
        else:
            if etapa == "despues":
                print("Aprendiendo…", flush=True)
                b.aprender({"serie": datos["personajes"]})
            print(f"Identificando ({etapa})…", flush=True)
            locales = b.identificar_todas(rutas)
            guardado.write_text(json.dumps(locales, ensure_ascii=False), encoding="utf-8")
        solas_ = evaluar_solas(datos, locales, cache)
        grupos_ = evaluar_grupos(datos, locales, cache)
        (carpeta / f"filas_{etapa}.json").write_text(json.dumps({"solas": solas_, "grupos": grupos_},
                                                                ensure_ascii=False, indent=1), encoding="utf-8")
        titulo = "Antes de aprender" if etapa == "antes" else "Después de aprender"
        informe += [f"## {titulo}", "", "Solas:", "", tabla_solas(solas_), "", "Grupales:", "", tabla_grupos(grupos_),
                    "", "Confusiones:", ""] + confusiones(solas_) + ["", "Grupos con fallos:", ""]
        informe += [f"- {Path(f['imagen']).name}: {', '.join(web.nombre(v) for v in f['verdad'])} → "
                    f"{', '.join(web.nombre(d['etiqueta']) + ' ' + str(round(d['prob'] * 100)) + '%' for d in f['dichos']) or 'nada'}"
                    for f in grupos_ if f["encontrados"] < f["personas"] or f["falsos"]] + [""]
        print(f"== {titulo}\n{tabla_solas(solas_)}\n{tabla_grupos(grupos_)}", flush=True)
    (carpeta / "informe.md").write_text("\n".join(informe), encoding="utf-8")
    print("Informe:", carpeta / "informe.md", flush=True)


if __name__ == "__main__":
    main()
