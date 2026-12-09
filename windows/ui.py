"""Piezas visuales compartidas por las páginas."""
import math
import time

from PySide6.QtCore import (QEasingCurve, QParallelAnimationGroup, QPoint, QPropertyAnimation, QRect, QRectF, QSize,
                            Qt, QTimer, QVariantAnimation, Signal)
from PySide6.QtGui import (QBrush, QColor, QFont, QImage, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap,
                           QConicalGradient, QRadialGradient)
from PySide6.QtWidgets import (QButtonGroup, QFrame, QHBoxLayout, QLabel, QLayout, QPushButton,
                               QScrollArea, QSizePolicy, QVBoxLayout, QWidget, QWidgetItem)

from windows.tema import ACCENT, ACCENT_2, ARTE, CYAN, ERROR, FAINT, ICON_FALLBACK, ICON_FONT, OK, WARN

ICONS = {
    "crear": "", "personajes": "", "escena": "", "galeria": "",
    "entrenar": "", "motor": "", "ajustes": "", "play": "", "pause": "", "stop": "",
    "refresh": "", "folder": "", "copy": "", "delete": "", "add": "",
    "save": "", "shuffle": "", "clear": "", "search": "", "open": "",
    "power": "", "phone": "", "dice": "", "spark": "", "tray": "",
    "info": "", "back": "", "download": "", "edit": "", "control": "", "image": "", "check": "",
}


def icon_style(size):
    return f'font-family: "{ICON_FONT}", "{ICON_FALLBACK}"; font-size: {size}pt;'


def glyph(name, size=12, color=None):
    label = QLabel(ICONS.get(name, name))
    label.setStyleSheet(icon_style(size) + (f" color: {color};" if color else ""))
    label.setAlignment(Qt.AlignmentFlag.AlignCenter)
    return label


def button(text, icon=None, kind=None, tip=None):
    widget = QPushButton(text)
    if icon:
        widget.setIcon(glyph_icon(ICONS[icon]))
        widget.setIconSize(QSize(16, 16))
    if kind:
        widget.setObjectName(kind)
    if tip:
        widget.setToolTip(tip)
    widget.setCursor(Qt.CursorShape.PointingHandCursor)
    return widget


_icon_cache = {}


def glyph_icon(char, color="#f0f0f7", size=32):
    from PySide6.QtGui import QFont, QIcon
    key = (char, color, size)
    if key not in _icon_cache:
        pixmap = QPixmap(size, size)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        font = QFont()
        font.setFamilies([ICON_FONT, ICON_FALLBACK])
        font.setPixelSize(int(size * 0.72))
        painter.setFont(font)
        painter.setPen(QColor(color))
        painter.drawText(QRect(0, 0, size, size), Qt.AlignmentFlag.AlignCenter, char)
        painter.end()
        icon = QIcon(pixmap)
        disabled = QPixmap(size, size)
        disabled.fill(Qt.GlobalColor.transparent)
        painter = QPainter(disabled)
        painter.setFont(font)
        painter.setPen(QColor(FAINT))
        painter.drawText(QRect(0, 0, size, size), Qt.AlignmentFlag.AlignCenter, char)
        painter.end()
        icon.addPixmap(disabled, QIcon.Mode.Disabled)
        _icon_cache[key] = icon
    return _icon_cache[key]


def label(text, kind=None, wrap=False):
    widget = QLabel(text)
    if kind:
        widget.setObjectName(kind)
    widget.setWordWrap(wrap)
    return widget


def divider():
    line = QFrame()
    line.setObjectName("divider")
    return line


class Card(QFrame):
    def __init__(self, title=None, subtitle=None, icon=None, margins=18, spacing=10):
        super().__init__()
        self.setObjectName("card")
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(margins, margins - 2, margins, margins)
        self.body.setSpacing(spacing)
        self.header = None
        if title:
            self.header = QHBoxLayout()
            self.header.setSpacing(8)
            if icon:
                self.header.addWidget(glyph(icon, 12, ACCENT))
            self.title = label(title, "h2")
            self.header.addWidget(self.title)
            self.header.addStretch()
            self.body.addLayout(self.header)
            if subtitle:
                self.subtitle = label(subtitle, "muted", True)
                self.body.addWidget(self.subtitle)

    def add(self, widget, stretch=0):
        if isinstance(widget, QLayout):
            self.body.addLayout(widget, stretch)
        else:
            self.body.addWidget(widget, stretch)
        return widget


def row(*widgets, spacing=8, stretch_last=False, margins=0, grow=None):
    layout = QHBoxLayout()
    layout.setSpacing(spacing)
    layout.setContentsMargins(margins, margins, margins, margins)
    for widget in widgets:
        if widget is None:
            layout.addStretch()
        elif isinstance(widget, QLayout):
            layout.addLayout(widget)
        else:
            layout.addWidget(widget)
    if stretch_last:
        layout.addStretch()
    if grow is not None:
        layout.setStretch(grow, 1)
    return layout


def field(caption, widget, hint=None):
    box = QVBoxLayout()
    box.setSpacing(5)
    box.addWidget(label(caption.upper(), "caps"))
    if isinstance(widget, QLayout):
        box.addLayout(widget)
    else:
        box.addWidget(widget)
    if hint:
        box.addWidget(label(hint, "faint", True))
    return box


