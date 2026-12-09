"""Banco de pruebas del identificador de personajes: lo que dice contra el nombre y la serie reales.

Elige personajes femeninos de Danbooru en tres niveles de fama (muy conocidos, medianos y poco dibujados), baja
imágenes reales de cada uno (las etiquetas de Danbooru son la verdad: personaje y serie), y:
  1. identifica las imágenes de prueba como lo hace el programa (etiquetadores + galería de parecidos + combinar,
     sin la búsqueda inversa: las imágenes son de Danbooru y iqdb las encontraría de memoria);
  2. le enseña al identificador otras imágenes de los mismos personajes (galería «aprendidos» de galeria_ccip);
  3. vuelve a identificar las de prueba (que no aprendió) y compara.

  python pruebas/banco_identificador.py [--por-nivel 20] [--sin-aprender] [--solo-informe]
  python pruebas/banco_identificador.py --grupos [--cantidad 30]

--grupos arma imágenes con 2 y 3 personajes lado a lado (de las de prueba, que no aprendió) y mide si reconoce a
cada uno en su lugar, como cuando se le da una imagen grupal: informe_grupos.md.

Deja todo en %LOCALAPPDATA%/Anime Studio Nuevo/banco_identificador: imágenes, resultados y informe.md.
"""
import argparse
import json
import os
import random
import re
import subprocess
import sys
import time
import unicodedata
import urllib.parse
import urllib.request
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
from windows import identificar_web as web  # noqa: E402

DATOS = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "Anime Studio Nuevo"
HERRAMIENTAS = DATOS / "herramientas"
CARPETA = DATOS / "banco_identificador"
PYTHON = RAIZ.parent.parent.parent / "motor/ComfyUI_windows_portable/python_embeded/python.exe" \
    if ".claude" in RAIZ.parts else RAIZ / "motor/ComfyUI_windows_portable/python_embeded/python.exe"
NIVELES = {"conocidos": "3000..", "medianos": "400..2999", "poco_dibujados": "30..399"}
APRENDER, PROBAR = 3, 2
UA = {"User-Agent": "KizunaImageForge-banco"}



def misma(a, b):
    """Misma etiqueta o alias con las mismas palabras («female_alear_(fire_emblem)» = «alear_(female)_(fire_emblem)»)."""
    palabras = lambda e: sorted(re.findall(r"[a-z0-9]+", str(e or "").lower()))
    return bool(a) and (a == b or palabras(a) == palabras(b))

def danbooru(ruta, **parametros):
    url = "https://danbooru.donmai.us" + ruta + "?" + urllib.parse.urlencode(parametros)
    for intento in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=40) as r:
                return json.load(r)
        except (OSError, ValueError):
            time.sleep(3 * (intento + 1))
    return []


def bajar(url, destino):
    for intento in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
                destino.write_bytes(r.read())
                return True
        except OSError:
            time.sleep(2 * (intento + 1))
    return False


def normal(texto):
    texto = unicodedata.normalize("NFKD", str(texto or "").lower())
    return " ".join("".join(c if c.isalnum() else " " for c in texto if not unicodedata.combining(c)).split())


