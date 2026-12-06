"""Acciones sobre una imagen generada, compartidas por Crear y Galería: editar, mover y enviar a la papelera."""
import os
from pathlib import Path
import shutil

from PySide6.QtCore import QFile, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QFileDialog, QMessageBox


def edit_image(parent, path):
    """Abre el editor propio (ajustes, filtros, recorte, tamaño, texto, marco). Devuelve la ruta guardada o None."""
    from windows.editor import open_editor
    return open_editor(parent, path)


def edit_with_windows(path):
    """Abre la imagen con el editor de Windows (verbo «Editar»: Paint o el que el usuario tenga)."""
    if not path:
        return
    try:
        os.startfile(str(path), "edit")
    except (OSError, AttributeError):
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))


def move_image(parent, path):
    """Mueve la imagen a otra carpeta. Devuelve la ruta nueva o None."""
    if not path:
        return None
    path = Path(path)
    folder = QFileDialog.getExistingDirectory(parent, "Mover imagen a…", str(path.parent))
    if not folder or Path(folder).resolve() == path.parent.resolve():
        return None
    target = Path(folder) / path.name
    counter = 2
    while target.exists():
        target = Path(folder) / f"{path.stem} ({counter}){path.suffix}"
        counter += 1
    try:
        shutil.move(str(path), str(target))
    except OSError as error:
        QMessageBox.warning(parent, "Mover imagen", f"No se pudo mover la imagen.\n\n{error}")
        return None
    return target


def trash_image(parent, path):
    """Pregunta y envía la imagen a la papelera. Devuelve True si se borró."""
    if not path:
        return False
    path = Path(path)
    answer = QMessageBox.question(parent, "Enviar a la papelera", f"¿Enviar «{path.name}» a la papelera?",
                                  QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                  QMessageBox.StandardButton.Yes)
    if answer != QMessageBox.StandardButton.Yes:
        return False
    if not QFile.moveToTrash(str(path)):
        QMessageBox.warning(parent, "Papelera", "No se pudo enviar la imagen a la papelera.")
        return False
    return True