class HeaderLayout(QLayout):
    """Título a la izquierda y acciones a la derecha; si la ventana es angosta, las acciones bajan debajo del
    título y se reparten en filas, así el encabezado nunca obliga a una barra horizontal."""
    TEXT_MIN = 280

    def __init__(self, text, actions):
        super().__init__()
        self.setContentsMargins(0, 0, 0, 0)
        self.gap = 10
        self.text, self.actions = text, list(actions)
        for widget in [text] + self.actions:
            self.addChildWidget(widget)
        self.entries = [QWidgetItem(text)] + [QWidgetItem(action) for action in self.actions]

    def addItem(self, item):
        self.entries.append(item)

    def count(self):
        return len(self.entries)

    def itemAt(self, index):
        return self.entries[index] if 0 <= index < len(self.entries) else None

    def takeAt(self, index):
        return self.entries.pop(index) if 0 <= index < len(self.entries) else None

    def expandingDirections(self):
        return Qt.Orientation.Horizontal

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, width):
        return self.arrange(QRect(0, 0, width, 0), True)

    def setGeometry(self, rect):
        super().setGeometry(rect)
        self.arrange(rect, False)

    def visible_actions(self):
        return [item for item in self.entries[1:] if not item.isEmpty()]

    def sizeHint(self):
        items = self.visible_actions()
        width = self.text.sizeHint().width() + sum(item.sizeHint().width() + self.gap for item in items)
        return QSize(width, self.heightForWidth(width))

    def minimumSize(self):
        widths = [self.text.minimumSizeHint().width()] + [item.minimumSize().width() for item in self.visible_actions()]
        return QSize(max(widths), self.heightForWidth(max(widths)))

    def arrange(self, rect, test):
        items = self.visible_actions()
        hints = [item.sizeHint() for item in items]
        row_width = sum(hint.width() for hint in hints) + self.gap * max(0, len(hints) - 1)
        side = not items or rect.width() >= self.TEXT_MIN + self.gap + row_width
        text_width = rect.width() - (row_width + self.gap if items and side else 0)
        text_height = self.text.heightForWidth(text_width) if self.text.hasHeightForWidth() else -1
        text_height = max(text_height, self.text.sizeHint().height())
        if not test:
            self.text.setGeometry(QRect(rect.x(), rect.y(), text_width, text_height))
        if side:
            line = max([hint.height() for hint in hints] or [0])
            total = max(text_height, line)
            x = rect.right() + 1 - row_width
            for item, hint in zip(items, hints):
                if not test:
                    item.setGeometry(QRect(QPoint(x, rect.y() + total - hint.height()), hint))
                x += hint.width() + self.gap
            return total
        x, y, line = rect.x(), rect.y() + text_height + self.gap, 0
        for item, hint in zip(items, hints):
            width = min(hint.width(), rect.width())
            if x + width > rect.right() + 1 and line > 0:
                x, y, line = rect.x(), y + line + 8, 0
            if not test:
                item.setGeometry(QRect(QPoint(x, y), QSize(width, hint.height())))
            x += width + self.gap
            line = max(line, hint.height())
        return y + line - rect.y()


def breakable(path):
    """Ruta que puede partirse en renglones después de cada barra (una carpeta larga no ensancha la página)."""
    return str(path).replace("\\", "\\​").replace("/", "/​")


def page_header(title, subtitle, *actions):
    box = QWidget()
    text = QVBoxLayout(box)
    text.setContentsMargins(0, 0, 0, 0)
    text.setSpacing(2)
    text.addWidget(label(title, "h1"))
    subtitle_label = label(subtitle, "muted", True)
    text.addWidget(subtitle_label)
    layout = HeaderLayout(box, actions)
    layout.subtitle = subtitle_label
    return layout


def scroll(widget):
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setFrameShape(QFrame.Shape.NoFrame)
    # Con la ventana angosta, una fila que no entra muestra una barra en lugar de quedar cortada.
    area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
    area.setWidget(widget)
    return area


class Page(QWidget):
    """Página con márgenes comunes."""

    def __init__(self):
        super().__init__()
        self.setObjectName("page")
        self.layout_ = QVBoxLayout(self)
        self.layout_.setContentsMargins(28, 24, 28, 22)
        self.layout_.setSpacing(18)


class Dot(QWidget):
    COLORS = {"ok": OK, "warn": WARN, "error": ERROR, "off": FAINT, "busy": CYAN}

    def __init__(self, size=10):
        super().__init__()
        self.setFixedSize(size + 6, size + 6)
        self.size_ = size
        self.color = QColor(FAINT)

    def set_state(self, state):
        self.color = QColor(self.COLORS.get(state, FAINT))
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        glow = QColor(self.color)
        glow.setAlpha(60)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(glow)
        painter.drawEllipse(QRectF(0, 0, self.width(), self.height()))
        painter.setBrush(self.color)
        offset = (self.width() - self.size_) / 2
        painter.drawEllipse(QRectF(offset, offset, self.size_, self.size_))


def avatar(size):
    """Retrato circular del logo con aro en degradado y halo celeste, como en la APK."""
    source = QImage(str(ARTE / "logo.png"))
    face = source.copy(QRect(105, 15, 250, 250)) if not source.isNull() else QImage()
    scale = 2
    full = size * scale
    pixmap = QPixmap(full, full)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    halo = QColor(CYAN)
    for step in range(6):
        halo.setAlpha(18 - step * 3)
        painter.setPen(QPen(halo, 2 * scale))
        inset = step * 1.5 * scale
        painter.drawEllipse(QRectF(inset, inset, full - 2 * inset, full - 2 * inset))
    ring = 4 * scale
    inner = QRectF(ring + 3 * scale, ring + 3 * scale, full - 2 * (ring + 3 * scale), full - 2 * (ring + 3 * scale))
    gradient = QLinearGradient(0, 0, full, full)
    gradient.setColorAt(0, QColor(ACCENT))
    gradient.setColorAt(1, QColor(ACCENT_2))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QBrush(gradient))
    painter.drawEllipse(inner.adjusted(-ring / 2, -ring / 2, ring / 2, ring / 2))
    path = QPainterPath()
    path.addEllipse(inner)
    painter.setClipPath(path)
    painter.fillRect(inner, QColor("#20203a"))
    if not face.isNull():
        painter.drawImage(inner, face)
    painter.end()
    pixmap.setDevicePixelRatio(scale)
    return pixmap