def elegir(por_nivel, semilla):
    """Personajes femeninos con imágenes solas: {nivel: [{etiqueta, serie, posts:[...]}]}."""
    azar = random.Random(semilla)
    elegidos = {}
    for nivel, rango in NIVELES.items():
        lista, paginas = [], list(range(1, 15))
        azar.shuffle(paginas)
        for pagina in paginas:
            if len(lista) >= por_nivel:
                break
            etiquetas = danbooru("/tags.json", **{"search[category]": 4, "search[post_count]": rango,
                                                  "search[order]": "count", "limit": 40, "page": pagina})
            azar.shuffle(etiquetas)
            for etiqueta in etiquetas:
                if len(lista) >= por_nivel:
                    break
                nombre = etiqueta["name"]
                posts = danbooru("/posts.json", tags=f"{nombre} solo", limit=40)
                buenos = [p for p in posts if p.get("rating") in ("g", "s") and " 1girl " in f" {p['tag_string']} "
                          and not {"comic", "monochrome", "greyscale", "cosplay", "photo_(medium)"}
                          & set(p["tag_string"].split()) and p.get("large_file_url")
                          and p.get("file_ext") in ("jpg", "jpeg", "png", "webp")
                          and len(p["tag_string_character"].split()) == 1]
                if len(buenos) < APRENDER + PROBAR:
                    continue
                azar.shuffle(buenos)
                serie = (buenos[0]["tag_string_copyright"].split() or [""])[0]
                lista.append({"etiqueta": nombre, "serie": serie, "posts": etiqueta["post_count"],
                              "imagenes": [p["large_file_url"] for p in buenos[:APRENDER + PROBAR]]})
                print(f"  {nivel}: {nombre} ({serie}, {etiqueta['post_count']})", flush=True)
                time.sleep(0.5)
        elegidos[nivel] = lista
    return elegidos


def preparar(elegidos):
    for nivel, lista in elegidos.items():
        for p in lista:
            carpeta = CARPETA / "imagenes" / p["etiqueta"].replace("/", "_").replace(":", "_")
            (carpeta / "aprender").mkdir(parents=True, exist_ok=True)
            (carpeta / "probar").mkdir(parents=True, exist_ok=True)
            p["aprender"], p["probar"] = [], []
            for i, url in enumerate(p["imagenes"]):
                parte = "aprender" if i < APRENDER else "probar"
                destino = carpeta / parte / f"{i}{Path(urllib.parse.urlparse(url).path).suffix}"
                if destino.is_file() or bajar(url, destino):
                    p[parte].append(str(destino))
            p["carpeta"] = str(carpeta)


