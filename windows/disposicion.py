"""Disposición a gusto: paneles que se arrastran, posiciones guardadas y páginas que se acomodan a la ventana.

- Cada página divide su contenido con un `Paneles`: el divisor se arrastra y la posición queda guardada.
- Si la ventana se achica y los paneles no entran lado a lado, se apilan (uno arriba del otro) y vuelven
  a ponerse lado a lado al agrandarla. Cada orientación recuerda sus propias medidas.
- Doble clic en un divisor: vuelve a la medida de fábrica.
"""
from PySide6.QtCore import QByteArray, QCoreApplication, QEvent, QObject, QSettings, Qt, QTimer
from shiboken6 import isValid
from PySide6.QtWidgets import (QFrame, QGridLayout, QScrollArea, QSplitter, QSplitterHandle, QStackedWidget,
                               QWidget)

PREFERENCES = None   # QSettings de preferencias.ini; lo fija build_window antes de armar las páginas.
WIDGET_MAX = 16777215
PANEL_MIN = 260       # ancho mínimo de cualquier panel al arrastrar un divisor


FILTROS = []   # (objeto vigilado, filtro): se quitan todos al empezar el cierre
CERRANDO = False


def soltar_filtros():
    """Quita todos los filtros de eventos escritos en Python apenas empieza el cierre (salir, actualizar). Al
    destruir los paneles, Qt seguía llamando a eventFilter sobre objetos a medio borrar y el programa se caía con
    un access violation (disposicion.py:105, también el 11-12-2026 en la 1.6.146): ninguna comprobación dentro
    del filtro alcanza, porque el fallo es al llamarlo. Sin filtros instalados, Qt ya no llama a nada."""
    global CERRANDO
    CERRANDO = True
    while FILTROS:
        objeto, filtro = FILTROS.pop()
        try:
            if isValid(objeto) and isValid(filtro):
                objeto.removeEventFilter(filtro)
        except RuntimeError:
            pass


def instalar_filtro(objeto, filtro):
    if not FILTROS and not getattr(instalar_filtro, "conectado", False):
        app = QCoreApplication.instance()
        if app is not None:
            app.aboutToQuit.connect(soltar_filtros)
            instalar_filtro.conectado = True
    objeto.installEventFilter(filtro)
    FILTROS.append((objeto, filtro))


def preferences():
    return PREFERENCES if PREFERENCES is not None else QSettings()


class Divisor(QSplitterHandle):
    def mouseDoubleClickEvent(self, event):
        self.splitter().reset()


