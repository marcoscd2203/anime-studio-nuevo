"""«Etiquetar imagen»: las etiquetas Danbooru (en inglés, con guion bajo) de cualquier imagen, listas para copiar a
un prompt o a la descripción de un dataset. Las calcula la PC con los etiquetadores WD y Camie, sin internet
(POST /api/entrenar/etiquetar → Entrenador.etiquetar)."""
from pathlib import Path

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, Qt
from PySide6.QtGui import QImage, QKeySequence, QPixmap, QShortcut
from PySide6.QtWidgets import (QApplication, QCheckBox, QDialog, QFileDialog, QLabel, QPlainTextEdit, QVBoxLayout)

from windows.ui import button, label, row

IMAGENES = "Imágenes (*.png *.jpg *.jpeg *.webp *.bmp *.gif)"


class EtiquetarDialog(QDialog):
    """`pedir(datos, listo)` manda los bytes de la imagen al puente; `listo(ok, respuesta)` vuelve con
    {"etiquetas": [{etiqueta, prob, tipo}], "texto": "1girl, solo, …"} o {"error": …}."""

    def __init__(self, parent, pedir):
        super().__init__(parent)
        self.pedir = pedir
        self.texto_crudo = ""
        self.ocupado = False
        self.setWindowTitle("Etiquetar imagen")
        self.resize(640, 620)
        self.setAcceptDrops(True)
        caja = QVBoxLayout(self)
        caja.addWidget(label("Elegí, soltá o pegá (Ctrl+V) una imagen: la PC le pone las etiquetas Danbooru en "
                             "inglés, de la más segura a la menos. Sirven para el prompt o para describir un dataset.",
                             "muted", wrap=True))
        self.vista = QLabel()
        self.vista.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.vista.setMinimumHeight(220)
        self.vista.setText("Sin imagen")
        caja.addWidget(self.vista, 1)
        self.estado = label("", "muted", wrap=True)
        caja.addWidget(self.estado)
        self.salida = QPlainTextEdit()
        self.salida.setReadOnly(True)
        self.salida.setPlaceholderText("1girl, solo, long_hair, …")
        self.salida.setMinimumHeight(140)
        caja.addWidget(self.salida, 1)
        self.espacios = QCheckBox("Con espacios en vez de guion bajo")
        self.espacios.setToolTip("Danbooru usa guion bajo (long_hair); algunos prompts se leen mejor con espacios")
        self.espacios.toggled.connect(self.mostrar)
        self.elegir = button("Elegir imagen", "image", None, "Elegí una imagen de la PC")
        self.elegir.clicked.connect(self.elegir_imagen)
        self.copiar = button("Copiar", "copy", "accent", "Copia las etiquetas al portapapeles")
        self.copiar.clicked.connect(self.copiar_texto)
        self.copiar.setEnabled(False)
        caja.addLayout(row(self.elegir, self.espacios, None, self.copiar))
        QShortcut(QKeySequence.StandardKey.Paste, self, activated=self.pegar)

    # Entradas -------------------------------------------------------------------------------------------------
    def elegir_imagen(self):
        ruta, _ = QFileDialog.getOpenFileName(self, "Imagen para etiquetar", "", IMAGENES)
        if ruta:
            self.etiquetar_archivo(ruta)

    def etiquetar_archivo(self, ruta):
        try:
            datos = Path(ruta).read_bytes()
        except OSError as error:
            self.estado.setText(f"No se pudo abrir {Path(ruta).name}: {error}")
            return
        self.etiquetar(datos, QPixmap(ruta))

    def etiquetar_qimage(self, imagen):
        buffer = QBuffer(datos := QByteArray())
        buffer.open(QIODevice.OpenModeFlag.WriteOnly)
        imagen.save(buffer, "PNG")
        self.etiquetar(bytes(datos), QPixmap.fromImage(imagen))

    def pegar(self):
        imagen = QApplication.clipboard().image()
        if not imagen.isNull():
            self.etiquetar_qimage(imagen)

    def dragEnterEvent(self, event):
        mime = event.mimeData()
        if mime.hasImage() or any(u.isLocalFile() for u in mime.urls()):
            event.acceptProposedAction()

    def dropEvent(self, event):
        mime = event.mimeData()
        archivos = [u.toLocalFile() for u in mime.urls() if u.isLocalFile()]
        if archivos:
            self.etiquetar_archivo(archivos[0])
        elif mime.hasImage():
            self.etiquetar_qimage(QImage(mime.imageData()))

    # Etiquetado -----------------------------------------------------------------------------------------------
    def etiquetar(self, datos, miniatura):
        if self.ocupado:
            self.estado.setText("Ya se está etiquetando una imagen: esperá a que termine.")
            return
        if not miniatura.isNull():
            self.vista.setPixmap(miniatura.scaled(360, 300, Qt.AspectRatioMode.KeepAspectRatio,
                                                  Qt.TransformationMode.SmoothTransformation))
        self.ocupado = True
        self.elegir.setEnabled(False)
        self.copiar.setEnabled(False)
        self.salida.clear()
        self.texto_crudo = ""
        self.estado.setText("Etiquetando en esta PC… (la primera vez baja los etiquetadores de anime, unos 1,2 GB)")
        self.pedir(datos, self.etiquetado)

    def etiquetado(self, ok, datos):
        try:
            self.elegir.setEnabled(True)
        except RuntimeError:   # el diálogo ya se cerró
            return
        self.ocupado = False
        if not ok or not datos.get("texto"):
            self.estado.setText(datos.get("error") or "No se pudieron sacar etiquetas de esta imagen.")
            return
        etiquetas = datos.get("etiquetas") or []
        nombres = [e["etiqueta"] for e in etiquetas if e.get("tipo") in ("personaje", "obra")]
        self.estado.setText(f"{len(etiquetas)} etiquetas" + (f" · reconoce: {', '.join(nombres)}" if nombres else ""))
        self.texto_crudo = datos["texto"]
        self.mostrar()
        self.copiar.setEnabled(True)

    def mostrar(self, *_):
        texto = self.texto_crudo
        if self.espacios.isChecked():
            # los emoticonos (^_^, >_<) llevan el guion bajo de verdad: no se tocan
            texto = ", ".join(e if len(e) <= 3 else e.replace("_", " ") for e in texto.split(", "))
        self.salida.setPlainText(texto)

    def copiar_texto(self):
        if self.salida.toPlainText():
            QApplication.clipboard().setText(self.salida.toPlainText())
            self.estado.setText(self.estado.text().split(" · copiadas")[0] + " · copiadas")
