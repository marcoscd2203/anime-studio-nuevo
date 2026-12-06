"""Editor de imágenes de Kizuna Image Forge: ajustes, filtros, recorte, giro, tamaño, texto y marco, con deshacer."""
from pathlib import Path

from PIL import Image, PngImagePlugin
from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (QColor, QIcon, QImage, QKeySequence, QPainter, QPainterPath, QPen, QPixmap, QShortcut,
                           QTransform)
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QColorDialog, QComboBox, QDialog, QGridLayout, QHBoxLayout,
                               QLabel, QLineEdit, QMessageBox, QPushButton, QScrollArea, QSizePolicy, QSlider, QSpinBox,
                               QTabWidget, QToolButton, QVBoxLayout, QWidget)

from windows import edicion as E
from windows.disposicion import Paneles
from windows.ui import button, label

PREVIEW_MAX = 1100


def to_pixmap(image):
    image = image.convert("RGB")
    data = image.tobytes("raw", "RGB")
    qimage = QImage(data, image.width, image.height, image.width * 3, QImage.Format.Format_RGB888)
    return QPixmap.fromImage(qimage.copy())


class Canvas(QWidget):
    """Muestra la vista previa ajustada al espacio. En modo recorte dibuja el marco editable con tercios."""
    crop_changed = Signal()

    def __init__(self):
        super().__init__()
        self.pixmap = None
        self.crop_mode = False
        self.crop = None          # fracciones (x0, y0, x1, y1)
        self.ratio = None         # ancho/alto en píxeles o None
        self.drag = None
        self.setMouseTracking(True)
        self.setMinimumSize(420, 360)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def image_rect(self):
        if self.pixmap is None:
            return QRectF()
        area = QRectF(self.rect()).adjusted(16, 16, -16, -16)
        size = QSize(self.pixmap.width(), self.pixmap.height()).scaled(area.size().toSize(), Qt.AspectRatioMode.KeepAspectRatio)
        return QRectF(area.center().x() - size.width() / 2, area.center().y() - size.height() / 2, size.width(), size.height())

    def crop_rect(self):
        r = self.image_rect()
        x0, y0, x1, y1 = self.crop or (0, 0, 1, 1)
        return QRectF(r.left() + x0 * r.width(), r.top() + y0 * r.height(), (x1 - x0) * r.width(), (y1 - y0) * r.height())

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(self.rect(), QColor(14, 13, 24))
        if self.pixmap is None:
            return
        r = self.image_rect()
        painter.drawPixmap(r.toRect(), self.pixmap)
        if not self.crop_mode:
            return
        c = self.crop_rect()
        shade = QPainterPath()
        shade.addRect(r)
        hole = QPainterPath()
        hole.addRect(c)
        painter.fillPath(shade.subtracted(hole), QColor(0, 0, 0, 150))
        painter.setPen(QPen(QColor(255, 255, 255, 90), 1))
        for i in (1, 2):
            painter.drawLine(QPointF(c.left() + c.width() * i / 3, c.top()), QPointF(c.left() + c.width() * i / 3, c.bottom()))
            painter.drawLine(QPointF(c.left(), c.top() + c.height() * i / 3), QPointF(c.right(), c.top() + c.height() * i / 3))
        painter.setPen(QPen(QColor("#c4b5fd"), 2))
        painter.drawRect(c)
        painter.setBrush(QColor("#ffffff"))
        painter.setPen(Qt.PenStyle.NoPen)
        for corner in (c.topLeft(), c.topRight(), c.bottomLeft(), c.bottomRight()):
            painter.drawEllipse(corner, 6, 6)

    def _fraction(self, pos):
        r = self.image_rect()
        return (min(1.0, max(0.0, (pos.x() - r.left()) / max(1, r.width()))),
                min(1.0, max(0.0, (pos.y() - r.top()) / max(1, r.height()))))

    def _corner_at(self, pos):
        c = self.crop_rect()
        for name, point in (("tl", c.topLeft()), ("tr", c.topRight()), ("bl", c.bottomLeft()), ("br", c.bottomRight())):
            if (point - pos).manhattanLength() < 16:
                return name
        return None

    def mousePressEvent(self, event):
        if not self.crop_mode or self.pixmap is None:
            return
        pos = event.position()
        corner = self._corner_at(pos)
        if corner:
            self.drag = ("corner", corner)
        elif self.crop_rect().contains(pos) and self.crop:
            self.drag = ("move", self._fraction(pos), tuple(self.crop))
        else:
            fx, fy = self._fraction(pos)
            self.drag = ("new", (fx, fy))
            self.crop = (fx, fy, fx, fy)

    def mouseMoveEvent(self, event):
        pos = event.position()
        if self.drag is None:
            if self.crop_mode:
                corner = self._corner_at(pos)
                self.setCursor(Qt.CursorShape.SizeFDiagCursor if corner in ("tl", "br") else
                               Qt.CursorShape.SizeBDiagCursor if corner else
                               Qt.CursorShape.SizeAllCursor if self.crop and self.crop_rect().contains(pos) else
                               Qt.CursorShape.CrossCursor)
            return
        fx, fy = self._fraction(pos)
        if self.drag[0] == "move":
            (sx, sy), (x0, y0, x1, y1) = self.drag[1], self.drag[2]
            dx = min(max(fx - sx, -x0), 1 - x1)
            dy = min(max(fy - sy, -y0), 1 - y1)
            self.crop = (x0 + dx, y0 + dy, x1 + dx, y1 + dy)
        else:
            if self.drag[0] == "new":
                ax, ay = self.drag[1]
            else:
                x0, y0, x1, y1 = self.crop
                ax, ay = {"tl": (x1, y1), "tr": (x0, y1), "bl": (x1, y0), "br": (x0, y0)}[self.drag[1]]
            self.crop = self._constrained(ax, ay, fx, fy)
        self.update()

    def _constrained(self, ax, ay, fx, fy):
        if self.ratio and self.pixmap is not None:
            w, h = self.pixmap.width(), self.pixmap.height()
            width = abs(fx - ax) * w
            height = width / self.ratio
            if height > abs(fy - ay) * h:
                height = abs(fy - ay) * h
                width = height * self.ratio
            fx = ax + (width / w) * (1 if fx >= ax else -1)
            fy = ay + (height / h) * (1 if fy >= ay else -1)
            fx, fy = min(1.0, max(0.0, fx)), min(1.0, max(0.0, fy))
        return (min(ax, fx), min(ay, fy), max(ax, fx), max(ay, fy))

    def mouseReleaseEvent(self, event):
        if self.drag is None:
            return
        self.drag = None
        if self.crop and (self.crop[2] - self.crop[0] < 0.02 or self.crop[3] - self.crop[1] < 0.02):
            self.crop = None
        self.update()
        self.crop_changed.emit()


