"""Creador de retratos: pinta retratos nuevos para las fichas elegidas en Personajes, con su prompt y sus LoRA.

Por cada personaje pinta una o varias opciones (cada una con otra pose). Se elige una por personaje, o se deja el
retrato actual; al guardar, el anterior queda en retratos/anteriores."""
import shutil
import threading
import time

from PySide6.QtCore import QObject, QSize, Qt, Signal
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (QButtonGroup, QDialog, QHBoxLayout, QLabel, QMessageBox, QProgressBar, QSpinBox,
                               QToolButton, QVBoxLayout, QWidget)

from puente.comfy import Comfy, EngineError
from puente.retrato_ficha import Pintor
from windows.ui import button, label, row, scroll

LADO = 150


class Avisos(QObject):
    lista = Signal(int, int, bytes)   # personaje, opción, PNG
    fallo = Signal(int, str)
    fin = Signal(str)


class CreadorRetratos(QDialog):
    def __init__(self, parent, entries, library, loras_folder=None, preferido=""):
        super().__init__(parent)
        self.setWindowTitle("Crear retratos")
        self.entries = list(entries)
        self.library = library
        self.pintor = Pintor(Comfy(), loras_folder, preferido)
        self.hilo = None
        self.opciones = {}     # personaje → [PNG]
        self.grupos = []
        self.filas = []
        self.errores = []
        self.avisos = Avisos()
        self.avisos.lista.connect(self.agregar)
        self.avisos.fallo.connect(self.fallo)
        self.avisos.fin.connect(self.terminado)

        layout = QVBoxLayout(self)
        nombres = ", ".join(e["nombre"] for e in self.entries[:4]) + (" y otros" if len(self.entries) > 4 else "")
        layout.addWidget(label(f"Retratos nuevos para {nombres}: cara de cerca, en cuadrado y con el marco de neón, "
                               "pintados con el prompt y las LoRA de cada ficha.", "faint", True))
        self.cantidad = QSpinBox(minimum=1, maximum=4, value=2 if len(self.entries) <= 3 else 1)
        self.cantidad.setSuffix(" por personaje")
        self.cantidad.setToolTip("Cada opción sale con otra pose y otra semilla")
        self.pintar = button("Pintar", "spark", "accent")
        self.pintar.clicked.connect(self.empezar)
        layout.addLayout(row(QLabel("Opciones"), self.cantidad, None, self.pintar))

        cuerpo = QWidget()
        lista = QVBoxLayout(cuerpo)
        lista.setContentsMargins(0, 0, 0, 0)
        for entry in self.entries:
            grupo = QButtonGroup(self)
            grupo.setExclusive(True)
            fila = QHBoxLayout()
            nombre = label(entry["nombre"], "", True)
            nombre.setFixedWidth(150)
            fila.addWidget(nombre)
            actual = self.ficha_retrato(entry)
            boton = self.miniatura(QPixmap(str(actual)) if actual else QPixmap(), "Actual" if actual else "Sin retrato")
            boton.setChecked(True)
            grupo.addButton(boton, -1)
            fila.addWidget(boton)
            fila.addStretch(1)
            lista.addLayout(fila)
            self.grupos.append(grupo)
            self.filas.append(fila)
        lista.addStretch(1)
        layout.addWidget(scroll(cuerpo), 1)

        self.barra = QProgressBar(maximum=1, value=0, textVisible=False)
        self.barra.setFixedHeight(6)
        self.estado = label("Elegí cuántas opciones querés y tocá Pintar.", "faint", True)
        layout.addWidget(self.barra)
        layout.addWidget(self.estado)
        self.cerrar = button("Cerrar", None, "ghost")
        self.cerrar.clicked.connect(self.reject)
        self.guardar = button("Guardar los elegidos", "save", "accent")
        self.guardar.setEnabled(False)
        self.guardar.clicked.connect(self.guardar_elegidos)
        layout.addLayout(row(None, self.cerrar, self.guardar))
        self.resize(760, min(720, 230 + 190 * len(self.entries)))

    def ficha_retrato(self, entry):
        path = self.library.portrait_path(entry)
        return path if path and path.is_file() else None

    def miniatura(self, pixmap, texto):
        boton = QToolButton()
        boton.setCheckable(True)
        boton.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
        boton.setIconSize(QSize(LADO, LADO))
        if not pixmap.isNull():
            boton.setIcon(QIcon(pixmap.scaled(LADO, LADO, Qt.AspectRatioMode.KeepAspectRatio,
                                              Qt.TransformationMode.SmoothTransformation)))
        boton.setText(texto)
        boton.setCursor(Qt.CursorShape.PointingHandCursor)
        boton.setStyleSheet("QToolButton { border: 2px solid transparent; border-radius: 10px; padding: 4px; }"
                            "QToolButton:checked { border-color: #ff48be; }")
        return boton

    # Pintar ----------------------------------------------------------------------
    def empezar(self):
        if self.hilo and self.hilo.is_alive():
            self.pintor.cancelar()
            self.pintar.setEnabled(False)
            self.estado.setText("Cancelando…")
            return
        cantidad = self.cantidad.value()
        self.pintor.cancelado = False
        self.barra.setMaximum(len(self.entries) * cantidad)
        self.barra.setValue(0)
        self.cantidad.setEnabled(False)
        self.pintar.setText("Cancelar")
        self.estado.setText("Preparando el motor…")
        self.hilo = threading.Thread(target=self.trabajo, args=(cantidad,), daemon=True)
        self.hilo.start()

    def trabajo(self, cantidad):
        try:
            self.pintor.preparar()
        except EngineError as error:
            self.avisos.fin.emit(str(error) if "ComfyUI no responde" not in str(error)
                                 else "El motor está apagado: encendelo en la pestaña Motor y volvé a tocar Pintar.")
            return
        for indice, entry in enumerate(self.entries):
            base = len(self.opciones.get(indice, []))
            for opcion in range(cantidad):
                if self.pintor.cancelado:
                    self.avisos.fin.emit("Cancelado.")
                    return
                try:
                    self.avisos.fallo.emit(-1, f"Pintando a {entry['nombre']} ({opcion + 1} de {cantidad})…")
                    self.avisos.lista.emit(indice, base + opcion, self.pintor.pintar(entry, base + opcion))
                except EngineError as error:
                    if self.pintor.cancelado:
                        self.avisos.fin.emit("Cancelado.")
                        return
                    self.avisos.fallo.emit(indice, str(error))
                    break
                except Exception as error:  # noqa: BLE001 — una ficha rara no corta a las demás
                    self.avisos.fallo.emit(indice, f"No se pudo pintar: {error}")
                    break
        self.avisos.fin.emit("")

    def agregar(self, indice, opcion, datos):
        self.opciones.setdefault(indice, []).append(datos)
        pixmap = QPixmap()
        pixmap.loadFromData(datos)
        boton = self.miniatura(pixmap, f"Opción {opcion + 1}")
        grupo = self.grupos[indice]
        grupo.addButton(boton, len(self.opciones[indice]) - 1)
        if len(self.opciones[indice]) == 1:
            boton.setChecked(True)   # la primera queda elegida: con «Guardar» alcanza
        self.filas[indice].insertWidget(self.filas[indice].count() - 1, boton)
        self.barra.setValue(self.barra.value() + 1)
        self.guardar.setEnabled(True)

    def fallo(self, indice, texto):
        if indice < 0:
            self.estado.setText(texto)
            return
        self.barra.setValue(self.barra.value() + self.cantidad.value())
        self.errores = self.errores + [f"{self.entries[indice]['nombre']}: {texto}"]

    def terminado(self, texto):
        self.cantidad.setEnabled(True)
        self.pintar.setEnabled(True)
        self.pintar.setText("Pintar más")
        errores = self.errores
        self.errores = []
        if texto:
            self.estado.setText(texto)
        elif errores:
            self.estado.setText("Listo, con problemas en: " + " · ".join(errores))
        else:
            self.estado.setText("Listo. Elegí el retrato de cada personaje y tocá «Guardar los elegidos».")
        self.barra.setValue(self.barra.maximum())

    # Guardar ---------------------------------------------------------------------
    def guardar_elegidos(self):
        guardados, fallidos = 0, []
        for indice, entry in enumerate(self.entries):
            elegido = self.grupos[indice].checkedId()
            if elegido < 0 or elegido >= len(self.opciones.get(indice, [])):
                continue
            try:
                actual = self.ficha_retrato(entry)
                if actual:
                    anteriores = actual.parent / "anteriores"
                    anteriores.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(actual, anteriores / f"{actual.stem}-{time.strftime('%Y%m%d-%H%M%S')}{actual.suffix}")
                self.library.save_portrait(entry["id"], self.opciones[indice][elegido])
                guardados += 1
            except Exception as error:  # noqa: BLE001
                fallidos.append(f"{entry['nombre']}: {error}")
        if fallidos:
            QMessageBox.warning(self, "Retratos", "No se pudieron guardar:\n" + "\n".join(fallidos))
        if guardados:
            self.accept()
        elif not fallidos:
            self.estado.setText("No elegiste ningún retrato nuevo: quedan los actuales.")

    def reject(self):
        if self.hilo and self.hilo.is_alive():
            self.pintor.cancelar()
        super().reject()