def identificar_todas(rutas):
    """Corre identificar_imagen.py una sola vez para todas: {ruta: resultado local}."""
    salida = {}
    for i in range(0, len(rutas), 40):   # la línea de comandos de Windows tiene límite
        orden = [str(PYTHON), "-s", "-X", "utf8", "-u", str(RAIZ / "entrenador" / "identificar_imagen.py"),
                 "--herramientas", str(HERRAMIENTAS)]
        for ruta in rutas[i:i + 40]:
            orden += ["--imagen", ruta]
        env = {k: v for k, v in os.environ.items() if k not in ("PYTHONHOME", "PYTHONPATH")}
        proceso = subprocess.run(orden, capture_output=True, text=True, encoding="utf-8", errors="replace", env=env,
                                 creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        for linea in proceso.stdout.splitlines():
            if linea.startswith("RESULTADO "):
                datos = json.loads(linea[10:])
                if datos.get("imagen"):
                    salida[datos["imagen"]] = datos
        print(f"  identificadas {min(i + 40, len(rutas))}/{len(rutas)}", flush=True)
    return salida


def evaluar(elegidos, locales, cache):
    filas = []
    for nivel, lista in elegidos.items():
        for p in lista:
            for ruta in p["probar"]:
                local = locales.get(ruta) or {}
                if not local.get("ok"):
                    filas.append({"nivel": nivel, "verdad": p["etiqueta"], "serie_real": p["serie"], "error": True})
                    continue
                finales, series, _ = web.combinar(local, {}, cache)
                top = finales[0] if finales else {}
                seguro = web.es_seguro(finales)
                serie_dicha = normal(top.get("serie") or (series[0] if series else ""))
                filas.append({
                    "nivel": nivel, "imagen": ruta, "verdad": p["etiqueta"], "serie_real": p["serie"],
                    "dijo": top.get("etiqueta", ""), "prob": round(top.get("prob", 0), 3), "fuente": top.get("fuente"),
                    "acierto": misma(top.get("etiqueta"), p["etiqueta"]),
                    "entre_3": any(misma(c["etiqueta"], p["etiqueta"]) for c in finales[:3]),
                    "serie_ok": bool(serie_dicha) and (serie_dicha in normal(p["serie"]) or
                                                       normal(p["serie"]) in serie_dicha),
                    "seguro": seguro})
    return filas


def resumen(filas):
    lineas = ["| Nivel | Imágenes | Acierta | Entre los 3 | Serie | «Seguro» | Seguro y bien |",
              "|---|---|---|---|---|---|---|"]
    for nivel in list(NIVELES) + ["total"]:
        grupo = [f for f in filas if nivel == "total" or f["nivel"] == nivel]
        if not grupo:
            continue
        n = len(grupo)
        seguros = [f for f in grupo if f.get("seguro")]
        lineas.append(f"| {nivel} | {n} | {sum(f.get('acierto', False) for f in grupo) * 100 // n} % | "
                      f"{sum(f.get('entre_3', False) for f in grupo) * 100 // n} % | "
                      f"{sum(f.get('serie_ok', False) for f in grupo) * 100 // n} % | "
                      f"{len(seguros) * 100 // n} % | "
                      f"{(sum(f['acierto'] for f in seguros) * 100 // len(seguros)) if seguros else '-'} % |")
    return "\n".join(lineas)


def aprender(elegidos):
    trabajos = [{"carpeta": str(Path(p["carpeta"]) / "aprender"), "etiqueta": p["etiqueta"],
                 "nombre": web.nombre(p["etiqueta"]), "serie": p["serie"]}
                for lista in elegidos.values() for p in lista if p.get("aprender")]
    archivo = CARPETA / "aprender.json"
    archivo.write_text(json.dumps(trabajos, ensure_ascii=False), encoding="utf-8")
    codigo = ("import sys, json; from pathlib import Path; sys.path.insert(0, sys.argv[1]);"
              "import video_dataset as vd, galeria_ccip as g; vd.preparar_librerias(Path(sys.argv[2]) / 'lib');"
              "from PIL import Image; c = g.carpeta_de(sys.argv[2]); m = g.Ccip(c, liviano=True);"
              "[g.aprender(c, m, t['etiqueta'], t['nombre'], t['serie'],"
              " [Image.open(a).convert('RGB') for a in sorted(Path(t['carpeta']).iterdir())])"
              " for t in json.loads(Path(sys.argv[3]).read_text(encoding='utf-8'))]; print('listo')")
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONHOME", "PYTHONPATH")}
    proceso = subprocess.run([str(PYTHON), "-s", "-X", "utf8", "-c", codigo, str(RAIZ / "entrenador"),
                              str(HERRAMIENTAS), str(archivo)], capture_output=True, text=True, env=env,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    print("  aprendido:", (proceso.stdout.strip() or proceso.stderr.strip()[-300:]), flush=True)


def figura_final(figura, local, cache):
    """Lo mismo que hace el servidor con cada figura: combinar con la serie y el umbral de la imagen entera."""
    figura = dict(figura, umbral=local.get("umbral"), series_prob=local.get("series_prob") or {})
    finales, _, _ = web.combinar(figura, {}, cache)
    return finales


def armar_grupos(elegidos, cantidad, semilla):
    """Imágenes grupales: 2 o 3 personajes distintos, cada uno recortado en vertical y a la misma altura."""
    from PIL import Image
    azar = random.Random(semilla)
    fuentes = [(p["etiqueta"], ruta) for lista in elegidos.values() for p in lista for ruta in p["probar"][:1]]
    carpeta = CARPETA / "grupos"
    carpeta.mkdir(parents=True, exist_ok=True)
    grupos = []
    for i in range(cantidad):
        k = 2 if i % 2 == 0 else 3
        elegidas = azar.sample(fuentes, k)
        paneles = []
        for _, ruta in elegidas:
            imagen = Image.open(ruta).convert("RGB")
            w, h = imagen.size
            if w > h * 0.75:   # a lo retrato, centrado: así quedan uno al lado del otro como en una ilustración
                ancho = int(h * 0.75)
                imagen = imagen.crop(((w - ancho) // 2, 0, (w - ancho) // 2 + ancho, h))
            paneles.append(imagen.resize((max(1, int(imagen.width * 768 / imagen.height)), 768)))
        lienzo = Image.new("RGB", (sum(x.width for x in paneles), 768), "white")
        x, bordes = 0, []
        for panel in paneles:
            lienzo.paste(panel, (x, 0))
            bordes.append((x / lienzo.width, (x + panel.width) / lienzo.width))
            x += panel.width
        destino = carpeta / f"grupo_{i:02d}.jpg"
        lienzo.save(destino, quality=92)
        grupos.append({"imagen": str(destino), "verdad": [e for e, _ in elegidas], "solas": [r for _, r in elegidas],
                       "bordes": bordes})
    return grupos


def banco_grupos(elegidos, cantidad, semilla):
    cache = HERRAMIENTAS / "identificar_cache.json"
    grupos = armar_grupos(elegidos, cantidad, semilla)
    print(f"Identificando {len(grupos)} imágenes grupales…", flush=True)
    locales = identificar_todas([g["imagen"] for g in grupos])
    solas = identificar_todas(sorted({r for g in grupos for r in g["solas"]}))
    filas = []
    for g in grupos:
        local = locales.get(g["imagen"]) or {}
        figuras = local.get("figuras") or []
        for j, (verdad, (x0, x1)) in enumerate(zip(g["verdad"], g["bordes"])):
            centro = [f for f in figuras if x0 <= (f["caja"][0] + f["caja"][2]) / 2 <= x1]
            finales = figura_final(centro[0], local, cache) if centro else []
            sola = solas.get(g["solas"][j]) or {}
            finales_sola = web.combinar(sola, {}, cache)[0] if sola.get("ok") else []
            filas.append({"grupo": Path(g["imagen"]).name, "personas": len(g["verdad"]), "detectadas": len(figuras),
                          "verdad": verdad, "encontrada": bool(centro),
                          "dijo": finales[0]["etiqueta"] if finales else "",
                          "prob": round(finales[0]["prob"], 3) if finales else 0,
                          "acierto": bool(finales) and misma(finales[0]["etiqueta"], verdad),
                          "seguro": web.es_seguro(finales) if finales else False,
                          "acierto_sola": bool(finales_sola) and misma(finales_sola[0]["etiqueta"], verdad),
                          "en_global": any(misma(c.get("etiqueta"), verdad) for c in (local.get("personajes") or [])[:5])})
    (CARPETA / "filas_grupos.json").write_text(json.dumps(filas, ensure_ascii=False, indent=1), encoding="utf-8")
    n = len(filas) or 1
    imagenes = {f["grupo"]: f for f in filas}
    bien_contadas = sum(1 for f in imagenes.values() if f["detectadas"] == f["personas"])
    seguros = [f for f in filas if f["seguro"]]
    tabla = ["| Medida | Valor |", "|---|---|",
             f"| Imágenes grupales | {len(imagenes)} ({len(filas)} personajes) |",
             f"| Cantidad de personajes bien contada | {bien_contadas * 100 // max(1, len(imagenes))} % |",
             f"| Personaje encontrado en su lugar | {sum(f['encontrada'] for f in filas) * 100 // n} % |",
             f"| Acierta en el grupo | {sum(f['acierto'] for f in filas) * 100 // n} % |",
             f"| Acierta la misma imagen sola | {sum(f['acierto_sola'] for f in filas) * 100 // n} % |",
             f"| Está entre los 5 de la imagen entera | {sum(f['en_global'] for f in filas) * 100 // n} % |",
             f"| «Seguro» en el grupo | {len(seguros) * 100 // n} % |",
             f"| Seguro y bien | {(sum(f['acierto'] for f in seguros) * 100 // len(seguros)) if seguros else '-'} % |"]
    fallos = [f"- {f['grupo']}: **{f['verdad']}** → {f['dijo'] or ('sin figura' if not f['encontrada'] else 'nada')} "
              f"{round(f['prob'] * 100)} %{' (sola acierta)' if f['acierto_sola'] else ''}"
              for f in filas if not f["acierto"]]
    informe = [f"# Banco del identificador: imágenes grupales ({time.strftime('%d/%m/%Y %H:%M')})", ""] + tabla + \
              ["", "Fallos:", ""] + fallos
    (CARPETA / "informe_grupos.md").write_text("\n".join(informe), encoding="utf-8")
    print("\n".join(tabla), flush=True)
    print("Informe:", CARPETA / "informe_grupos.md", flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--por-nivel", type=int, default=20)
    parser.add_argument("--semilla", type=int, default=7)
    parser.add_argument("--sin-aprender", action="store_true")
    parser.add_argument("--solo-informe", action="store_true", help="reusar las identificaciones guardadas")
    parser.add_argument("--grupos", action="store_true", help="probar con imágenes de 2 y 3 personajes")
    parser.add_argument("--cantidad", type=int, default=30, help="imágenes grupales a armar")
    args = parser.parse_args()
    CARPETA.mkdir(parents=True, exist_ok=True)
    archivo = CARPETA / "personajes.json"
    if archivo.is_file():
        elegidos = json.loads(archivo.read_text(encoding="utf-8"))
    else:
        print("Eligiendo personajes…", flush=True)
        elegidos = elegir(args.por_nivel, args.semilla)
        print("Bajando imágenes…", flush=True)
        preparar(elegidos)
        archivo.write_text(json.dumps(elegidos, ensure_ascii=False, indent=1), encoding="utf-8")
    if args.grupos:
        banco_grupos(elegidos, args.cantidad, args.semilla)
        return
    cache = HERRAMIENTAS / "identificar_cache.json"
    rutas = [r for lista in elegidos.values() for p in lista for r in p["probar"]]
    informe = [f"# Banco del identificador ({time.strftime('%d/%m/%Y %H:%M')})", "",
               f"{sum(len(v) for v in elegidos.values())} personajes, {len(rutas)} imágenes de prueba.", ""]
    for etapa in (["antes"] if args.sin_aprender else ["antes", "despues"]):
        guardado = CARPETA / f"locales_{etapa}.json"
        if args.solo_informe and guardado.is_file():
            locales = json.loads(guardado.read_text(encoding="utf-8"))
        else:
            if etapa == "despues":
                print("Aprendiendo…", flush=True)
                aprender(elegidos)
            print(f"Identificando ({etapa})…", flush=True)
            locales = identificar_todas(rutas)
            guardado.write_text(json.dumps(locales, ensure_ascii=False), encoding="utf-8")
        filas = evaluar(elegidos, locales, cache)
        (CARPETA / f"filas_{etapa}.json").write_text(json.dumps(filas, ensure_ascii=False, indent=1), encoding="utf-8")
        informe += [f"## {'Antes de aprender' if etapa == 'antes' else 'Después de aprender'}", "", resumen(filas), ""]
        errores = [f for f in filas if not f.get("acierto")]
        informe += ["Fallos:", ""] + [f"- {f['nivel']}: **{f['verdad']}** ({f['serie_real']}) → "
                                     f"{f.get('dijo') or 'nada'} {round((f.get('prob') or 0) * 100)} % "
                                     f"[{f.get('fuente') or '-'}]" for f in errores] + [""]
        print(resumen(filas), flush=True)
    (CARPETA / "informe.md").write_text("\n".join(informe), encoding="utf-8")
    print("Informe:", CARPETA / "informe.md", flush=True)


if __name__ == "__main__":
    main()
