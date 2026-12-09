"""Personajes de una serie: se escribe el anime y se elige de la lista a quién crearle la LoRA."""

import threading
from concurrent.futures import ThreadPoolExecutor

from PySide6.QtCore import QObject, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QAbstractItemView, QDialog, QLineEdit, QListWidget, QListWidgetItem, QVBoxLayout

from windows.ui import button, label, row

LADO = 112


def _sin_foto(nombre):
    """Tarjeta con la inicial para los personajes que no tienen imagen en AniList."""
    foto = QPixmap(LADO, LADO)
    foto.fill(Qt.GlobalColor.transparent)
    pintor = QPainter(foto)
    pintor.setRenderHint(QPainter.RenderHint.Antialiasing)
    pintor.setPen(Qt.PenStyle.NoPen)
    pintor.setBrush(QColor(139, 92, 246, 60))
    pintor.drawRoundedRect(0, 0, LADO, LADO, 14, 14)
    pintor.setPen(QColor(220, 210, 255))
    letra = QFont()
    letra.setPixelSize(LADO // 2)
    letra.setBold(True)
    pintor.setFont(letra)
    pintor.drawText(foto.rect(), Qt.AlignmentFlag.AlignCenter, (nombre.strip()[:1] or "?").upper())
    pintor.end()
    return foto


class _Avisos(QObject):
    lista = Signal(str, object, str)
    foto = Signal(int, bytes)


class SerieDialog(QDialog):
    """Lista de personajes de la obra (AniList), con su foto, rol y apodos. Se eligen uno o varios y van a la
    cola del entrenador automático como «Nombre (Serie)», que no se confunde con otro personaje."""

    def __init__(self, parent, consulta, encolar, usar_nombre):
        super().__init__(parent)
        self.setWindowTitle("Personajes de una serie")
        self.resize(900, 680)
        self.encolar = encolar
        self.usar_nombre = usar_nombre
        self.rows = []
        self.ronda = 0
        self.consulta = (0, "")
        self.avisos = _Avisos(self)
        self.avisos.lista.connect(self.recibir)
        self.avisos.foto.connect(self.poner_foto)
        self.fotos = ThreadPoolExecutor(6)
        self.finished.connect(lambda _: self.fotos.shutdown(wait=False, cancel_futures=True))
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 20, 22, 18)
        layout.setSpacing(10)
        self.campo = QLineEdit(consulta, placeholderText="Nombre del anime o manga (ej.: Re:Zero, Frieren, "
                                                         "Tensei Goblin dakedo Shitsumon Aru?)")
        self.campo.returnPressed.connect(self.buscar)
        buscar = button("Buscar", "search", "accent", "Traer los personajes de esa serie")
        buscar.clicked.connect(self.buscar)
        layout.addLayout(row(self.campo, buscar, grow=0))
        self.estado = label("", "muted", True)
        layout.addWidget(self.estado)
        self.lista = QListWidget()
        self.lista.setViewMode(QListWidget.ViewMode.IconMode)
        self.lista.setIconSize(QSize(LADO, LADO))
        self.lista.setGridSize(QSize(LADO + 44, LADO + 62))
        self.lista.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.lista.setMovement(QListWidget.Movement.Static)
        self.lista.setWordWrap(True)
        self.lista.setUniformItemSizes(True)
        self.lista.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.lista.itemSelectionChanged.connect(self.elegidos_cambiaron)
        self.lista.itemDoubleClicked.connect(lambda item: self.usar(item))
        layout.addWidget(self.lista, 1)
        self.otras = label("", "muted", True)
        self.otras.setTextFormat(Qt.TextFormat.RichText)
        self.otras.linkActivated.connect(lambda titulo: (self.campo.setText(titulo), self.buscar()))
        layout.addWidget(self.otras)
        self.boton_usar = button("Usar el nombre", "edit", None,
                                 "Pone «Nombre (Serie)» en el campo del automático, para elegir antes el retrato o la "
                                 "cantidad de imágenes")
        self.boton_usar.clicked.connect(lambda: self.usar(self.lista.currentItem()))
        self.boton_crear = button("Crear LoRA", "play", "accent", "Poner en la cola a los personajes elegidos")
        self.boton_crear.clicked.connect(self.crear)
        cerrar = button("Cerrar")
        cerrar.clicked.connect(self.reject)
        layout.addWidget(label("Elegí uno o varios (Ctrl o Mayús para sumar). Doble clic: usar el nombre.", "muted"))
        layout.addLayout(row(None, self.boton_usar, self.boton_crear, cerrar))
        self.elegidos_cambiaron()
        if consulta.strip():
            self.buscar()
        else:
            self.campo.setFocus()

    def buscar(self):
        consulta = " ".join(self.campo.text().split())
        if len(consulta) < 2:
            self.campo.setFocus()
            return
        self.ronda += 1
        ronda = self.ronda
        self.lista.clear()
        self.rows = []
        self.otras.setText("")
        self.estado.setText(f"Buscando los personajes de «{consulta}»…")

        def trabajo():
            from puente.fuentes_extra import series_characters
            try:
                self.avisos.lista.emit(consulta, series_characters(consulta), "")
            except (OSError, ValueError) as error:
                self.avisos.lista.emit(consulta, None, f"No se pudo consultar AniList: {error}")
        self.consulta = (ronda, consulta)
        threading.Thread(target=trabajo, daemon=True).start()

    def recibir(self, consulta, data, error):
        if consulta != self.consulta[1]:
            return    # llegó tarde: ya se buscó otra serie
        if error or not data or not data.get("personajes"):
            self.estado.setText(error or f"No encontré la serie «{consulta}». Probá con el título en japonés "
                                         "romanizado o en inglés.")
            return
        from html import escape
        self.rows = data["personajes"]
        titulos = " · ".join(data.get("titulos") or [data["serie"]])
        self.estado.setText(f"{len(self.rows)} personajes de {titulos}. Los principales y los más conocidos "
                            "primero.")
        if data.get("otras"):
            self.otras.setText("¿Otra obra? " + " · ".join(f'<a href="{escape(t, quote=True)}">{escape(t)}</a>'
                                                          for t in data["otras"]))
        vacia = QPixmap(LADO, LADO)
        vacia.fill(Qt.GlobalColor.transparent)
        ronda = self.ronda
        for indice, fila in enumerate(self.rows):
            texto = f"{fila['nombre']}\n{fila['rol']}"
            item = QListWidgetItem(QIcon(vacia if fila["imagen"] else _sin_foto(fila["nombre"])), texto)
            item.setData(Qt.ItemDataRole.UserRole, indice)
            item.setTextAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)
            apodos = f"\nTambién: {', '.join(fila['alias'])}" if fila["alias"] else ""
            item.setToolTip(f"{fila['nombre']} · {fila['rol']} · {fila['favoritos']} favoritos en AniList{apodos}\n"
                            f"Se crea como «{fila['consulta']}»")
            self.lista.addItem(item)
            if fila["imagen"]:
                self.fotos.submit(self.bajar_foto, ronda, indice, fila["imagen"])

    def bajar_foto(self, ronda, indice, url):
        if ronda != self.ronda:
            return
        from puente.fuentes_extra import character_image
        try:
            data = character_image(url)
        except (OSError, ValueError):
            return
        if ronda == self.ronda:
            self.avisos.foto.emit(indice, data)

    def poner_foto(self, indice, data):
        item = self.lista.item(indice)
        foto = QPixmap()
        if item is None or not foto.loadFromData(data):
            return
        lado = min(foto.width(), foto.height())
        foto = foto.copy(0, 0, foto.width(), lado) if foto.height() > foto.width() else foto
        item.setIcon(QIcon(foto.scaled(LADO, LADO, Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                                       Qt.TransformationMode.SmoothTransformation)))

    def elegidos(self):
        return [self.rows[item.data(Qt.ItemDataRole.UserRole)] for item in self.lista.selectedItems()]

    def elegidos_cambiaron(self):
        cuantos = len(self.lista.selectedItems())
        self.boton_crear.setEnabled(cuantos > 0)
        self.boton_crear.setText(f"Crear {cuantos} LoRA" if cuantos > 1 else "Crear LoRA")
        self.boton_usar.setEnabled(cuantos == 1)

    def usar(self, item):
        if item is None:
            return
        self.usar_nombre(self.rows[item.data(Qt.ItemDataRole.UserRole)]["consulta"])
        self.accept()

    def crear(self):
        elegidos = self.elegidos()
        if not elegidos:
            return
        errores = []
        for fila in elegidos:
            try:
                self.encolar(fila["consulta"])
            except ValueError as error:
                errores.append(f"{fila['nombre']}: {error}")
        if errores:
            self.estado.setText(" · ".join(errores))
            return
        self.accept()