class Paneles(QSplitter):
    """QSplitter que guarda sus medidas y se apila en vertical cuando no entra a lo ancho."""

    def __init__(self, key, sizes=None, adaptable=True, vertical=None, parent=None):
        super().__init__(Qt.Orientation.Horizontal, parent)
        self.key = f"disposicion/{key}"
        self.default_sizes = list(sizes or [])
        self.vertical_weights = vertical
        self.adaptable = adaptable
        self.restored = {}
        self.setChildrenCollapsible(False)
        self.setHandleWidth(10)
        self.splitterMoved.connect(lambda *_: self.save())
        self.watch = QTimer(self, singleShot=True, interval=0)
        self.watch.timeout.connect(self.fit)

    def createHandle(self):
        handle = Divisor(self.orientation(), self)
        handle.setToolTip("Arrastrá para cambiar el tamaño · doble clic: medida original")
        return handle

    def addWidget(self, widget, stretch=0):
        super().addWidget(widget)
        instalar_filtro(widget, self)   # si un panel cambia su mínimo (aparecen botones, etc.) se vuelve a medir
        # Ningún panel se deja aplastar hasta quedar ilegible (la grilla de Galería llegaba a 94 px).
        if widget.minimumWidth() < PANEL_MIN:
            widget.setMinimumWidth(PANEL_MIN)
        self.setStretchFactor(self.count() - 1, stretch)
        self.weights = getattr(self, "weights", []) + [stretch + 1]
        if widget.maximumWidth() < WIDGET_MAX:   # anchos fijos de antes: ahora el usuario decide (con un mínimo)
            fixed = widget.maximumWidth()
            widget.setMinimumWidth(max(widget.minimumSizeHint().width(), int(fixed * 0.7)))
            widget.setMaximumWidth(WIDGET_MAX)

    def orientation_key(self):
        return "v" if self.orientation() == Qt.Orientation.Vertical else "h"

    def save(self):
        preferences().setValue(f"{self.key}/{self.orientation_key()}", ",".join(map(str, self.sizes())))

    def restore(self):
        saved = str(preferences().value(f"{self.key}/{self.orientation_key()}", "") or "")
        try:
            sizes = [int(part) for part in saved.split(",") if part.strip()]
        except ValueError:
            sizes = []
        if len(sizes) == self.count() and all(size > 0 for size in sizes):
            self.setSizes(sizes)
            return True
        self.reset(save=False)
        return False

    def reset(self, save=True):
        if self.orientation() == Qt.Orientation.Horizontal and self.default_sizes:
            self.setSizes(self.default_sizes)
        else:
            weights = self.vertical_weights or getattr(self, "weights", None) or [1] * self.count()
            total = sum(self.sizes()) or 1000
            self.setSizes([total * part // sum(weights) for part in weights])
        if save:
            preferences().remove(f"{self.key}/{self.orientation_key()}")

    def showEvent(self, event):
        super().showEvent(event)
        if not self.restored.get(self.orientation_key()):
            self.restored[self.orientation_key()] = True
            self.restore()
        self.watch.start()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.watch.start()

    def eventFilter(self, obj, event):
        # Al cerrar (salir, actualizar) los paneles se destruyen mientras sus hijos todavía mandan eventos: tocar el
        # temporizador ya borrado cerraba el programa con un access violation (errores-graves.log, 4 veces hasta la
        # 1.6.142, siempre al recibir un setup local). Durante el cierre o con algo ya destruido, no se hace nada.
        if CERRANDO:
            return False
        try:
            if (event.type() in (QEvent.Type.LayoutRequest, QEvent.Type.Show, QEvent.Type.Hide)
                    and not QCoreApplication.closingDown() and isValid(self) and isValid(self.watch)):
                self.watch.start()
        except RuntimeError:
            pass
        return False

    def minimumSizeHint(self):
        # Lo mínimo es el panel más ancho (apilados), no la suma: así la página no fuerza una barra
        # horizontal y el divisor puede notar que no entra y apilarse.
        hint = super().minimumSizeHint()
        if self.adaptable and self.orientation() == Qt.Orientation.Horizontal and self.count() > 1:
            widths = [max(self.widget(i).minimumWidth(), self.widget(i).minimumSizeHint().width())
                      for i in range(self.count())]
            hint.setWidth(max(widths))
        return hint

    def needed_width(self):
        hints = [self.widget(i).minimumSizeHint().width() for i in range(self.count()) if self.widget(i).isVisible()]
        return sum(max(self.widget(i).minimumWidth(), hint) for i, hint in enumerate(hints)) + \
            self.handleWidth() * max(0, len(hints) - 1)

    def fit(self):
        if not self.adaptable or self.count() < 2 or not self.isVisible():
            return
        width = self.width()
        vertical = self.orientation() == Qt.Orientation.Vertical
        need = self.needed_width()
        if not vertical and width < need:
            self.set_orientation(Qt.Orientation.Vertical)
        elif vertical and width >= need + 40:   # margen para que no salte de un modo al otro
            self.set_orientation(Qt.Orientation.Horizontal)

    def set_orientation(self, orientation):
        self.setOrientation(orientation)
        for index in range(1, self.count()):
            self.handle(index).setCursor(Qt.CursorShape.SplitVCursor if orientation == Qt.Orientation.Vertical
                                         else Qt.CursorShape.SplitHCursor)
        self.restored[self.orientation_key()] = True
        self.restore()


class Barra:
    """Barra lateral compacta (solo íconos) en ventanas angostas o cuando el usuario la achica."""
    COMPACT_BELOW = 1040

    def __init__(self, window, sidebar, toggle, texts, hide_when_compact, full=232, compact=68, changed=None):
        self.window, self.sidebar, self.toggle = window, sidebar, toggle
        self.changed = changed
        self.texts, self.hidden = texts, hide_when_compact
        self.full, self.compact = full, compact
        self.state = None
        toggle.clicked.connect(self.user_toggle)
        instalar_filtro(window, self._filter())
        QTimer.singleShot(0, self.apply)

    def _filter(self):
        bar = self

        class Filter(QObject):
            def eventFilter(self, obj, event):
                if CERRANDO:
                    return False
                if event.type() in (QEvent.Type.Resize, QEvent.Type.Show):
                    QTimer.singleShot(0, bar.apply)
                return False
        self.filter = Filter(self.window)
        return self.filter

    def choice(self):
        return preferences().value("disposicion/barra", "auto", type=str)   # auto · completa · compacta

    def user_toggle(self):
        compact = not (self.state is True)
        automatic = compact == (self.window.width() < self.COMPACT_BELOW)
        preferences().setValue("disposicion/barra", "auto" if automatic else ("compacta" if compact else "completa"))
        self.apply()

    def apply(self):
        choice = self.choice()
        compact = choice == "compacta" or (choice == "auto" and self.window.width() < self.COMPACT_BELOW)
        if compact == self.state:
            return
        self.state = compact
        self.sidebar.setFixedWidth(self.compact if compact else self.full)
        for button, text in self.texts:
            button.setText("" if compact else f"  {text}")
            button.setToolTip(text if compact else "")
        for widget in self.hidden:
            widget.setVisible(not compact)
        self.toggle.setText("»" if compact else "«")
        if self.changed:
            self.changed(compact)
        self.toggle.setToolTip("Mostrar la barra completa" if compact else "Achicar la barra a íconos")


def remember_window(window):
    """La ventana vuelve con el tamaño, la posición y el estado (maximizada) que eligió el usuario."""
    geometry = preferences().value("disposicion/ventana", None)
    if isinstance(geometry, (QByteArray, bytes)):
        window.restoreGeometry(QByteArray(geometry))
    timer = QTimer(window, singleShot=True, interval=400)
    timer.timeout.connect(lambda: preferences().setValue("disposicion/ventana", window.saveGeometry()))

    class Filter(QObject):
        def eventFilter(self, obj, event):
            if CERRANDO:
                return False
            if event.type() in (QEvent.Type.Resize, QEvent.Type.Move, QEvent.Type.WindowStateChange) and \
                    window.isVisible():
                timer.start()
            return False
    window._geometry_filter = Filter(window)
    instalar_filtro(window, window._geometry_filter)


class Paginas(QStackedWidget):
    """Páginas dentro de un área con barras: si la ventana queda más chica que una página, aparecen barras
    de desplazamiento en lugar de textos encimados o cortados. Se usa igual que un QStackedWidget."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.pages = []

    def addWidget(self, page):
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setFrameShape(QFrame.Shape.NoFrame)
        area.setObjectName("pagearea")
        area.setStyleSheet("QScrollArea#pagearea { background: transparent; }")
        area.viewport().setAutoFillBackground(False)
        area.setWidget(page)
        self.pages.append(page)
        return super().addWidget(area)

    def widget(self, index):
        return self.pages[index] if 0 <= index < len(self.pages) else None

    def currentWidget(self):
        return self.widget(self.currentIndex())

    def indexOf(self, page):
        return self.pages.index(page) if page in self.pages else super().indexOf(page)

    def setCurrentWidget(self, page):
        self.setCurrentIndex(self.indexOf(page))


class Rejilla(QWidget):
    """Campos en columnas que se reacomodan según el ancho: 3 → 2 → 1 al achicar la ventana."""

    def __init__(self, fields, columns=3, min_column=210, parent=None):
        super().__init__(parent)
        self.max_columns, self.min_column = columns, min_column
        self.cells = []
        for layout in fields:
            cell = QWidget()
            layout.setContentsMargins(0, 0, 0, 0)
            cell.setLayout(layout)
            self.cells.append(cell)
        self.grid = QGridLayout(self)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setHorizontalSpacing(14)
        self.grid.setVerticalSpacing(12)
        self.columns = 0
        self.arrange(columns)

    def arrange(self, columns):
        if columns == self.columns:
            return
        for cell in self.cells:
            self.grid.removeWidget(cell)
        for column in range(max(self.columns, columns)):
            self.grid.setColumnStretch(column, 1 if column < columns else 0)
        self.columns = columns
        for index, cell in enumerate(self.cells):
            self.grid.addWidget(cell, index // columns, index % columns)

    def minimumSizeHint(self):
        hint = super().minimumSizeHint()
        hint.setWidth(max(cell.minimumSizeHint().width() for cell in self.cells))
        return hint

    def resizeEvent(self, event):
        super().resizeEvent(event)
        columns = max(1, min(self.max_columns, (self.width() + 14) // (self.min_column + 14)))
        if columns != self.columns:
            QTimer.singleShot(0, lambda: self.arrange(
                max(1, min(self.max_columns, (self.width() + 14) // (self.min_column + 14)))))