class FlowLayout(QLayout):
    def __init__(self, parent=None, spacing=6):
        super().__init__(parent)
        self.items = []
        self.gap = spacing
        self.setContentsMargins(0, 0, 0, 0)

    def addItem(self, item):
        self.items.append(item)

    def count(self):
        return len(self.items)

    def itemAt(self, index):
        return self.items[index] if 0 <= index < len(self.items) else None

    def takeAt(self, index):
        return self.items.pop(index) if 0 <= index < len(self.items) else None

    def expandingDirections(self):
        return Qt.Orientation(0)

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, width):
        return self.arrange(QRect(0, 0, width, 0), True)

    def setGeometry(self, rect):
        super().setGeometry(rect)
        self.arrange(rect, False)

    def sizeHint(self):
        return self.minimumSize()

    def minimumSize(self):
        size = QSize()
        for item in self.items:
            size = size.expandedTo(item.minimumSize())
        return size

    def arrange(self, rect, test):
        x, y, line = rect.x(), rect.y(), 0
        for item in self.items:
            hint = item.sizeHint()
            if x + hint.width() > rect.right() + 1 and line > 0:
                x, y, line = rect.x(), y + line + self.gap, 0
            if not test:
                item.setGeometry(QRect(QPoint(x, y), hint))
            x += hint.width() + self.gap
            line = max(line, hint.height())
        return y + line - rect.y()


class ChipGroup(QWidget):
    """Opciones como píldoras; un segundo clic sobre la elegida la deja libre."""
    changed = Signal(str)

    def __init__(self, options, exclusive=True):
        super().__init__()
        self.flow = FlowLayout(self, 7)
        self.group = QButtonGroup(self)
        self.group.setExclusive(False)
        self.exclusive = exclusive
        self.buttons = {}
        for value, text in options:
            chip = QPushButton(text)
            chip.setObjectName("chip")
            chip.setCheckable(True)
            chip.setCursor(Qt.CursorShape.PointingHandCursor)
            chip.setProperty("value", value)
            self.group.addButton(chip)
            self.flow.addWidget(chip)
            self.buttons[value] = chip
        self.group.buttonClicked.connect(self.clicked)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred)

    def clicked(self, chip):
        if self.exclusive and chip.isChecked():
            for other in self.buttons.values():
                if other is not chip:
                    other.setChecked(False)
        self.changed.emit(self.value())

    def value(self):
        return next((value for value, chip in self.buttons.items() if chip.isChecked()), "")

    def set_value(self, value):
        for key, chip in self.buttons.items():
            chip.setChecked(key == value)


ANIMATION_STYLES = (
    ("aurora", "Aurora", "Color difuminado que deriva; la imagen pasa de borrosa a nítida."),
    ("orbita", "Órbita neón", "Anillos de neón que giran; la imagen crece con un halo."),
    ("particulas", "Partículas", "Polvo de estrellas que converge; la imagen se revela en diagonal."),
    ("minimal", "Minimalista", "Brillo gris suave; la imagen aparece con un fundido."),
    ("ninguna", "Sin animación", "Sin movimiento: cambios inmediatos."),
)
ANIMATION = {"estilo": "aurora"}


def set_animation_style(style):
    ANIMATION["estilo"] = style if style in {key for key, _, _ in ANIMATION_STYLES} else "aurora"


def fade_in(widget, duration=280, offset=16):
    """Transición de página: aparece desde abajo con un fundido; al terminar quita el efecto."""
    if ANIMATION["estilo"] == "ninguna":
        return
    from PySide6.QtWidgets import QGraphicsOpacityEffect
    previous = getattr(widget, "_page_animation", None)
    if previous is not None:
        previous.stop()
    effect = QGraphicsOpacityEffect(widget)
    effect.setOpacity(0.0)
    widget.setGraphicsEffect(effect)
    end = widget.pos()
    group = QParallelAnimationGroup(widget)
    fade = QPropertyAnimation(effect, b"opacity", group)
    fade.setDuration(duration)
    fade.setStartValue(0.0)
    fade.setEndValue(1.0)
    fade.setEasingCurve(QEasingCurve.Type.OutCubic)
    slide = QPropertyAnimation(widget, b"pos", group)
    slide.setDuration(duration + 60)
    slide.setStartValue(end + QPoint(0, offset))
    slide.setEndValue(end)
    slide.setEasingCurve(QEasingCurve.Type.OutCubic)
    group.addAnimation(fade)
    group.addAnimation(slide)

    def done():
        widget.setGraphicsEffect(None)
        widget.move(end)
        widget._page_animation = None

    group.finished.connect(done)
    widget._page_animation = group
    group.start()