class ImageEditor(QDialog):
    """Abre una imagen, la edita y la guarda como copia o reemplazando el original. saved_path queda con el resultado."""

    def __init__(self, path, parent=None):
        super().__init__(parent)
        self.path = Path(path)
        self.saved_path = None
        self.setWindowTitle(f"Editar · {self.path.name}")
        self.resize(1320, 860)
        self.setWindowFlag(Qt.WindowType.WindowMaximizeButtonHint, True)
        self.original = Image.open(self.path)
        self.info = dict(self.original.info)
        self.original = self.original.convert("RGB")
        self.base = self.original.copy()
        self.base.thumbnail((PREVIEW_MAX, PREVIEW_MAX), Image.Resampling.LANCZOS)
        self.scale = self.base.width / self.original.width
        self.state = E.new_state()
        self.history, self.index = [E.clone(self.state)], 0
        self.syncing = False
        self.comparing = False

        self.render_timer = QTimer(self, singleShot=True, interval=35)
        self.render_timer.timeout.connect(self.refresh)
        self.commit_timer = QTimer(self, singleShot=True, interval=500)
        self.commit_timer.timeout.connect(self.commit)

        root = QVBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 14)
        root.setSpacing(10)
        root.addLayout(self.build_toolbar())
        body = Paneles("editor", [900, 390])
        self.canvas = Canvas()
        self.canvas.crop_changed.connect(self.crop_from_canvas)
        body.addWidget(self.canvas, 1)
        self.tabs = QTabWidget()
        self.tabs.setFixedWidth(390)
        self.tabs.tabBar().setUsesScrollButtons(False)
        self.tabs.tabBar().setExpanding(True)
        self.tabs.setStyleSheet("QTabBar::tab{padding:6px 7px;min-width:0}")
        self.tabs.addTab(self.build_adjustments(), "Ajustes")
        self.tabs.addTab(self.build_filters(), "Filtros")
        self.tabs.addTab(self.build_crop(), "Recortar")
        self.tabs.addTab(self.build_size(), "Tamaño")
        self.tabs.addTab(self.build_text(), "Texto")
        self.tabs.addTab(self.build_frame(), "Marco")
        self.tabs.currentChanged.connect(self.tab_changed)
        body.addWidget(self.tabs)
        root.addWidget(body, 1)

        QShortcut(QKeySequence.StandardKey.Undo, self, self.undo)
        QShortcut(QKeySequence.StandardKey.Redo, self, self.redo)
        QShortcut(QKeySequence("Ctrl+Shift+Z"), self, self.redo)
        QShortcut(QKeySequence.StandardKey.Save, self, self.save_copy)
        self.sync_controls()
        self.refresh()

    # Barra -----------------------------------------------------------------------------------------------------------
    def build_toolbar(self):
        self.undo_button = button("", "back", "ghost", "Deshacer (Ctrl+Z)")
        self.redo_button = button("", "back", "ghost", "Rehacer (Ctrl+Y)")
        self.redo_button.setIcon(QIcon(self.redo_button.icon().pixmap(16, 16).transformed(QTransform().scale(-1, 1))))
        reset = button("Restablecer", "refresh", "ghost", "Quitar todos los cambios")
        self.compare = QPushButton("Comparar")
        self.compare.setObjectName("ghost")
        self.compare.setToolTip("Mantener apretado para ver el original")
        self.compare.pressed.connect(lambda: self.set_compare(True))
        self.compare.released.connect(lambda: self.set_compare(False))
        self.size_label = label("", "faint")
        cancel = button("Cancelar", None, "ghost")
        save_copy = button("Guardar copia", "save", "accent", "Guarda una copia junto al original (Ctrl+S)")
        replace = button("Reemplazar original", "check", "primary", "Sobrescribe la imagen original")
        self.undo_button.clicked.connect(self.undo)
        self.redo_button.clicked.connect(self.redo)
        reset.clicked.connect(self.reset)
        cancel.clicked.connect(self.reject)
        save_copy.clicked.connect(self.save_copy)
        replace.clicked.connect(self.save_replace)
        bar = QHBoxLayout()
        bar.setSpacing(8)
        for widget in (self.undo_button, self.redo_button, reset, self.compare, self.size_label):
            bar.addWidget(widget)
        bar.addStretch()
        for widget in (cancel, save_copy, replace):
            bar.addWidget(widget)
        return bar

    # Pestañas --------------------------------------------------------------------------------------------------------
    @staticmethod
    def panel():
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(10)
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setFrameShape(QScrollArea.Shape.NoFrame)
        area.setWidget(widget)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        return area, layout

    def slider(self, layout, caption, minimum, maximum, getter, setter, suffix=""):
        title = QLabel(caption)
        value = QLabel("0")
        value.setObjectName("faint")
        value.setMinimumWidth(36)
        value.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        widget = QSlider(Qt.Orientation.Horizontal)
        widget.setRange(minimum, maximum)
        top = QHBoxLayout()
        top.addWidget(title)
        top.addStretch()
        top.addWidget(value)
        layout.addLayout(top)
        layout.addWidget(widget)

        def changed(number):
            value.setText(f"{number}{suffix}")
            if not self.syncing:
                setter(number)
                self.changed()

        widget.valueChanged.connect(changed)
        widget.mouseDoubleClickEvent = lambda event: widget.setValue(0 if minimum < 0 or minimum == 0 else minimum)
        self.controls.append((widget, getter, value, suffix))
        return widget

    def build_adjustments(self):
        self.controls = []
        area, layout = self.panel()
        groups = (("Luz", ("exposicion", "brillo", "contraste", "luces", "sombras")),
                  ("Color", ("saturacion", "intensidad", "calidez", "tinte")),
                  ("Detalle y efectos", ("nitidez", "claridad", "desenfoque", "desvanecer", "vineta", "grano")))
        names = {key: (name, low, high) for key, name, low, high in E.ADJUSTMENTS}
        for title, keys in groups:
            layout.addWidget(label(title.upper(), "caps"))
            for key in keys:
                name, low, high = names[key]
                self.slider(layout, name, low, high, lambda key=key: self.state["ajustes"][key],
                            lambda number, key=key: self.state["ajustes"].__setitem__(key, number))
        layout.addWidget(label("Doble clic en un control lo vuelve a cero.", "faint", True))
        layout.addStretch()
        return area

    def build_filters(self):
        area, layout = self.panel()
        grid = QGridLayout()
        grid.setSpacing(6)
        self.filter_group = QButtonGroup(self)
        self.filter_group.setExclusive(True)
        thumb = self.base.copy()
        thumb.thumbnail((104, 104))
        self.filter_buttons = {}
        for index, name in enumerate(E.FILTERS):
            tool = QToolButton()
            tool.setCheckable(True)
            tool.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
            tool.setIcon(QIcon(to_pixmap(E.apply_filter(thumb, name, thumb.width / self.original.width))))
            tool.setIconSize(QSize(92, 92))
            tool.setText(name)
            tool.setFixedSize(106, 126)
            tool.setStyleSheet("QToolButton{border-radius:10px;padding:3px;font-size:11px}"
                               "QToolButton:checked{background:#3b2f6b;border:1px solid #8b5cf6}")
            tool.clicked.connect(lambda checked=False, name=name: self.set_filter(name))
            self.filter_group.addButton(tool)
            self.filter_buttons[name] = tool
            grid.addWidget(tool, index // 3, index % 3)
        layout.addWidget(label("INTENSIDAD DEL FILTRO", "caps"))
        self.slider(layout, "Intensidad", 0, 100, lambda: self.state["filtro_fuerza"],
                    lambda number: self.state.__setitem__("filtro_fuerza", number), "%")
        layout.addLayout(grid)
        layout.addStretch()
        return area

    def build_crop(self):
        area, layout = self.panel()
        layout.addWidget(label("PROPORCIÓN", "caps"))
        grid = QGridLayout()
        grid.setSpacing(6)
        self.ratio_group = QButtonGroup(self)
        for index, name in enumerate(E.RATIOS):
            choice = QPushButton(name)
            choice.setCheckable(True)
            choice.setObjectName("ghost")
            choice.clicked.connect(lambda checked=False, name=name: self.set_ratio(name))
            self.ratio_group.addButton(choice)
            grid.addWidget(choice, index // 3, index % 3)
            if name == "Libre":
                choice.setChecked(True)
        layout.addLayout(grid)
        layout.addWidget(label("Arrastrá sobre la imagen para marcar el recorte; movelo o ajustá las esquinas.", "faint", True))
        clear = button("Quitar recorte", "clear", "ghost")
        clear.clicked.connect(self.clear_crop)
        layout.addWidget(clear)
        layout.addWidget(label("GIRAR Y VOLTEAR", "caps"))
        left = button("↺  Izquierda", None, "ghost", "Girar 90° a la izquierda")
        right = button("↻  Derecha", None, "ghost", "Girar 90° a la derecha")
        flip_h = button("⇋  Espejo", None, "ghost", "Voltear horizontal")
        flip_v = button("⇅  Vertical", None, "ghost", "Voltear vertical")
        left.clicked.connect(lambda: self.rotate(-90))
        right.clicked.connect(lambda: self.rotate(90))
        flip_h.clicked.connect(lambda: self.toggle("espejo_h"))
        flip_v.clicked.connect(lambda: self.toggle("espejo_v"))
        for pair in ((left, right), (flip_h, flip_v)):
            line = QHBoxLayout()
            for widget in pair:
                line.addWidget(widget)
            layout.addLayout(line)
        layout.addWidget(label("ENDEREZAR", "caps"))
        self.straighten = self.slider(layout, "Ángulo", -45, 45, lambda: int(self.state["enderezar"]),
                                      lambda number: self.state.__setitem__("enderezar", float(number)), "°")
        layout.addStretch()
        return area

    def build_size(self):
        area, layout = self.panel()
        self.size_now = label("", "muted", True)
        layout.addWidget(self.size_now)
        self.width_box, self.height_box = QSpinBox(), QSpinBox()
        for box in (self.width_box, self.height_box):
            box.setRange(1, 16384)
            box.setSuffix(" px")
        self.keep_ratio = QCheckBox("Mantener proporción")
        self.keep_ratio.setChecked(True)
        self.width_box.valueChanged.connect(lambda v: self.linked_size("w"))
        self.height_box.valueChanged.connect(lambda v: self.linked_size("h"))
        grid = QGridLayout()
        grid.addWidget(QLabel("Ancho"), 0, 0)
        grid.addWidget(self.width_box, 0, 1)
        grid.addWidget(QLabel("Alto"), 1, 0)
        grid.addWidget(self.height_box, 1, 1)
        layout.addLayout(grid)
        layout.addWidget(self.keep_ratio)
        presets = QGridLayout()
        for index, percent in enumerate((25, 50, 75, 100, 150, 200)):
            choice = button(f"{percent}%", None, "ghost")
            choice.clicked.connect(lambda checked=False, p=percent: self.size_percent(p))
            presets.addWidget(choice, index // 3, index % 3)
        layout.addLayout(presets)
        common = QComboBox()
        common.addItems(["Tamaños comunes…", "1024 de lado mayor", "1536 de lado mayor", "2048 de lado mayor",
                         "Fondo 1920 × 1080", "Fondo 2560 × 1440", "Celular 1080 × 1920", "Avatar 512 × 512"])
        common.activated.connect(lambda index: self.size_common(common.itemText(index)) or common.setCurrentIndex(0))
        layout.addWidget(common)
        apply = button("Aplicar tamaño", "check", "accent")
        original = button("Tamaño original", "refresh", "ghost")
        apply.clicked.connect(self.apply_size)
        original.clicked.connect(self.clear_size)
        line = QHBoxLayout()
        line.addWidget(apply)
        line.addWidget(original)
        layout.addLayout(line)
        layout.addWidget(label("Se redimensiona con Lanczos (alta calidad). Los tamaños fijos que no respetan la "
                               "proporción estiran la imagen: recortá antes con la misma proporción.", "faint", True))
        layout.addStretch()
        return area

    def build_text(self):
        area, layout = self.panel()
        layout.addWidget(label("TEXTO SOBRE LA IMAGEN", "caps"))
        self.text_edit = QLineEdit(placeholderText="Escribí un texto o firma")
        self.text_edit.textChanged.connect(lambda text: self.set_text("texto", text))
        layout.addWidget(self.text_edit)
        self.slider(layout, "Tamaño", 2, 30, lambda: self.state["texto"]["tamano"],
                    lambda number: self.state["texto"].__setitem__("tamano", number), "%")
        self.slider(layout, "Opacidad", 10, 100, lambda: self.state["texto"]["opacidad"],
                    lambda number: self.state["texto"].__setitem__("opacidad", number), "%")
        self.position = QComboBox()
        self.position.addItems(E.POSITIONS)
        self.position.currentTextChanged.connect(lambda text: self.set_text("posicion", text))
        layout.addWidget(QLabel("Posición"))
        layout.addWidget(self.position)
        self.text_color = button("Color del texto", None, "ghost")
        self.text_color.clicked.connect(lambda: self.pick_color("texto"))
        layout.addWidget(self.text_color)
        self.shadow = QCheckBox("Sombra")
        self.shadow.toggled.connect(lambda checked: self.set_text("sombra", checked))
        layout.addWidget(self.shadow)
        layout.addStretch()
        return area

    def build_frame(self):
        area, layout = self.panel()
        layout.addWidget(label("MARCO Y ESQUINAS", "caps"))
        self.slider(layout, "Grosor del marco", 0, 20, lambda: self.state["marco"]["ancho"],
                    lambda number: self.state["marco"].__setitem__("ancho", number), "%")
        self.slider(layout, "Esquinas redondeadas", 0, 100, lambda: self.state["marco"]["redondeo"],
                    lambda number: self.state["marco"].__setitem__("redondeo", number), "%")
        self.frame_color = button("Color del marco", None, "ghost")
        self.frame_color.clicked.connect(lambda: self.pick_color("marco"))
        layout.addWidget(self.frame_color)
        layout.addStretch()
        return area

    # Estado ----------------------------------------------------------------------------------------------------------
    def changed(self, now=False):
        self.render_timer.start(0 if now else 35)
        self.commit_timer.start()

    def commit(self):
        if self.state != self.history[self.index]:
            self.history = self.history[:self.index + 1] + [E.clone(self.state)]
            self.index += 1
        self.update_buttons()

    def undo(self):
        self.commit()
        if self.index > 0:
            self.index -= 1
            self.state = E.clone(self.history[self.index])
            self.sync_controls()
            self.refresh()

    def redo(self):
        if self.index < len(self.history) - 1:
            self.index += 1
            self.state = E.clone(self.history[self.index])
            self.sync_controls()
            self.refresh()

    def reset(self):
        self.state = E.new_state()
        self.sync_controls()
        self.changed(True)

    def update_buttons(self):
        self.undo_button.setEnabled(self.index > 0 or self.state != self.history[self.index])
        self.redo_button.setEnabled(self.index < len(self.history) - 1)

    def sync_controls(self):
        self.syncing = True
        for widget, getter, value, suffix in self.controls:
            widget.setValue(int(getter()))
            value.setText(f"{int(getter())}{suffix}")
        for name, tool in self.filter_buttons.items():
            tool.setChecked(name == self.state["filtro"])
        self.text_edit.setText(self.state["texto"]["texto"])
        self.position.setCurrentText(self.state["texto"]["posicion"])
        self.shadow.setChecked(self.state["texto"]["sombra"])
        for widget, color in ((self.text_color, self.state["texto"]["color"]), (self.frame_color, self.state["marco"]["color"])):
            widget.setStyleSheet(f"border-left:14px solid {color}")
        self.canvas.crop = self.state["recorte"]
        self.sync_size()
        self.syncing = False
        self.update_buttons()

    def set_filter(self, name):
        self.state["filtro"] = name
        if not self.state["filtro_fuerza"]:
            self.state["filtro_fuerza"] = 100
            self.sync_controls()
        self.changed(True)

    def set_text(self, key, value):
        if not self.syncing:
            self.state["texto"][key] = value
            self.changed()

    def pick_color(self, section):
        color = QColorDialog.getColor(QColor(self.state[section]["color"]), self, "Elegir color")
        if color.isValid():
            self.state[section]["color"] = color.name()
            self.sync_controls()
            self.changed(True)

    # Recorte y geometría ---------------------------------------------------------------------------------------------
    def tab_changed(self, index):
        self.canvas.crop_mode = self.tabs.tabText(index) == "Recortar"
        self.canvas.crop = self.state["recorte"]
        self.refresh()

    def crop_from_canvas(self):
        self.state["recorte"] = tuple(round(v, 5) for v in self.canvas.crop) if self.canvas.crop else None
        self.state["tamano"] = None
        self.sync_size()
        self.changed()

    def set_ratio(self, name):
        ratio = E.RATIOS[name]
        if ratio == "original":
            ratio = self.original.width / self.original.height
        geo = E.geometry(self.base, self.state, crop=False)
        self.canvas.ratio = ratio
        if ratio is None:
            return
        w, h = geo.size
        if w / h > ratio:
            fw, fh = (h * ratio) / w, 1.0
        else:
            fw, fh = 1.0, (w / ratio) / h
        self.canvas.crop = ((1 - fw) / 2, (1 - fh) / 2, (1 + fw) / 2, (1 + fh) / 2)
        self.crop_from_canvas()
        self.canvas.update()

    def clear_crop(self):
        self.canvas.crop = None
        self.crop_from_canvas()
        self.canvas.update()

    def rotate(self, degrees):
        self.state["rotacion"] = (self.state["rotacion"] + degrees) % 360
        self.state["recorte"] = None
        self.state["tamano"] = None
        self.sync_controls()
        self.changed(True)

    def toggle(self, key):
        self.state[key] = not self.state[key]
        self.state["recorte"] = None
        self.sync_controls()
        self.changed(True)

    # Tamaño ----------------------------------------------------------------------------------------------------------
    def sync_size(self):
        base = E.cropped_size(self.original.size, self.state)
        final = tuple(self.state["tamano"]) if self.state["tamano"] else base
        self.size_now.setText(f"Recorte: {base[0]} × {base[1]} px · Final: {final[0]} × {final[1]} px")
        self.size_label.setText(f"{self.original.width} × {self.original.height} → {final[0]} × {final[1]} px")
        self._sizing = True
        self.width_box.setValue(final[0])
        self.height_box.setValue(final[1])
        self._sizing = False

    def linked_size(self, which):
        if getattr(self, "_sizing", False) or not self.keep_ratio.isChecked():
            return
        base = E.cropped_size(self.original.size, self.state)
        self._sizing = True
        if which == "w":
            self.height_box.setValue(max(1, round(self.width_box.value() * base[1] / base[0])))
        else:
            self.width_box.setValue(max(1, round(self.height_box.value() * base[0] / base[1])))
        self._sizing = False

    def size_percent(self, percent):
        base = E.cropped_size(self.original.size, self.state)
        self.state["tamano"] = None if percent == 100 else (max(1, round(base[0] * percent / 100)), max(1, round(base[1] * percent / 100)))
        self.sync_size()
        self.changed(True)

    def size_common(self, text):
        base = E.cropped_size(self.original.size, self.state)
        if "lado mayor" in text:
            side = int(text.split()[0])
            factor = side / max(base)
            size = (round(base[0] * factor), round(base[1] * factor))
        elif "×" in text:
            numbers = [int(part) for part in text.replace("×", " ").split() if part.isdigit()]
            size = (numbers[0], numbers[1])
        else:
            return
        self.state["tamano"] = size
        self.sync_size()
        self.changed(True)

    def apply_size(self):
        self.state["tamano"] = (self.width_box.value(), self.height_box.value())
        self.sync_size()
        self.changed(True)

    def clear_size(self):
        self.state["tamano"] = None
        self.sync_size()
        self.changed(True)

    # Vista previa y guardado -----------------------------------------------------------------------------------------
    def set_compare(self, on):
        self.comparing = on
        self.refresh()

    def refresh(self):
        if self.comparing:
            image = self.base
        elif self.canvas.crop_mode:
            image = E.render(self.base, self.state, self.scale, crop=False)
        else:
            image = E.render(self.base, self.state, self.scale)
        self.canvas.pixmap = to_pixmap(image)
        self.canvas.update()
        self.update_buttons()

    def result(self):
        return E.render(self.original, self.state, 1.0)

    def write(self, target):
        image = self.result()
        suffix = target.suffix.lower()
        try:
            if suffix == ".png":
                meta = PngImagePlugin.PngInfo()
                for key, value in self.info.items():
                    if isinstance(value, str):
                        meta.add_text(key, value)
                image.save(target, pnginfo=meta)
            elif suffix in (".jpg", ".jpeg"):
                image.save(target, quality=95, subsampling=0)
            elif suffix == ".webp":
                image.save(target, quality=95)
            else:
                image.save(target)
        except OSError as error:
            QMessageBox.warning(self, "Guardar", f"No se pudo guardar la imagen.\n\n{error}")
            return False
        self.saved_path = target
        return True

    def save_copy(self):
        self.commit()
        counter = 1
        target = self.path.with_name(f"{self.path.stem}_editada{self.path.suffix}")
        while target.exists():
            counter += 1
            target = self.path.with_name(f"{self.path.stem}_editada_{counter}{self.path.suffix}")
        if self.write(target):
            self.accept()

    def save_replace(self):
        self.commit()
        answer = QMessageBox.question(self, "Reemplazar original",
                                      f"¿Sobrescribir «{self.path.name}» con la versión editada? No se puede deshacer.",
                                      QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                      QMessageBox.StandardButton.No)
        if answer == QMessageBox.StandardButton.Yes and self.write(self.path):
            self.accept()

    def reject(self):
        if self.state != E.new_state():
            answer = QMessageBox.question(self, "Descartar cambios", "¿Cerrar el editor sin guardar los cambios?",
                                          QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                          QMessageBox.StandardButton.No)
            if answer != QMessageBox.StandardButton.Yes:
                return
        super().reject()


def open_editor(parent, path):
    """Abre el editor. Devuelve la ruta guardada (copia u original) o None."""
    if not path or not Path(path).is_file():
        return None
    try:
        dialog = ImageEditor(path, parent)
    except OSError as error:
        QMessageBox.warning(parent, "Editor", f"No se pudo abrir la imagen.\n\n{error}")
        return None
    dialog.exec()
    return dialog.saved_path
