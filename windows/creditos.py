"""Créditos de Kizuna Image Forge: un solo archivo (android/assets/creditos.json) para el programa de PC, la APK y el
setup. En el programa empaquetado viaja como windows/creditos.json."""
import html
import json
import sys
from pathlib import Path


def ruta():
    base = Path(getattr(sys, "_MEIPASS", "")) / "windows" / "creditos.json"
    if getattr(sys, "_MEIPASS", None) and base.is_file():
        return base
    return Path(__file__).resolve().parent.parent / "android" / "assets" / "creditos.json"


def cargar(archivo=None):
    try:
        return json.loads(Path(archivo or ruta()).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"intro": "", "grupos": []}


def como_html(datos=None, acento="#a78bfa", suave="#9a9ab3"):
    datos = datos or cargar()
    partes = [f'<p style="color:{suave}">{html.escape(datos.get("intro", ""))}</p>']
    for grupo in datos.get("grupos", []):
        partes.append(f'<h3 style="margin-top:14px">{html.escape(grupo["titulo"])}</h3>')
        for item in grupo.get("items", []):
            licencia = f' · {html.escape(item["licencia"])}' if item.get("licencia") else ""
            partes.append(
                f'<p style="margin:4px 0"><a href="{html.escape(item["url"])}" style="color:{acento};'
                f'text-decoration:none"><b>{html.escape(item["nombre"])}</b></a> — {html.escape(item["autor"])}'
                f'<span style="color:{suave}">{licencia}<br>{html.escape(item["uso"])}</span></p>')
    return "".join(partes)


def como_texto(datos=None, version=""):
    """Texto plano para el setup (página de créditos y Creditos.txt en la carpeta del programa)."""
    datos = datos or cargar()
    lineas = [f"Kizuna Image Forge {version}".strip() + " — Créditos", "", datos.get("intro", "")]
    for grupo in datos.get("grupos", []):
        lineas += ["", grupo["titulo"].upper()]
        for item in grupo.get("items", []):
            licencia = f" ({item['licencia']})" if item.get("licencia") else ""
            lineas.append(f"• {item['nombre']} — {item['autor']}{licencia}")
            lineas.append(f"    {item['uso']}. {item['url']}")
    return "\n".join(lineas) + "\n"