class GeneratingOverlay(QWidget):
    """Capa mientras se genera: brillo que recorre el lienzo, aura que respira, órbita de puntos y avance del lote."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.ratio = 0.75
        self.title = "Generando…"
        self.detail = ""
        self.fraction = None
        self.started = time.monotonic()
        self.opacity = 0.0
        self.timer = QTimer(self, interval=16)
        self.timer.setTimerType(Qt.TimerType.PreciseTimer)   # sin saltos de ±5 ms entre cuadros
        self.timer.timeout.connect(self.update)
        self.shown_fraction = 0.0
        self.last_paint = time.monotonic()
        self._buffer = None
        self._glow = None
        self.fade = QVariantAnimation(self, duration=320, easingCurve=QEasingCurve.Type.OutCubic)
        self.fade.valueChanged.connect(self._set_opacity)
        self.fade.finished.connect(self._faded)
        self.hide()

    def _set_opacity(self, value):
        self.opacity = float(value)
        self.update()

    def _faded(self):
        if self.opacity <= 0.01:
            self.timer.stop()
            self.hide()

    def start(self):
        if not self.isVisible() or self.opacity < 1:
            if not self.isVisible():
                self.started = time.monotonic()
                self.shown_fraction = 0.0
            self.show()
            self.raise_()
            self.timer.start()
            self.fade.stop()
            self.fade.setStartValue(self.opacity)
            self.fade.setEndValue(1.0)
            self.fade.start()

    def finish(self):
        if self.isVisible():
            self.fade.stop()
            self.fade.setStartValue(self.opacity)
            self.fade.setEndValue(0.0)
            self.fade.start()

    def set_progress(self, title, detail="", fraction=None, ratio=None):
        self.title, self.detail, self.fraction = title, detail, fraction
        if ratio:
            self.ratio = ratio
        self.update()

    def paintEvent(self, event):
        if self.opacity <= 0:
            return
        style = ANIMATION["estilo"]
        now = time.monotonic()
        t = 0.0 if style == "ninguna" else now - self.started
        # La barra del lote se desliza hacia el valor nuevo en vez de saltar.
        step = min(1.0, (now - self.last_paint) * 7)
        self.last_paint = now
        if self.fraction is not None:
            self.shown_fraction += (self.fraction - self.shown_fraction) * step
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setOpacity(self.opacity)
        # Ocupa todo el cuadro del lienzo (deja solo el margen del brillo exterior).
        box = QRectF(self.rect()).adjusted(10, 10, -10, -10)
        path = QPainterPath()
        path.addRoundedRect(box, 18, 18)
        angle = (t * 72) % 360
        if style in ("aurora", "orbita"):
            self._outer_glow(painter, box, angle, strong=style == "orbita")
        painter.fillPath(path, QColor(10, 9, 20, 235))
        painter.setClipPath(path)
        {"aurora": self._aurora, "orbita": self._orbit, "particulas": self._particles,
         "minimal": self._minimal}.get(style, lambda *args: None)(painter, box, t)
        painter.setClipping(False)
        if style == "minimal" or style == "ninguna":
            painter.setPen(QPen(QColor(255, 255, 255, 40), 1))
        else:
            cone = QConicalGradient(box.center(), angle)
            for stop, color in ((0.0, (196, 167, 255)), (0.33, (103, 232, 249)), (0.66, (244, 114, 182)),
                                (1.0, (196, 167, 255))):
                cone.setColorAt(stop, QColor(*color, 235))
            painter.setPen(QPen(QBrush(cone), 1.6))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(path)
        self._pill(painter, box, t, style)

    @staticmethod
    def _cone(center, angle, alpha):
        cone = QConicalGradient(center, angle)
        for stop, color in ((0.0, (139, 92, 246)), (0.33, (34, 211, 238)), (0.66, (236, 72, 153)), (1.0, (139, 92, 246))):
            cone.setColorAt(stop, QColor(*color, alpha))
        return cone

    def _outer_glow(self, painter, box, angle, strong=False):
        """Resplandor de colores alrededor del cuadro, dibujado a 1/4 de resolución (es difuso: no se nota y es mucho más
        liviano que tres rellenos cónicos a tamaño completo)."""
        q = 4.0
        outer = box.adjusted(-18, -18, 18, 18)
        w, h = max(1, int(outer.width() / q)), max(1, int(outer.height() / q))
        if self._glow is None or self._glow.width() != w or self._glow.height() != h:
            self._glow = QImage(w, h, QImage.Format.Format_ARGB32_Premultiplied)
        self._glow.fill(Qt.GlobalColor.transparent)
        small = QPainter(self._glow)
        small.setRenderHint(QPainter.RenderHint.Antialiasing)
        small.scale(1 / q, 1 / q)
        small.translate(-outer.left(), -outer.top())
        for spread, alpha in ((16, 30), (9, 52), (3, 100)) if strong else ((14, 22), (8, 40), (3, 80)):
            glow = QPainterPath()
            glow.addRoundedRect(box.adjusted(-spread, -spread, spread, spread), 18 + spread, 18 + spread)
            small.fillPath(glow, self._cone(box.center(), angle, alpha))
        small.end()
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.drawImage(outer, self._glow)

    @staticmethod
    def _shine(painter, box, t, speed=0.45, alpha=30):
        sweep = (t * speed) % 1.7 - 0.35
        x = box.left() + sweep * (box.width() + box.height())
        shine = QLinearGradient(QPoint(int(x - box.height()), int(box.bottom())), QPoint(int(x), int(box.top())))
        shine.setColorAt(0.0, QColor(255, 255, 255, 0))
        shine.setColorAt(0.5, QColor(255, 255, 255, alpha))
        shine.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.fillRect(box, shine)

    def _aurora(self, painter, box, t):
        """Malla de color (a 1/4 de resolución: es difusa y cuesta 16 veces menos), halo que gira, núcleo que respira
        y estrellas que titilan."""
        w, h = max(1, int(box.width() / 4)), max(1, int(box.height() / 4))
        if self._buffer is None or self._buffer.width() != w or self._buffer.height() != h:
            self._buffer = QImage(w, h, QImage.Format.Format_ARGB32_Premultiplied)
        self._buffer.fill(QColor(10, 9, 20))
        small = QPainter(self._buffer)
        blobs = (((139, 92, 246), 0.55, 0.31, 0.0), ((236, 72, 153), 0.47, 0.43, 1.9),
                 ((34, 211, 238), 0.39, 0.27, 3.7), ((99, 102, 241), 0.61, 0.37, 5.1))
        rect = QRectF(0, 0, w, h)
        for color, size, speed, phase in blobs:
            cx = w / 2 + math.sin(t * speed * 2.1 + phase) * w * 0.32
            cy = h / 2 + math.cos(t * speed * 1.7 + phase * 1.3) * h * 0.30
            gradient = QRadialGradient(QPoint(int(cx), int(cy)), max(w, h) * size)
            gradient.setColorAt(0.0, QColor(*color, 150))
            gradient.setColorAt(0.45, QColor(*color, 55))
            gradient.setColorAt(1.0, QColor(*color, 0))
            small.fillRect(rect, gradient)
        small.fillRect(rect, QColor(10, 9, 20, 60))
        small.end()
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.drawImage(box, self._buffer)
        self._shine(painter, box, t)
        # Halo y núcleo en el espacio libre sobre la píldora.
        free_h = box.height() - min(170.0, box.height() * 0.3)
        center = QPoint(int(box.center().x()), int(box.top() + free_h / 2))
        side = min(box.width(), free_h)
        radius = side * 0.30
        ring = QRectF(center.x() - radius, center.y() - radius, radius * 2, radius * 2)
        angle = (t * 65) % 360
        cone = QConicalGradient(center, angle)
        for stop, color in ((0.0, (167, 139, 250, 0)), (0.18, (167, 139, 250, 230)), (0.32, (167, 139, 250, 0)),
                            (0.52, (236, 72, 153, 200)), (0.66, (236, 72, 153, 0)), (0.84, (34, 211, 238, 200)),
                            (1.0, (34, 211, 238, 0))):
            cone.setColorAt(stop, QColor(*color))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        for width, alpha in ((12.0, 0.22), (3.2, 1.0)):
            painter.setOpacity(self.opacity * alpha)
            pen = QPen(QBrush(cone), width)
            painter.setPen(pen)
            painter.drawEllipse(ring)
        painter.setOpacity(self.opacity)
        breathe = 0.5 + 0.5 * math.sin(t * 2.25)
        core = QRadialGradient(center, side * (0.13 + 0.04 * breathe))
        core.setColorAt(0.0, QColor(255, 255, 255, int(200 + 50 * breathe)))
        core.setColorAt(0.25, QColor(196, 167, 255, int(120 + 60 * breathe)))
        core.setColorAt(0.6, QColor(139, 92, 246, 40))
        core.setColorAt(1.0, QColor(139, 92, 246, 0))
        painter.fillRect(box, core)
        self._sparkles(painter, box, t)

    def _sparkles(self, painter, box, t):
        """Estrellas de cuatro puntas que aparecen, giran un poco y se apagan."""
        for i in range(18):
            seed = i * 97.13
            px = box.left() + (math.sin(seed) * 0.5 + 0.5) * box.width()
            py = box.top() + (math.cos(seed * 1.7) * 0.5 + 0.5) * (box.height() - 90)
            life = (t / (1.8 + (i % 5) * 0.45) + (seed % 1.0)) % 1.0
            glow = math.sin(life * math.pi) ** 2
            if glow < 0.03:
                continue
            size = (3.0 + (i % 4) * 1.6) * (0.35 + 0.65 * glow)
            painter.save()
            painter.translate(px, py)
            painter.rotate(life * 90)
            pen = QPen(QColor(255, 255, 255, int(230 * glow)), 1.3)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(pen)
            painter.drawLine(QPoint(int(-size), 0), QPoint(int(size), 0))
            painter.drawLine(QPoint(0, int(-size)), QPoint(0, int(size)))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(255, 255, 255, int(255 * glow)))
            painter.drawEllipse(QRectF(-1.3, -1.3, 2.6, 2.6))
            painter.restore()

    def _orbit(self, painter, box, t):
        """Órbita neón: anillos que giran en sentidos opuestos alrededor de un núcleo que late."""
        # Centrada en el espacio libre sobre la píldora, con tamaño según el lado más corto: entra en cualquier cuadro.
        free_h = box.height() - min(170.0, box.height() * 0.3)
        center = QPoint(int(box.center().x()), int(box.top() + free_h / 2))
        side = min(box.width(), free_h)
        breathe = 0.5 + 0.5 * math.sin(t * 2.2)
        core = QRadialGradient(center, side * (0.36 + 0.06 * breathe))
        core.setColorAt(0, QColor(139, 92, 246, int(120 + 70 * breathe)))
        core.setColorAt(0.5, QColor(236, 72, 153, 40))
        core.setColorAt(1, QColor(0, 0, 0, 0))
        painter.fillRect(box, core)
        base = side * 0.19
        for ring, (speed, width, alpha) in enumerate(((1.0, 3.0, 230), (-0.7, 2.0, 160), (0.45, 1.2, 110))):
            radius = base * (1 + ring * 0.55)
            arc = QRectF(center.x() - radius, center.y() - radius, radius * 2, radius * 2)
            pen = QPen(QBrush(self._cone(center, (t * 120 * speed) % 360, alpha)), width)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(pen)
            start = int((t * 140 * speed) % 360 * 16)
            painter.drawArc(arc, start, 250 * 16)
        painter.setPen(Qt.PenStyle.NoPen)
        for i in range(10):
            phase = t * 2.6 - i * 0.35
            size = 6.5 - i * 0.5
            point = center + QPoint(int(math.cos(phase) * base * 2.1), int(math.sin(phase) * base * 2.1))
            color = QColor(196, 167, 255) if i % 2 == 0 else QColor(103, 232, 249)
            color.setAlpha(int(255 * (1 - i / 10)))
            painter.setBrush(color)
            painter.drawEllipse(QRectF(point.x() - size / 2, point.y() - size / 2, size, size))
        self._sparkles(painter, box, t)

    def _particles(self, painter, box, t):
        """Partículas: polvo de estrellas que converge hacia el centro y se condensa en un brillo."""
        center = box.center()
        glow = QRadialGradient(center, min(box.width(), box.height()) * 0.35)
        glow.setColorAt(0, QColor(167, 139, 250, 120))
        glow.setColorAt(1, QColor(0, 0, 0, 0))
        painter.fillRect(box, glow)
        painter.setPen(Qt.PenStyle.NoPen)
        reach = math.hypot(box.width(), box.height()) / 2
        for i in range(90):
            seed = i * 12.9898
            direction = (math.sin(seed) * 43758.5453) % (2 * math.pi)
            life = (t * (0.18 + (i % 7) * 0.025) + (i * 0.137)) % 1.0
            distance = reach * (1 - life) ** 1.6
            x = center.x() + math.cos(direction) * distance
            y = center.y() + math.sin(direction) * distance
            size = 1.0 + 2.4 * life
            palette = ((196, 167, 255), (103, 232, 249), (244, 114, 182))[i % 3]
            painter.setBrush(QColor(*palette, int(220 * math.sin(life * math.pi))))
            painter.drawEllipse(QRectF(x - size / 2, y - size / 2, size, size))
        pulse = 0.5 + 0.5 * math.sin(t * 3)
        painter.setBrush(QColor(255, 255, 255, int(120 + 100 * pulse)))
        painter.drawEllipse(QRectF(center.x() - 3 - pulse * 2, center.y() - 3 - pulse * 2, 6 + pulse * 4, 6 + pulse * 4))

    def _minimal(self, painter, box, t):
        """Minimalista: lienzo gris con un brillo suave que lo recorre (esqueleto de carga)."""
        painter.fillRect(box, QColor(30, 30, 44))
        self._shine(painter, box, t, speed=0.6, alpha=26)

    def _pill(self, painter, box, t, style):
        # La píldora crece con el cuadro: en una ventana grande, texto y barra más grandes.
        scale = max(1.0, min(1.6, min(box.width(), box.height()) / 520))
        font = QFont(self.font())
        font.setPointSizeF(font.pointSizeF() * 1.15 * scale)
        font.setBold(True)
        width = max(200.0, min(box.width() - 40, 300.0 * scale))
        height = 70 * scale
        pill = QRectF(box.center().x() - width / 2, box.bottom() - height - 24 * scale, width, height)
        pill_path = QPainterPath()
        pill_path.addRoundedRect(pill, 16, 16)
        painter.fillPath(pill_path, QColor(8, 8, 16, 170))
        painter.setPen(QPen(QColor(255, 255, 255, 30), 1))
        painter.drawPath(pill_path)
        dots = "" if style == "ninguna" else " " + "".join("•" if int(t * 3) % 3 >= i else "·" for i in range(3))
        painter.setFont(font)
        painter.setPen(QColor("#f4f2ff"))
        painter.drawText(QRectF(pill.left(), pill.top() + 8 * scale, pill.width(), 26 * scale), Qt.AlignmentFlag.AlignCenter,
                         self.title.rstrip("…") + dots)
        painter.setFont(self.font())
        bar = QRectF(pill.left() + 18 * scale, pill.top() + 44 * scale, pill.width() - 36 * scale, 5 * scale)
        track = QPainterPath()
        track.addRoundedRect(bar, 2.5, 2.5)
        painter.fillPath(track, QColor(255, 255, 255, 26))
        if self.fraction is None:
            position = (math.sin(t * 1.8) * 0.5 + 0.5) * (bar.width() * 0.65)
            filled = QRectF(bar.left() + position, bar.top(), bar.width() * 0.35, bar.height())
        else:
            filled = QRectF(bar.left(), bar.top(), max(8.0, bar.width() * self.shown_fraction), bar.height())
        fill = QPainterPath()
        fill.addRoundedRect(filled, 2.5, 2.5)
        gradient = QLinearGradient(filled.topLeft(), filled.topRight())
        gradient.setColorAt(0, QColor(139, 92, 246))
        gradient.setColorAt(0.5, QColor(34, 211, 238))
        gradient.setColorAt(1, QColor(236, 72, 153))
        painter.fillPath(fill, gradient)


class ImageView(QWidget):
    """Muestra un QPixmap ajustado al espacio, con esquinas redondeadas; las imágenes nuevas aparecen animadas.
    Con arrows=True dibuja flechas a los costados que emiten step(-1 / +1)."""
    step = Signal(int)

    def __init__(self, placeholder="", arrows=False):
        super().__init__()
        self.arrows = arrows
        self.hover = 0
        self.can_step = (True, True)
        self.setMouseTracking(arrows)
        self.pixmap = None
        self.blurred = None
        self.placeholder = placeholder
        self.reveal = 1.0
        self._scaled = None
        self.previous = None
        self.slide = 0
        self.reveal_animation = QVariantAnimation(self, startValue=0.0, endValue=1.0)
        self.reveal_animation.valueChanged.connect(self._set_reveal)
        self.sparkles = False
        self.twinkle = QTimer(self, interval=50)
        self.twinkle.timeout.connect(self.update)
        self.setMinimumSize(200, 200)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def _set_reveal(self, value):
        self.reveal = float(value)
        self.update()

    def set_pixmap(self, pixmap, animate=False, duration=1100, slide=0):
        """animate: aparición de una imagen nueva. slide=±1: pase lateral desde la imagen anterior."""
        previous = self._display() if slide and self.pixmap is not None else None
        self.pixmap = pixmap if pixmap and not pixmap.isNull() else None
        self.blurred = None
        self._scaled = None
        self.reveal_animation.stop()
        quiet = ANIMATION["estilo"] == "ninguna"
        if previous is not None and self.pixmap is not None and not quiet:
            self.previous, self.slide = previous, slide
            self.reveal = 0.0
            self.reveal_animation.setDuration(380)
            self.reveal_animation.setEasingCurve(QEasingCurve.Type.OutQuart)
            self.reveal_animation.start()
        elif animate and self.pixmap is not None and not quiet:
            self.previous, self.slide = None, 0
            self.reveal = 0.0
            self.reveal_animation.setDuration(duration)
            self.reveal_animation.setEasingCurve(QEasingCurve.Type.OutCubic)
            self.reveal_animation.start()
        else:
            self.previous, self.slide = None, 0
            self.reveal = 1.0
        self.update()

    def _display(self):
        """La imagen ya escalada al tamaño en pantalla (se calcula una vez por tamaño, no en cada cuadro)."""
        if self.pixmap is None:
            return None
        ratio = self.devicePixelRatioF()
        size = self.pixmap.size().scaled(self.size() * ratio, Qt.AspectRatioMode.KeepAspectRatio)
        key = (self.pixmap.cacheKey(), size.width(), size.height())
        if self._scaled is None or self._scaled[0] != key:
            scaled = self.pixmap if size == self.pixmap.size() else self.pixmap.scaled(
                size, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            scaled.setDevicePixelRatio(ratio)
            self._scaled = (key, scaled)
        return self._scaled[1]

    def _fit(self, pixmap, scale=1.0, dx=0.0, dy=0.0):
        logical = pixmap.size() / pixmap.devicePixelRatio()
        width, height = logical.width() * scale, logical.height() * scale
        return QRectF((self.width() - width) / 2 + dx, (self.height() - height) / 2 + dy, width, height)

    def set_steps(self, previous, following):
        self.can_step = (previous, following)
        self.update()

    def arrow_rect(self, side):
        size = 40
        x = 10 if side < 0 else self.width() - size - 10
        return QRectF(x, (self.height() - size) / 2, size, size)

    def arrow_at(self, point):
        if not self.arrows or self.pixmap is None:
            return 0
        for side in (-1, 1):
            if self.can_step[side > 0] and self.arrow_rect(side).adjusted(-10, -40, 10, 40).contains(point):
                return side
        return 0

    def mouseMoveEvent(self, event):
        side = self.arrow_at(event.position())
        if side != self.hover:
            self.hover = side
            self.setCursor(Qt.CursorShape.PointingHandCursor if side else Qt.CursorShape.ArrowCursor)
            self.update()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event):
        self.hover = 0
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event):
        side = self.arrow_at(event.position())
        if side and event.button() == Qt.MouseButton.LeftButton:
            self.step.emit(side)
            event.accept()
            return
        super().mousePressEvent(event)

    def paint_arrows(self, painter):
        if not self.arrows or self.pixmap is None:
            return
        painter.setClipping(False)
        painter.setOpacity(1.0)
        for side in (-1, 1):
            if not self.can_step[side > 0]:
                continue
            rect = self.arrow_rect(side)
            active = self.hover == side
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(139, 92, 246, 220) if active else QColor(12, 12, 20, 150))
            painter.drawEllipse(rect)
            pen = QPen(QColor("#ffffff"), 2.6)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            painter.setPen(pen)
            c = rect.center()
            d = 6 * side
            path = QPainterPath()
            path.moveTo(c.x() - d / 1.4, c.y() - 9)
            path.lineTo(c.x() + d / 1.4 * 1.0, c.y())
            path.lineTo(c.x() - d / 1.4, c.y() + 9)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPath(path)

    def _paint_slide(self, painter, shown, r):
        """Pase lateral: la anterior se corre y se apaga, la nueva entra desde el costado (como un carrusel)."""
        distance = (self.width() + 24) * self.slide
        for pixmap, offset, alpha in ((self.previous, -distance * r, 1.0 - 0.4 * r), (shown, distance * (1 - r), 0.6 + 0.4 * r)):
            target = self._fit(pixmap, 0.97 + 0.03 * alpha, offset)
            path = QPainterPath()
            path.addRoundedRect(target, 12, 12)
            painter.setClipPath(path)
            painter.setOpacity(max(0.0, alpha))
            painter.drawPixmap(target, pixmap, QRectF(pixmap.rect()))
        painter.setOpacity(1.0)
        painter.setClipping(False)

    def _paint_reveal(self, painter, shown, r, style):
        """Aparición de una imagen nueva: se abre desde el centro, onda de luz y una franja que la cruza."""
        scale = 1.07 - 0.07 * r if style == "aurora" else 0.86 + 0.14 * r if style == "orbita" else 1.0
        target = self._fit(shown, scale)
        frame = QPainterPath()
        frame.addRoundedRect(target, 12, 12)
        if style == "particulas":
            # Barrido diagonal con frente luminoso.
            front = target.left() + (target.width() + target.height()) * r
            wipe = QPainterPath()
            wipe.moveTo(target.left() - target.height(), target.bottom())
            wipe.lineTo(front - target.height(), target.bottom())
            wipe.lineTo(front, target.top())
            wipe.lineTo(target.left() - target.height(), target.top())
            wipe.closeSubpath()
            painter.setClipPath(frame.intersected(wipe))
            painter.drawPixmap(target, shown, QRectF(shown.rect()))
            painter.setClipPath(frame)
            edge = QLinearGradient(QPoint(int(front - target.height() - 40), int(target.bottom())), QPoint(int(front), int(target.top())))
            edge.setColorAt(0.0, QColor(255, 255, 255, 0))
            edge.setColorAt(0.85, QColor(196, 167, 255, 0))
            edge.setColorAt(0.95, QColor(255, 255, 255, 200))
            edge.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.fillRect(target, edge)
        else:
            if style == "aurora":
                # Círculo que crece desde el centro con un borde suave.
                radius = math.hypot(target.width(), target.height()) * 0.56 * min(1.0, r * 1.25)
                circle = QPainterPath()
                center = QPoint(int(target.center().x()), int(target.top() + target.height() * 0.45 + target.height() * 0.05 * r))
                circle.addEllipse(QRectF(center.x() - radius, center.y() - radius, radius * 2, radius * 2))
                painter.setClipPath(frame.intersected(circle))
                painter.setOpacity(min(1.0, r * 3))
            else:
                painter.setClipPath(frame)
                painter.setOpacity(min(1.0, r * 1.8))
            painter.drawPixmap(target, shown, QRectF(shown.rect()))
            painter.setClipPath(frame)
            painter.setOpacity(1.0)
            # Onda de luz desde el centro.
            burst = max(0.0, 1.0 - r * 1.3)
            if burst > 0:
                reach = min(target.width(), target.height()) * (0.15 + 1.6 * (1 - burst))
                glow = QRadialGradient(target.center(), max(1.0, reach))
                tone = (103, 232, 249) if style == "orbita" else (196, 167, 255)
                glow.setColorAt(0.0, QColor(255, 255, 255, int(150 * burst)))
                glow.setColorAt(0.4, QColor(*tone, int(90 * burst)))
                glow.setColorAt(1.0, QColor(*tone, 0))
                painter.fillRect(target, glow)
            # Franja de luz que cruza la imagen.
            if 0.2 < r < 0.95:
                k = (r - 0.2) / 0.75
                x = target.left() - target.width() * 0.4 + (target.width() * 1.8) * k
                band = QLinearGradient(QPoint(int(x - target.width() * 0.22), 0), QPoint(int(x + target.width() * 0.22), 0))
                band.setColorAt(0.0, QColor(255, 255, 255, 0))
                band.setColorAt(0.5, QColor(255, 255, 255, int(95 * math.sin(k * math.pi))))
                band.setColorAt(1.0, QColor(255, 255, 255, 0))
                painter.save()
                painter.translate(target.center())
                painter.shear(-0.25, 0)
                painter.translate(-target.center())
                painter.fillRect(target.adjusted(-target.width(), 0, target.width(), 0), band)
                painter.restore()
        painter.setClipping(False)
        if style == "orbita" and r < 1:
            ring = QPen(QColor(103, 232, 249, int(200 * (1 - r))), 2.0)
            painter.setPen(ring)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            grow = 30 * r
            painter.drawRoundedRect(target.adjusted(-grow, -grow, grow, grow), 14 + grow / 2, 14 + grow / 2)

    def resizeEvent(self, event):
        self._scaled = None
        super().resizeEvent(event)

    def set_placeholder(self, text, sparkles=None):
        self.placeholder = text
        if sparkles is not None:
            self.sparkles = sparkles
        self.update()

    @staticmethod
    def _sparkle(cx, cy, size):
        """Estrella de cuatro puntas de lados curvos (el destello de «IA»)."""
        path = QPainterPath()
        path.moveTo(cx, cy - size)
        k = size * 0.16
        for tx, ty, sx, sy in ((cx + size, cy, 1, -1), (cx, cy + size, 1, 1),
                               (cx - size, cy, -1, 1), (cx, cy - size, -1, -1)):
            path.quadTo(cx + sx * k, cy + sy * k, tx, ty)
        return path

    def _paint_sparkles(self, painter, text_top):
        """Destellos de IA sobre el texto del lienzo vacío; titilan suave salvo con animaciones apagadas."""
        quiet = ANIMATION["estilo"] == "ninguna"
        t = 0.0 if quiet else time.monotonic()
        w, h = self.width(), self.height()
        unit = max(18.0, min(34.0, min(w, h) / 14))
        cx, cy = w / 2, text_top - unit * 1.9
        stars = ((0, 0, 1.0, 0.0), (1.05, -0.95, 0.42, 1.7), (-1.15, -0.55, 0.3, 3.1),
                 (-1.3, 0.45, 0.24, 4.4), (1.2, 0.5, 0.22, 5.6))
        painter.save()
        painter.setPen(Qt.PenStyle.NoPen)
        for dx, dy, scale, phase in stars:
            pulse = 0.5 + 0.5 * math.sin(t * 2.2 + phase)
            size = unit * scale * (1.0 if quiet else 0.86 + 0.14 * pulse)
            x, y = cx + dx * unit * 1.3, cy + dy * unit * 1.3
            gradient = QLinearGradient(x - size, y - size, x + size, y + size)
            gradient.setColorAt(0, QColor(ACCENT))
            gradient.setColorAt(1, QColor(236, 72, 153))
            painter.setOpacity(0.9 if quiet else 0.55 + 0.45 * pulse)
            painter.fillPath(self._sparkle(x, y, size), gradient)
        painter.restore()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        if self.pixmap is None:
            if self.placeholder:
                area = self.rect().adjusted(20, 20, -20, -20)
                flags = Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap
                if self.sparkles and self.height() >= 240:
                    text_rect = painter.boundingRect(area, flags, self.placeholder)
                    lift = min(34.0, max(18.0, min(self.width(), self.height()) / 14)) * 1.6
                    area = area.translated(0, lift)
                    self._paint_sparkles(painter, text_rect.top() + lift)
                painter.setPen(QColor("#9a9ab3"))
                painter.drawText(area, flags, self.placeholder)
            animate = self.sparkles and bool(self.placeholder) and ANIMATION["estilo"] != "ninguna" and self.isVisible()
            if animate != self.twinkle.isActive():
                self.twinkle.start() if animate else self.twinkle.stop()
            return
        if self.twinkle.isActive():
            self.twinkle.stop()
        shown = self._display()
        r = self.reveal
        style = ANIMATION["estilo"]
        if r < 1 and self.previous is not None:
            self._paint_slide(painter, shown, r)
        elif r < 1 and style in ("aurora", "orbita", "particulas"):
            self._paint_reveal(painter, shown, r, style)
        else:
            lift = 12 * (1 - r) if style == "minimal" else 0
            target = self._fit(shown, dy=lift)
            path = QPainterPath()
            path.addRoundedRect(target, 12, 12)
            painter.setClipPath(path)
            painter.setOpacity(min(1.0, r * 1.4))
            painter.drawPixmap(target, shown, QRectF(shown.rect()))
        self.paint_arrows(painter)
