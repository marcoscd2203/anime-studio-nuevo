"""Buscador único del entrenador: los datasets de esta PC y del celular (al instante, sin internet) y, con el mismo
nombre, lo que se hace en internet: crear la LoRA sola, bajar solo las imágenes o ver los personajes de la serie."""
import re
import unicodedata

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QLineEdit, QListWidget, QListWidgetItem, QSpinBox, QVBoxLayout

from windows.sugerencias import NameSuggestions
from windows.ui import button, label, row


def normal(texto):
    texto = unicodedata.normalize("NFD", str(texto or "").lower())
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", " ", texto).strip()


class BuscarDialog(QDialog):
    """`acciones` lleva las funciones de la página: cargar(dataset), crear(nombre, cantidad), imagenes(nombre,
    cantidad) y serie(nombre). El diálogo se cierra al elegir cualquiera."""

    def __init__(self, parent, consulta, datasets, nombres, acciones, cantidad=40):
        super().__init__(parent)
        self.setWindowTitle("Buscar personaje")
        self.resize(620, 560)
        self.datasets = datasets
        self.acciones = acciones
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 20, 22, 18)
        layout.setSpacing(10)
        layout.addWidget(label("Tus datasets de la PC y del celular aparecen al instante, aunque no haya internet. "
                               "Con internet, el mismo nombre sirve para crear la LoRA sola, bajar solo las imágenes "
                               "o ver los personajes de la serie. Sirven los apodos y «Nombre (Serie)».", "muted", True))
        self.campo = QLineEdit(consulta, placeholderText="Personaje, apodo o serie (ej.: Frieren, Emilia-tan, Re:Zero)")
        self.campo.textChanged.connect(self.filtrar)
        self.campo.returnPressed.connect(self.enter)
        self.sugerencias = NameSuggestions(self.campo, nombres)
        layout.addWidget(self.campo)
        self.titulo_local = label("", "muted")
        layout.addWidget(self.titulo_local)
        self.lista = QListWidget()
        self.lista.itemDoubleClicked.connect(self.cargar)
        self.lista.itemActivated.connect(self.cargar)
        layout.addWidget(self.lista, 1)
        self.vacio = label("", "faint", True)
        layout.addWidget(self.vacio)
        self.boton_cargar = button("Usar este dataset", "folder", None, "Lo carga en Imágenes para revisarlo y entrenar")
        self.boton_cargar.clicked.connect(lambda: self.cargar(self.lista.currentItem()))
        self.lista.currentItemChanged.connect(lambda *_: self.boton_cargar.setEnabled(self.lista.currentItem() is not None))
        layout.addLayout(row(None, self.boton_cargar))
        layout.addWidget(label("En internet", "muted"))
        self.cantidad = QSpinBox(minimum=10, maximum=80, value=cantidad, suffix=" imágenes")
        self.cantidad.setToolTip("Cuántas imágenes bajar")
        self.crear = button("Crear la LoRA", "play", "accent",
                            "Busca la ficha oficial, baja las imágenes, entrena y crea la ficha, solo (va a la cola)")
        self.crear.clicked.connect(lambda: self.hacer("crear"))
        self.imagenes = button("Solo las imágenes", "download", None,
                               "Arma un dataset nuevo con imágenes de internet (Danbooru y otras fuentes) para "
                               "revisarlo antes de entrenar")
        self.imagenes.clicked.connect(lambda: self.hacer("imagenes"))
        self.serie = button("Personajes de la serie", "search", None, "Ver la lista de personajes de esa serie")
        self.serie.clicked.connect(lambda: self.hacer("serie"))
        layout.addLayout(row(self.cantidad, self.crear, self.imagenes, self.serie, None))
        cerrar = button("Cerrar")
        cerrar.clicked.connect(self.reject)
        layout.addLayout(row(None, cerrar))
        self.filtrar()
        self.campo.setFocus()

    def consulta(self):
        return " ".join(self.campo.text().split())

    def filtrar(self):
        q = self.consulta()
        palabras = normal(re.sub(r"\(.*", "", q)).split()
        self.lista.clear()
        for d in self.datasets:
            nombre = normal(d["nombre"])
            if all(p in nombre for p in palabras):
                origen = "💻" if d["origen"] == "pc" else "📱"
                item = QListWidgetItem(f"{origen}  {d['nombre']}  ·  {d['imagenes']} imágenes, "
                                       f"{d['descritas']} con descripción")
                item.setData(Qt.ItemDataRole.UserRole, d)
                self.lista.addItem(item)
        hay = self.lista.count()
        self.titulo_local.setText(("En esta PC" if q else "Tus datasets") + (f" ({hay})" if hay else ""))
        self.vacio.setText("" if hay else ("Ningún dataset con ese nombre: buscalo en internet." if q
                                           else "Todavía no hay datasets: buscá un personaje en internet."))
        self.vacio.setVisible(not hay)
        if hay:
            self.lista.setCurrentRow(0)
        self.boton_cargar.setEnabled(hay > 0)
        for b in (self.crear, self.imagenes, self.serie):
            b.setEnabled(len(q) >= 2)

    def enter(self):
        if self.lista.count() and self.lista.currentItem():
            self.cargar(self.lista.currentItem())
        elif len(self.consulta()) >= 2:
            self.hacer("imagenes")

    def cargar(self, item):
        if item is None:
            return
        self.accept()
        self.acciones["cargar"](item.data(Qt.ItemDataRole.UserRole))

    def hacer(self, accion):
        q = self.consulta()
        if len(q) < 2:
            self.campo.setFocus()
            return
        self.accept()
        if accion == "serie":
            self.acciones["serie"](q)
        else:
            self.acciones[accion](q, self.cantidad.value())
