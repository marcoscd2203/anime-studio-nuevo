"""Buscador único del entrenador: los datasets de esta PC y del celular (al instante, sin internet) y, con el mismo
nombre, lo que se hace en internet: crear la LoRA sola, bajar solo las imágenes o ver los personajes de la serie."""
import re
import unicodedata

from pathlib import Path

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QRect, QSize, Qt
from PySide6.QtGui import QIcon, QImage, QKeySequence, QPixmap, QShortcut
from PySide6.QtWidgets import (QApplication, QCheckBox, QDialog, QFileDialog, QLabel, QLineEdit, QListWidget, QListWidgetItem,
                               QMessageBox, QSpinBox, QVBoxLayout)

from windows.sugerencias import NameSuggestions
from windows.ui import button, label, row


def normal(texto):
    texto = unicodedata.normalize("NFD", str(texto or "").lower())
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", " ", texto).strip()


class BuscarDialog(QDialog):
    """`acciones` lleva las funciones de la página: cargar(dataset), crear(nombre, cantidad), imagenes(nombre,
    cantidad), serie(nombre), identificar(bytes, listo(ok, datos)), crear_varias(nombres, cantidad) → fallidos y
    borrar_varios(ids) → (borrados, fallidos, datasets). El
    diálogo se cierra al elegir cualquiera, salvo identificar: ese completa el nombre con el personaje de la imagen.
    Con varias imágenes, o una con varios personajes, cada uno queda en «Personajes encontrados» con su casilla:
    destildado se descarta, y «Crear las LoRA marcadas» los pone a todos en la cola de una vez."""

    def __init__(self, parent, consulta, datasets, nombres, acciones, cantidad=40):
        super().__init__(parent)
        self.setWindowTitle("Buscar personaje")
        self.resize(620, 560)
        self.datasets = datasets
        self.acciones = acciones
        self.para_borrar = set()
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
        self.auto.setChecked(False)   # pedido del usuario: siempre preguntar antes de mandar a la cola
        self.auto.setVisible("identificar" in acciones)
        identificado.addWidget(self.auto)
        layout.addLayout(row(self.vista, identificado))
        self.titulo_encontrados = label("Personajes encontrados: destildá los que no quieras sumar a la cola. "
                                        "Tocá uno para ver otros candidatos y cambiarlo.", "muted", True)
        self.encontrados = QListWidget()
        self.encontrados.setIconSize(QSize(44, 44))
        self.encontrados.setMaximumHeight(260)
        self.encontrados.currentItemChanged.connect(lambda item, _: self.ver_encontrado(item))
        self.encontrados.itemChanged.connect(lambda _: self.contar_marcados())
        self.crear_marcados = button("Crear las LoRA marcadas", "play", "accent",
                                     "Pone en la cola una LoRA por cada personaje tildado, con las imágenes de abajo")
        self.crear_marcados.clicked.connect(self.crear_varias)
        self.descartar = button("Descartar", "clear", "ghost", "Saca de la lista al personaje elegido")
        self.descartar.clicked.connect(self.descartar_elegido)
        layout.addWidget(self.titulo_encontrados)
        layout.addWidget(self.encontrados)
        layout.addLayout(row(None, self.descartar, self.crear_marcados))
        for w in (self.titulo_encontrados, self.encontrados, self.crear_marcados, self.descartar):
            w.setVisible(False)
        self.fila, self.numero, self.total = [], 0, 0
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
        self.lista.itemChanged.connect(lambda _: self.contar_borrar())
        self.boton_borrar = button("Borrar marcados", "delete", "danger",
                                   "Borra de la PC las imágenes y descripciones de los datasets tildados (los que ya "
                                   "usaste). Las LoRA entrenadas y sus fichas no se tocan.")
        self.boton_borrar.clicked.connect(self.borrar_marcados)
        self.boton_borrar.setVisible("borrar_varios" in acciones)
        layout.addLayout(row(self.boton_borrar, None, self.boton_cargar))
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
        rutas, _ = QFileDialog.getOpenFileNames(self, "Imágenes de los personajes (podés elegir varias)", "",
                                                "Imágenes (*.png *.jpg *.jpeg *.webp *.bmp *.gif)")
        if rutas:
            self.identificar_archivos(rutas)

    def identificar_archivo(self, ruta):
        self.identificar_archivos([ruta])

    def identificar_archivos(self, rutas):
        for ruta in rutas:
            try:
                self.fila.append((Path(ruta).read_bytes(), QPixmap(ruta)))
            except OSError as error:
                self.mostrar_estado(f"No se pudo abrir {Path(ruta).name}: {error}")
        self.total += len(rutas)
        self.siguiente()

    def siguiente(self):
        """Identifica la próxima imagen de la fila (una a la vez: el etiquetador usa la placa de video)."""
        if not self.fila or not self.desde_imagen.isEnabled():
            return
        self.numero += 1
        self.identificar(*self.fila.pop(0))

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
        self.fila.append((bytes(datos), QPixmap.fromImage(imagen)))
        self.total += 1
        self.siguiente()

    def dragEnterEvent(self, event):
        mime = event.mimeData()
        if mime.hasImage() or any(u.isLocalFile() for u in mime.urls()):
            event.acceptProposedAction()

    def dropEvent(self, event):
        mime = event.mimeData()
        archivos = [u.toLocalFile() for u in mime.urls() if u.isLocalFile()]
        if archivos:
            self.identificar_archivos(archivos)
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
        self.miniatura = miniatura
        self.candidatos.clear()
        self.candidatos.setVisible(False)
        self.desde_imagen.setEnabled(False)
        cual = f"la imagen {self.numero} de {self.total}" if self.total > 1 else "al personaje"
        self.mostrar_estado(f"Identificando {cual} en esta PC y en internet a la vez… (la primera vez baja los "
                            "etiquetadores de anime, unos 1,2 GB)")
        self.acciones["identificar"](datos, self.identificado)

    def identificado(self, ok, datos):
        try:
            self.desde_imagen.setEnabled(True)
        except RuntimeError:   # el diálogo ya se cerró
            return
        varias = self.total > 1 or bool(datos.get("figuras")) or self.encontrados.count() > 0
        if varias:
            self.agregar_encontrados(ok, datos)
            if self.fila:
                self.siguiente()
            else:
                self.terminar_varias()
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
        if item is None:
            return
        self.campo.setText(item.data(Qt.ItemDataRole.UserRole))
        elegido = self.encontrados.currentItem()
        if elegido is not None and self.encontrados.isVisible() and self.candidatos.row(item) >= 0:
            hallado = elegido.data(Qt.ItemDataRole.UserRole)
            hallado["elegido"] = self.candidatos.row(item)
            elegido.setData(Qt.ItemDataRole.UserRole, hallado)   # data() devuelve una copia
            self.pintar_encontrado(elegido)
            self.contar_marcados()
        else:
            self.campo.setFocus()

    # Varios personajes -------------------------------------------------------------------------
    @staticmethod
    def consulta_de(p):
        return f"{p['nombre']} ({p['serie']})" if p.get("serie") else p["nombre"]

    def agregar_encontrados(self, ok, datos):
        """Un renglón por personaje: cada figura de una imagen grupal, o el más probable de una imagen sola. Quedan
        tildados solo los reconocidos con seguridad; los dudosos, destildados. Nada va a la cola sin tocar «Crear»."""
        numero = self.numero
        if not ok:
            item = QListWidgetItem(f"Imagen {numero}: {datos.get('error') or 'no se pudo identificar'}")
            item.setFlags(Qt.ItemFlag.NoItemFlags)
            self.encontrados.addItem(item)
            return
        figuras = datos.get("figuras") or [{"personajes": datos.get("personajes") or [], "seguro": datos.get("seguro"),
                                            "rasgos": datos.get("rasgos") or [], "caja": None}]
        ya = {self.consulta_de(i.data(Qt.ItemDataRole.UserRole)["personajes"][i.data(Qt.ItemDataRole.UserRole)["elegido"]])
              for i in self.items_encontrados() if i.data(Qt.ItemDataRole.UserRole)["personajes"]}
        for orden, figura in enumerate(figuras, 1):
            personajes = figura.get("personajes") or []
            hallado = {"personajes": personajes, "elegido": 0, "imagen": numero, "rasgos": figura.get("rasgos") or [],
                       "figura": orden if len(figuras) > 1 else 0, "seguro": bool(figura.get("seguro"))}
            item = QListWidgetItem()
            item.setData(Qt.ItemDataRole.UserRole, hallado)
            icono = self.miniatura
            caja = figura.get("caja")
            if caja and not icono.isNull():
                w, h = icono.width(), icono.height()
                icono = icono.copy(QRect(int(caja[0] * w), int(caja[1] * h),
                                         int((caja[2] - caja[0]) * w), int(min(caja[3] - caja[1], 0.45) * h)))
            if not icono.isNull():
                item.setIcon(QIcon(icono.scaled(88, 88, Qt.AspectRatioMode.KeepAspectRatio,
                                                Qt.TransformationMode.SmoothTransformation)))
            repetido = bool(personajes) and self.consulta_de(personajes[0]) in ya
            if personajes:
                item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                marcado = hallado["seguro"] and not repetido   # el resto, sin tildar: siempre se confirma con «Crear»
                item.setCheckState(Qt.CheckState.Checked if marcado else Qt.CheckState.Unchecked)
                ya.add(self.consulta_de(personajes[0]))
            hallado["repetido"] = repetido
            self.encontrados.addItem(item)
            self.pintar_encontrado(item)
        if not self.encontrados.isVisible():
            self.resize(max(self.width(), 680), max(self.height(), 780))
        for w in (self.titulo_encontrados, self.encontrados, self.crear_marcados, self.descartar):
            w.setVisible(True)
        self.encontrados.setMinimumHeight(min(260, 30 + 56 * self.encontrados.count()))
        self.contar_marcados()

    def items_encontrados(self):
        return [self.encontrados.item(i) for i in range(self.encontrados.count())
                if self.encontrados.item(i).data(Qt.ItemDataRole.UserRole)]

    def pintar_encontrado(self, item):
        h = item.data(Qt.ItemDataRole.UserRole)
        donde = f"Imagen {h['imagen']}" + (f", personaje {h['figura']}" if h["figura"] else "")
        if not h["personajes"]:
            rasgos = ", ".join(r.replace("_", " ") for r in h["rasgos"])
            item.setText(f"{donde}: no lo reconozco" + (f" ({rasgos})" if rasgos else "")
                         + ". Elegilo y escribí su nombre arriba.")
            return
        p = h["personajes"][h["elegido"]]
        duda = "" if h["seguro"] and h["elegido"] == 0 else "  · ¿es?"
        item.setText(f"{p['nombre']}" + (f"  ·  {p['serie']}" if p.get("serie") else "")
                     + f"  ·  {round(p['prob'] * 100)} %{duda}\n{donde}"
                     + ("  · ya está en la lista" if h.get("repetido") else ""))

    def ver_encontrado(self, item):
        """Al elegir un personaje encontrado, sus otros candidatos quedan abajo para cambiarlo."""
        self.candidatos.clear()
        if item is None or not item.data(Qt.ItemDataRole.UserRole):
            self.candidatos.setVisible(False)
            return
        h = item.data(Qt.ItemDataRole.UserRole)
        for p in h["personajes"]:
            c = QListWidgetItem(f"{p['nombre']}" + (f"  ·  {p['serie']}" if p.get("serie") else "")
                                + f"  ·  {round(p['prob'] * 100)} %")
            c.setData(Qt.ItemDataRole.UserRole, self.consulta_de(p))
            self.candidatos.addItem(c)
        self.candidatos.setVisible(self.candidatos.count() > 1)
        if h["personajes"]:
            self.candidatos.blockSignals(True)
            self.candidatos.setCurrentRow(h["elegido"])
            self.candidatos.blockSignals(False)
            self.campo.setText(self.consulta_de(h["personajes"][h["elegido"]]))

    def descartar_elegido(self):
        fila = self.encontrados.currentRow()
        if fila >= 0:
            self.encontrados.takeItem(fila)
            self.contar_marcados()

    def marcados(self):
        nombres = []
        for item in self.items_encontrados():
            h = item.data(Qt.ItemDataRole.UserRole)
            if h["personajes"] and item.checkState() == Qt.CheckState.Checked:
                nombres.append(self.consulta_de(h["personajes"][h["elegido"]]))
        return list(dict.fromkeys(nombres))

    def contar_marcados(self):
        n = len(self.marcados())
        self.crear_marcados.setText(f"Crear las {n} LoRA marcadas" if n != 1 else "Crear la LoRA marcada")
        self.crear_marcados.setEnabled(n > 0 and "crear_varias" in self.acciones)

    def terminar_varias(self):
        personas = [i for i in self.items_encontrados() if i.data(Qt.ItemDataRole.UserRole)["personajes"]]
        dudosos = sum(1 for i in personas if i.checkState() != Qt.CheckState.Checked)
        self.mostrar_estado(f"Encontré {len(personas)} personaje{'s' if len(personas) != 1 else ''}"
                            + (f" en {self.total} imágenes" if self.total > 1 else " en la imagen") + "."
                            + (f" {dudosos} quedaron sin tildar por dudas o repetidos: revisalos." if dudosos else ""))
        self.numero = self.total = 0
        if self.encontrados.count():
            self.encontrados.setCurrentRow(0)
        self.crear_marcados.setFocus()

    def crear_varias(self):
        nombres = self.marcados()
        if not nombres:
            return
        fallidos = self.acciones["crear_varias"](nombres, self.cantidad.value())
        if fallidos:
            QMessageBox.warning(self, "Crear LoRA", "Estos no entraron a la cola:\n" + "\n".join(fallidos))
        if len(fallidos) < len(nombres):
            self.accept()

    def consulta(self):
        return " ".join(self.campo.text().split())

    def filtrar(self):
        q = self.consulta()
        palabras = normal(re.sub(r"\(.*", "", q)).split()
        self.lista.blockSignals(True)
        self.lista.clear()
        for d in self.datasets:
            nombre = normal(d["nombre"])
            if all(p in nombre for p in palabras):
                origen = "💻" if d["origen"] == "pc" else "📱"
                item = QListWidgetItem(f"{origen}  {d['nombre']}  ·  {d['imagenes']} imágenes, "
                                       f"{d['descritas']} con descripción")
                item.setData(Qt.ItemDataRole.UserRole, d)
                if d["origen"] != "pc" and "borrar_varios" in self.acciones:   # la carpeta de la PC no se borra
                    item.setCheckState(Qt.CheckState.Checked if d["id"] in self.para_borrar
                                       else Qt.CheckState.Unchecked)
                self.lista.addItem(item)
        self.lista.blockSignals(False)
        self.contar_borrar()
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

    # Borrar varios ------------------------------------------------------------------------------
    def contar_borrar(self):
        """Lo tildado se recuerda aunque el filtro lo esconda (para buscar y marcar varios nombres)."""
        for i in range(self.lista.count()):
            item = self.lista.item(i)
            ident = item.data(Qt.ItemDataRole.UserRole)["id"]
            if item.data(Qt.ItemDataRole.CheckStateRole) is not None:   # solo los que tienen casilla
                if item.checkState() == Qt.CheckState.Checked:
                    self.para_borrar.add(ident)
                else:
                    self.para_borrar.discard(ident)
        n = len(self.para_borrar)
        self.boton_borrar.setText(f"Borrar {n} marcados" if n > 1 else "Borrar el marcado" if n else "Borrar marcados")
        self.boton_borrar.setEnabled(n > 0)

    def borrar_marcados(self):
        nombres = sorted(self.para_borrar, key=str.lower)
        if not nombres:
            return
        lista = "\n".join(f"• {n}" for n in nombres[:15]) + (f"\n… y {len(nombres) - 15} más" if len(nombres) > 15 else "")
        if QMessageBox.question(self, "Borrar datasets",
                                f"Se borran de la PC las imágenes y descripciones de {len(nombres)} dataset"
                                f"{'s' if len(nombres) != 1 else ''}:\n{lista}\n\nLas LoRA entrenadas y sus fichas no "
                                "se tocan. No se puede deshacer.") != QMessageBox.StandardButton.Yes:
            return
        borrados, fallidos, self.datasets = self.acciones["borrar_varios"](nombres)
        self.para_borrar.clear()
        self.filtrar()
        if fallidos:
            QMessageBox.warning(self, "Borrar datasets", f"Se borraron {borrados}. Estos no:\n" + "\n".join(fallidos))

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
