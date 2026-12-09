"""Buscador único del entrenador: los datasets de esta PC y del celular (al instante, sin internet) y, con el mismo
nombre, lo que se hace en internet: crear la LoRA sola, bajar solo las imágenes o ver los personajes de la serie."""
import re
import unicodedata

from pathlib import Path

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, Qt
from PySide6.QtGui import QImage, QKeySequence, QPixmap, QShortcut
from PySide6.QtWidgets import (QApplication, QCheckBox, QDialog, QFileDialog, QLabel, QLineEdit, QListWidget, QListWidgetItem,
                               QSpinBox, QVBoxLayout)

from windows.sugerencias import NameSuggestions
from windows.ui import button, label, row


def normal(texto):
    texto = unicodedata.normalize("NFD", str(texto or "").lower())
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", " ", texto).strip()


class BuscarDialog(QDialog):
    """`acciones` lleva las funciones de la página: cargar(dataset), crear(nombre, cantidad), imagenes(nombre,
    cantidad), serie(nombre) e identificar(bytes, listo(ok, datos)). El diálogo se cierra al elegir cualquiera,
    salvo identificar: ese completa el nombre con el personaje de la imagen."""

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
        self.desde_imagen = button("Desde una imagen…", "image", None,
                                   "Elegí, arrastrá o pegá (Ctrl+V) la imagen de un personaje: se identifica en esta PC "
                                   "y en internet a la vez, y su nombre queda listo para crear la LoRA")
        self.desde_imagen.clicked.connect(self.elegir_imagen)
        self.desde_imagen.setVisible("identificar" in acciones)
        layout.addLayout(row(self.campo, self.desde_imagen))
        self.setAcceptDrops("identificar" in acciones)
        QShortcut(QKeySequence.StandardKey.Paste, self, self.pegar_imagen)
        self.vista = QLabel()
        self.vista.setFixedSize(72, 72)
        self.vista.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.vista.setVisible(False)
        self.estado_imagen = label("", "muted", True)
        self.candidatos = QListWidget()
        self.candidatos.setMaximumHeight(110)
        self.candidatos.itemClicked.connect(self.usar_candidato)
        self.candidatos.itemActivated.connect(self.usar_candidato)
        identificado = QVBoxLayout()
        identificado.setSpacing(4)
        identificado.addWidget(self.estado_imagen)
        identificado.addWidget(self.candidatos)
        self.auto = QCheckBox("Si lo reconoce con seguridad, crear la LoRA sola")
        self.auto.setToolTip("Con la imagen identificada sin dudas, la LoRA va directo a la cola, sin tocar nada más. "
                             "Si hay dudas, muestra los candidatos para que elijas.")
        self.auto.setChecked(True)
        self.auto.setVisible("identificar" in acciones)
        identificado.addWidget(self.auto)
        layout.addLayout(row(self.vista, identificado))
        self.estado_imagen.setVisible(False)
        self.candidatos.setVisible(False)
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

    # Identificar por imagen -------------------------------------------------------------------
    def elegir_imagen(self):
        ruta, _ = QFileDialog.getOpenFileName(self, "Imagen del personaje", "",
                                              "Imágenes (*.png *.jpg *.jpeg *.webp *.bmp *.gif)")
        if ruta:
            self.identificar_archivo(ruta)

    def identificar_archivo(self, ruta):
        try:
            datos = Path(ruta).read_bytes()
        except OSError as error:
            self.mostrar_estado(f"No se pudo abrir la imagen: {error}")
            return
        self.identificar(datos, QPixmap(ruta))

    def pegar_imagen(self):
        imagen = QApplication.clipboard().image()
        if imagen.isNull() or "identificar" not in self.acciones:
            self.campo.paste()
            return
        self.identificar_qimage(imagen)

    def identificar_qimage(self, imagen):
        buffer = QBuffer(datos := QByteArray())
        buffer.open(QIODevice.OpenModeFlag.WriteOnly)
        imagen.save(buffer, "PNG")
        self.identificar(bytes(datos), QPixmap.fromImage(imagen))

    def dragEnterEvent(self, event):
        mime = event.mimeData()
        if mime.hasImage() or any(u.isLocalFile() for u in mime.urls()):
            event.acceptProposedAction()

    def dropEvent(self, event):
        mime = event.mimeData()
        archivos = [u.toLocalFile() for u in mime.urls() if u.isLocalFile()]
        if archivos:
            self.identificar_archivo(archivos[0])
        elif mime.hasImage():
            self.identificar_qimage(QImage(mime.imageData()))

    def mostrar_estado(self, texto):
        self.estado_imagen.setText(texto)
        self.estado_imagen.setVisible(bool(texto))

    def identificar(self, datos, miniatura):
        if not miniatura.isNull():
            self.vista.setPixmap(miniatura.scaled(72, 72, Qt.AspectRatioMode.KeepAspectRatio,
                                                  Qt.TransformationMode.SmoothTransformation))
            self.vista.setVisible(True)
        self.candidatos.clear()
        self.candidatos.setVisible(False)
        self.desde_imagen.setEnabled(False)
        self.mostrar_estado("Identificando al personaje en esta PC y en internet a la vez… (la primera vez baja los "
                            "etiquetadores de anime, unos 1,2 GB)")
        self.acciones["identificar"](datos, self.identificado)

    def identificado(self, ok, datos):
        try:
            self.desde_imagen.setEnabled(True)
        except RuntimeError:   # el diálogo ya se cerró
            return
        if not ok:
            self.mostrar_estado(datos.get("error") or "No se pudo identificar la imagen.")
            return
        personajes = datos.get("personajes") or []
        for p in personajes:
            consulta = f"{p['nombre']} ({p['serie']})" if p.get("serie") else p["nombre"]
            item = QListWidgetItem(f"{p['nombre']}" + (f"  ·  {p['serie']}" if p.get("serie") else "")
                                   + f"  ·  {round(p['prob'] * 100)} %")
            item.setToolTip("Encontrado por: " + ", ".join({"local": "esta PC", "iqdb": "búsqueda de la imagen",
                                                             "parecido": "parecido con su retrato",
                                                             "serie": "personajes de la serie"}.get(f, f)
                                                            for f in str(p.get("fuente") or "local").split("+")))
            item.setData(Qt.ItemDataRole.UserRole, consulta)
            self.candidatos.addItem(item)
        seguro = bool(personajes) and datos.get("seguro")
        if seguro:
            p = personajes[0]
            self.mostrar_estado(f"Es {p['nombre']}" + (f", de {p['serie']}" if p.get("serie") else "")
                                + f" ({round(p['prob'] * 100)} % seguro).")
        elif personajes and personajes[0]["prob"] >= 0.35:
            self.mostrar_estado("No estoy del todo seguro: elegí el correcto o escribí su nombre.")
        else:
            series = [a["titulo"] for a in datos.get("anime") or []] + list(datos.get("series") or [])
            for titulo in dict.fromkeys(series):
                item = QListWidgetItem(f"Serie: {titulo}")
                item.setData(Qt.ItemDataRole.UserRole, titulo)
                self.candidatos.addItem(item)
            rasgos = ", ".join(r.replace("_", " ") for r in datos.get("rasgos") or [])
            self.mostrar_estado(("No lo reconozco con seguridad. Si es de esta serie, elegila y tocá "
                                 "«Personajes de la serie»; si no, escribí su nombre." if series else
                                 "No reconozco al personaje ni la serie: escribí su nombre." if not personajes else
                                 "No lo reconozco con seguridad: ¿es alguno de estos? Si no, escribí su nombre.")
                                + (f" Rasgos: {rasgos}." if rasgos else ""))
        if datos.get("galeria_armando") and not seguro:
            self.mostrar_estado(self.estado_imagen.text() + " La galería de retratos para reconocer personajes poco "
                                f"conocidos se está armando ({datos.get('galeria') or 0} personajes): probá de "
                                "nuevo más tarde.")
        self.candidatos.setVisible(self.candidatos.count() > 0)
        if self.candidatos.count():
            self.candidatos.setCurrentRow(0)
            self.usar_candidato(self.candidatos.item(0))
        if seguro and self.auto.isChecked():
            self.hacer("crear")
        elif seguro:
            self.crear.setFocus()

    def usar_candidato(self, item):
        if item is not None:
            self.campo.setText(item.data(Qt.ItemDataRole.UserRole))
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
