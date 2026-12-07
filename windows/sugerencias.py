"""Autocompletado de nombres de personaje: las fichas propias al instante y, si se pide, los personajes de Danbooru
más conocidos, los de AniList, los que Google reconoce como personaje y los que tienen LoRA en Civitai que coinciden con lo escrito (en segundo plano, sin trabar la ventana)."""
import threading

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtGui import QStandardItem, QStandardItemModel
from PySide6.QtWidgets import QCompleter

from puente.refinador import character_suggestions, plain, suggestion_detail

INSERT = Qt.ItemDataRole.UserRole + 1
MAXIMO = 10


def matches(name, words):
    text = plain(name)
    return all(word in text for word in words)


class NameSuggestions(QObject):
    """Engancha a un QLineEdit una lista desplegable de nombres. `local` devuelve los nombres de las fichas;
    con `web` suma los personajes de Danbooru. `chosen` avisa el nombre elegido de la lista."""
    arrived = Signal(str, list)
    chosen = Signal(str)

    def __init__(self, line_edit, local=lambda: [], web=True):
        super().__init__(line_edit)
        self.edit = line_edit
        self.local = local
        self.web = web
        self.web_rows = []
        self.web_key = ""
        self.model = QStandardItemModel(self)
        self.completer = QCompleter(self.model, self)
        self.completer.setCompletionMode(QCompleter.CompletionMode.UnfilteredPopupCompletion)
        self.completer.setCompletionRole(INSERT)
        self.completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self.completer.setMaxVisibleItems(MAXIMO)
        self.completer.setWidget(line_edit)
        self.completer.activated[str].connect(self.pick)
        self.timer = QTimer(self, singleShot=True, interval=350)
        self.timer.timeout.connect(self.fetch)
        self.arrived.connect(self.receive)
        line_edit.textEdited.connect(self.typed)

    def words(self):
        return plain(self.edit.text()).replace(":", " ").split()

    def typed(self, _text):
        self.refresh()
        if self.web and len(" ".join(self.words())) >= 2:
            self.timer.start()

    def fetch(self):
        query = " ".join(self.words())
        if query == self.web_key:
            self.refresh()
            return

        def work():
            self.arrived.emit(query, character_suggestions(query, MAXIMO))
        threading.Thread(target=work, daemon=True).start()

    def receive(self, query, rows):
        if query != " ".join(self.words()):
            return    # llegó tarde: ya se escribió otra cosa
        self.web_key, self.web_rows = query, rows
        self.refresh()

    def refresh(self):
        words = self.words()
        self.model.clear()
        if not words:
            self.completer.popup().hide()
            return
        seen = set()
        for name in self.local():
            if name and plain(name) not in seen and matches(name, words):
                seen.add(plain(name))
                self.add(name, "tu ficha")
        # Mientras llega la búsqueda nueva siguen los resultados anteriores que todavía coinciden: la lista no
        # desaparece y vuelve con cada tecla.
        for row in self.web_rows:
            if plain(row["nombre"]) not in seen and (" ".join(words) == self.web_key or matches(row["nombre"], words)):
                seen.add(plain(row["nombre"]))
                self.add(row["nombre"], suggestion_detail(row))
        count = min(self.model.rowCount(), MAXIMO)
        # con la lista abierta el foco puede figurar en la lista y no en el campo: si no, se cerraba al llegar
        # los resultados de internet
        if not count or not (self.edit.hasFocus() or self.completer.popup().isVisible()
                             or self.edit.window().isActiveWindow()):
            self.completer.popup().hide()
            return
        self.completer.setCompletionPrefix("")
        self.completer.complete()

    def add(self, name, detail):
        item = QStandardItem(f"{name}   ·   {detail}")
        item.setData(name, INSERT)
        item.setToolTip(name)
        self.model.appendRow(item)

    def pick(self, name):
        self.timer.stop()
        self.edit.setText(name)
        self.chosen.emit(name)
