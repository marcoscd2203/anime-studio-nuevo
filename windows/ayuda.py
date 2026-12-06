"""Instructivo dentro del programa: el HTML empaquetado (windows/ayuda) o, desde el código fuente, armado al vuelo."""

import base64
import os
import re
from pathlib import Path

from windows.version import VERSION

AQUI = Path(__file__).resolve().parent
EMPAQUETADO = AQUI / "ayuda" / "Instructivo.html"
RAIZ = AQUI.parent


FALTANTE = ('<div style="border:2px dashed #e3b341;border-radius:10px;padding:18px;margin:8px 0;'
            'color:#e3b341;text-align:center;font-weight:600">Imagen no guardada: {nombre}.jpg'
            '<br><span style="font-weight:400;opacity:.85">{alt}</span></div>')


def armar(fuente, logo, version=VERSION, faltan=None):
    """HTML final: logo embebido y versión puesta (lo usan compilar.py y el modo código fuente).
    Si falta una captura, en su lugar va un recuadro de texto (no encima de nada) y su nombre se suma a «faltan»."""
    html = Path(fuente).read_text(encoding="utf-8")
    datos = "data:image/png;base64," + base64.b64encode(Path(logo).read_bytes()).decode()
    imagenes = Path(fuente).parent / "instructivo_img"
    faltan = [] if faltan is None else faltan

    def etiqueta(m):
        nombre = re.search(r"\{\{IMG:([\w-]+)\}\}", m.group(0)).group(1)
        archivo = imagenes / f"{nombre}.jpg"
        if archivo.is_file():
            crudo = archivo.read_bytes()
            return m.group(0).replace(f"{{{{IMG:{nombre}}}}}",
                                      "data:image/jpeg;base64," + base64.b64encode(crudo).decode())
        faltan.append(f"{nombre}.jpg")
        alt = re.search(r'alt="([^"]*)"', m.group(0))
        return FALTANTE.format(nombre=nombre, alt=alt.group(1) if alt else "")

    html = re.sub(r"<img\b[^>]*\{\{IMG:[\w-]+\}\}[^>]*>", etiqueta, html)
    return html.replace("{{LOGO}}", datos).replace("{{VERSION}}", version)


def ruta():
    if EMPAQUETADO.is_file():
        return EMPAQUETADO
    destino = Path(os.getenv("LOCALAPPDATA") or Path.home()) / "Anime Studio Nuevo" / "Instructivo.html"
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(armar(RAIZ / "instalador" / "instructivo.html",
                             RAIZ / "instalador" / "arte_completo" / "icono_250.png"), encoding="utf-8")
    return destino


def abrir(seccion=""):
    """Abre el instructivo en el navegador predeterminado, opcionalmente en una sección (#entrenar)."""
    from PySide6.QtCore import QUrl
    from PySide6.QtGui import QDesktopServices
    archivo = ruta()
    if seccion:
        # Windows pierde el #ancla al abrir un archivo local: una página puente redirige a la sección.
        destino = QUrl.fromLocalFile(str(archivo))
        destino.setFragment(seccion)
        puente = Path(os.getenv("LOCALAPPDATA") or Path.home()) / "Anime Studio Nuevo" / "instructivo-ir.html"
        puente.parent.mkdir(parents=True, exist_ok=True)
        enlace = destino.toString(QUrl.ComponentFormattingOption.FullyEncoded)
        puente.write_text(f'<!doctype html><meta charset="utf-8"><meta http-equiv="refresh" content="0;url={enlace}">'
                          f'<a href="{enlace}">Instructivo</a>', encoding="utf-8")
        archivo = puente
    return QDesktopServices.openUrl(QUrl.fromLocalFile(str(archivo)))
