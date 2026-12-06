"""Asistente de primer uso: motor, modelos, galería y conexión con el celular."""
import os
from pathlib import Path

import threading

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (QCheckBox, QDialog, QFileDialog, QHBoxLayout, QLabel, QListWidget,
                               QListWidgetItem, QProgressBar, QStackedWidget, QVBoxLayout, QWidget)

from puente.perfiles import PROFILES
from windows import instalacion, red
from windows.deteccion import install_from, output_folder
from windows.galeria import save_folder
from windows.modelos import ModelEditor, model_title
from windows.version import VERSION
from windows.ui import Card, Dot, avatar, button, divider, glyph, label, row

STEPS = ["Bienvenida", "Motor", "Modelos", "Red y firewall", "Instalar la APK", "Vincular el celular", "Listo"]


class Check(QWidget):
    """Renglón con indicador de estado."""

    def __init__(self, text):
        super().__init__()
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 2, 0, 2)
        layout.setSpacing(10)
        self.dot = Dot(10)
        self.text = label(text, None, True)
        layout.addWidget(self.dot)
        layout.addWidget(self.text, 1)

    def set(self, state, text=None):
        self.dot.set_state(state)
        if text is not None:
            self.text.setText(text)


class Descarga(QObject):
    """Corre windows.instalacion en un hilo y avisa el progreso a la interfaz."""
    progreso = Signal(str, float, float)
    terminado = Signal(bool, str, object)

    def __init__(self):
        super().__init__()
        self.actual = None

    def activa(self):
        return self.actual is not None

    def iniciar(self, **opciones):
        if self.actual:
            return
        self.actual = instalacion.Instalador(avisar=lambda t, h=0, n=0: self.progreso.emit(t, float(h), float(n)),
                                             **opciones)

        def correr(instalador):
            try:
                rutas = instalador.correr()
                self.terminado.emit(True, "", rutas)
            except instalacion.InstalacionError as error:
                self.terminado.emit(False, str(error), None)
            except Exception as error:
                self.terminado.emit(False, f"No se pudo instalar: {error}", None)
            finally:
                self.actual = None

        threading.Thread(target=correr, args=(self.actual,), daemon=True).start()

    def cancelar(self):
        if self.actual:
            self.actual.cancelar.set()


class Wizard(QDialog):
    def __init__(self, parent, context):
        super().__init__(parent)
        self.context = context
        self.studio = context.studio
        self.engine = context.engine
        self.connection = context.connection
        self.setWindowTitle(f"Configurar Kizuna Image Forge {VERSION}")
        self.resize(1000, 740)
        self.setMinimumSize(920, 680)
        outer = QHBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        rail = QWidget()
        rail.setObjectName("sidebar")
        rail.setFixedWidth(250)
        rail_layout = QVBoxLayout(rail)
        rail_layout.setContentsMargins(22, 26, 18, 22)
        rail_layout.setSpacing(6)
        logo = QLabel()
        logo.setPixmap(avatar(84))
        rail_layout.addWidget(logo, 0, Qt.AlignmentFlag.AlignHCenter)
        rail_layout.addWidget(label("Configuración", "brand"), 0, Qt.AlignmentFlag.AlignHCenter)
        rail_layout.addSpacing(14)
        self.step_labels = []
        for index, name in enumerate(STEPS):
            item = label(f"{index + 1}   {name}", "muted")
            item.setContentsMargins(10, 7, 10, 7)
            rail_layout.addWidget(item)
            self.step_labels.append(item)
        rail_layout.addStretch()
        rail_layout.addWidget(label("Podés volver a abrir este asistente desde Ajustes.", "faint", True))
        outer.addWidget(rail)

        main = QVBoxLayout()
        main.setContentsMargins(34, 30, 34, 24)
        main.setSpacing(16)
        self.pages = QStackedWidget()
        for build in (self.page_welcome, self.page_motor, self.page_models, self.page_network,
                      self.page_apk, self.page_pair, self.page_done):
            self.pages.addWidget(build())
        main.addWidget(self.pages, 1)
        main.addWidget(divider())
        self.back = button("Atrás", "back", "ghost")
        self.skip = button("Omitir este paso", None, "ghost")
        self.next = button("Comenzar", None, "accent")
        self.next.setMinimumWidth(150)
        self.back.clicked.connect(lambda: self.go(self.pages.currentIndex() - 1))
        self.skip.clicked.connect(lambda: self.go(self.pages.currentIndex() + 1))
        self.next.clicked.connect(self.advance)
        main.addLayout(row(self.back, None, self.skip, self.next))
        outer.addLayout(main, 1)

        self.studio.motor_changed.connect(self.update_motor)
        self.studio.models_changed.connect(self.update_models)
        self.studio.state_changed.connect(self.update_pairing)
        self.engine.search_done.connect(self.show_found)
        self.engine.message.connect(self.motor_message)
        self.connection.diagnosed.connect(self.show_diagnosis)
        self.connection.fixed.connect(self.show_fixed)
        self.connection.funnel_changed.connect(self.show_funnel)
        self.connection.phone_seen.connect(self.phone_connected)
        self.connection.code_changed.connect(lambda code: self.code.setText(code))
        self.paired = None
        self.descarga = Descarga()
        self.descarga.progreso.connect(self.progreso_descarga)
        self.descarga.terminado.connect(self.fin_descarga)
        self.descarga_tipo = None
        self.auto_motor = False
        self.auto_modelos = False
        self.go(0)

    # Navegación --------------------------------------------------------------------
    def go(self, index):
        index = max(0, min(index, len(STEPS) - 1))
        self.pages.setCurrentIndex(index)
        for position, item in enumerate(self.step_labels):
            if position == index:
                item.setStyleSheet("color: white; font-weight: 700; background: rgba(139, 92, 246, 0.28); border-radius: 10px;")
            elif position < index:
                item.setStyleSheet("color: #c4b5fd;")
            else:
                item.setStyleSheet("")
        self.back.setVisible(0 < index < len(STEPS) - 1)
        self.skip.setVisible(0 < index < len(STEPS) - 1)
        self.next.setText({0: "Comenzar", len(STEPS) - 1: "Empezar a crear"}.get(index, "Siguiente"))
        enter = {1: self.enter_motor, 2: self.enter_models, 3: self.enter_network, 4: self.enter_apk,
                 5: self.enter_pair, 6: self.enter_done}.get(index)
        if enter:
            enter()

    def advance(self):
        index = self.pages.currentIndex()
        if index == 2:
            self.apply_pending_models()
        if index == len(STEPS) - 1:
            self.context.preferences.setValue("asistente/completado", True)
            self.accept()
            return
        self.go(index + 1)

    def closeEvent(self, event):
        self.descarga.cancelar()
        self.context.preferences.setValue("asistente/completado", True)
        super().closeEvent(event)

    def reject(self):
        self.descarga.cancelar()
        self.context.preferences.setValue("asistente/completado", True)
        super().reject()

    @staticmethod
    def page(title, subtitle):
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)
        layout.addWidget(label(title, "h1"))
        layout.addWidget(label(subtitle, "muted", True))
        return widget, layout

    # 1. Bienvenida -----------------------------------------------------------------
    def page_welcome(self):
        widget, layout = self.page("Bienvenido a Kizuna Image Forge",
                                   "En unos minutos dejamos todo listo para generar en la PC y desde el celular.")
        card = Card(margins=20, spacing=14)
        for icon, title, text in (
                ("motor", "Motor ComfyUI", "Buscamos tu instalación de ComfyUI y la probamos. Si no hay, la descargamos "
                                            "e instalamos sola con Anima Turbo y Anima Aesthetic."),
                ("spark", "Modelos", "Cada modelo queda con su configuración recomendada: pasos, CFG, sampler y tamaño."),
                ("check", "Red y firewall", "Revisamos que Windows deje entrar al teléfono por el Wi‑Fi."),
                ("phone", "Celular", "Instalás la APK desde el navegador del teléfono y la vinculás con un código.")):
            text_box = QVBoxLayout()
            text_box.setSpacing(1)
            text_box.addWidget(label(title, "h2"))
            text_box.addWidget(label(text, "muted", True))
            card.add(row(glyph(icon, 16, "#a78bfa"), text_box, spacing=16))
        layout.addWidget(card)
        layout.addStretch()
        return widget

    # 2. Motor ----------------------------------------------------------------------
    def page_motor(self):
        widget, layout = self.page("Motor de imágenes", "Kizuna Image Forge usa ComfyUI para generar. Elegí la instalación "
                                                        "y probala.")
        auto = Card("Instalación automática", icon="download")
        self.dest = Path(self.context.preferences.value("motor/carpeta", "", type=str)
                         or instalacion.carpeta_predeterminada())
        self.dest_label = label("", "faint", True)
        cambiar = button("Cambiar…", "folder", "ghost")
        cambiar.clicked.connect(self.elegir_destino)
        auto.add(row(self.dest_label, cambiar, grow=0))
        self.chk_turbo = QCheckBox("Anima Turbo (rápido, 10 pasos)")
        self.chk_aesthetic = QCheckBox("Anima Aesthetic (máxima calidad, 30 pasos)")
        for chk in (self.chk_turbo, self.chk_aesthetic):
            chk.setChecked(True)
        self.chk_traer = QCheckBox("Traer LoRA, checkpoints y ControlNet de la instalación actual")
        self.chk_traer.setChecked(True)
        auto.add(row(self.chk_turbo, self.chk_aesthetic, None))
        auto.add(self.chk_traer)
        self.inst_estado = label("ComfyUI portable + Anima Turbo + Anima Aesthetic + codificador y VAE (≈ 16 GB). "
                                 "Reanuda si se corta y verifica cada archivo.", "muted", True)
        self.inst_barra = QProgressBar()
        self.inst_barra.hide()
        self.inst_boton = button("Descargar e instalar", "download", "accent")
        self.inst_boton.clicked.connect(self.alternar_instalacion)
        auto.add(row(self.inst_estado, self.inst_boton, grow=0))
        auto.add(self.inst_barra)
        layout.addWidget(auto)
        card = Card("Instalaciones encontradas", icon="search")
        self.search_status = label("", "muted")
        self.search_again = button("Buscar de nuevo", "refresh", "ghost")
        self.search_again.clicked.connect(self.search)
        card.header.addWidget(self.search_again)
        card.add(self.search_status)
        self.installs = QListWidget()
        self.installs.setFixedHeight(76)
        self.installs.currentItemChanged.connect(self.pick_install)
        card.add(self.installs)
        manual = button("Elegir main.py a mano…", "folder", "ghost")
        manual.clicked.connect(self.manual_install)
        self.chosen = label("", "faint", True)
        card.add(row(manual, self.chosen, grow=1))
        layout.addWidget(card)
        test = Card("Prueba", icon="play")
        self.motor_check = Check("Todavía no se probó el motor.")
        self.test_button = button("Iniciar y probar", "play", "accent")
        self.test_button.clicked.connect(self.test_motor)
        test.add(row(self.motor_check, self.test_button, grow=0))
        self.motor_error = label("", "error", True)
        self.motor_error.hide()
        test.add(self.motor_error)
        self.auto = QCheckBox("Iniciar ComfyUI cada vez que abro Kizuna Image Forge")
        self.auto.setChecked(self.engine.auto_start())
        self.auto.toggled.connect(lambda checked: self.engine.preferences.setValue("motor/auto", checked))
        test.add(self.auto)
        layout.addWidget(test)
        layout.addStretch()
        return widget

    def enter_motor(self):
        self.mostrar_destino()
        self.auto.setChecked(self.engine.auto_start())
        self.update_motor(self.studio.motor)
        python, main = self.engine.paths()
        if self.installs.count() == 0:
            if main:
                self.add_install(python, main)
            self.search()

    def search(self):
        self.search_again.setEnabled(False)
        self.search_status.setText("Buscando ComfyUI en las unidades de la PC…")
        self.engine.search()

    def add_install(self, python, main):
        real = os.path.realpath(main).lower()
        for index in range(self.installs.count()):
            if os.path.realpath(self.installs.item(index).data(Qt.ItemDataRole.UserRole)[1]).lower() == real:
                return self.installs.item(index)
        item = QListWidgetItem(str(Path(main).parent.parent))
        item.setToolTip(f"Python: {python}\nmain.py: {main}")
        item.setData(Qt.ItemDataRole.UserRole, (python, main))
        self.installs.addItem(item)
        return item

    def show_found(self, installs):
        self.search_again.setEnabled(True)
        for python, main in installs:
            self.add_install(python, main)
        count = self.installs.count()
        self.search_status.setText("No se encontró ComfyUI. Elegí el main.py a mano." if not count else
                                   f"{count} instalación{'es' if count != 1 else ''} disponible{'s' if count != 1 else ''}.")
        python, main = self.engine.paths()
        for index in range(count):
            if self.installs.item(index).data(Qt.ItemDataRole.UserRole)[1].lower() == main.lower():
                self.installs.setCurrentRow(index)
                break
        else:
            if count:
                self.installs.setCurrentRow(0)
        if not count and not self.auto_motor and not self.descarga.activa() and self.pages.currentIndex() == 1:
            self.auto_motor = True      # sin ComfyUI en la PC: se instala solo
            self.instalar_motor()

    def pick_install(self, item, _=None):
        if item:
            python, main = item.data(Qt.ItemDataRole.UserRole)
            self.engine.set_paths(python, main)
            self.chosen.setText(f"Seleccionado: {Path(main).parent}")
            self.ensure_gallery(main)

    def manual_install(self):
        path, _ = QFileDialog.getOpenFileName(self, "main.py de ComfyUI", "", "ComfyUI (main.py)")
        if not path:
            return
        found = install_from(Path(path).parent)
        if not found:
            python, _ = QFileDialog.getOpenFileName(self, "Python de ComfyUI", str(Path(path).parent.parent),
                                                    "Python (python.exe)")
            if not python:
                return
            found = (str(Path(python)), str(Path(path)))
        self.installs.setCurrentItem(self.add_install(*found))

    def ensure_gallery(self, main):
        folder = output_folder(main)
        current = self.context.gallery.folder
        if folder and (not Path(current).is_dir() or current == self.context.default_gallery):
            try:
                folder.mkdir(parents=True, exist_ok=True)
                save_folder(self.context.config, folder)
                self.context.gallery.set_folder(folder)
            except OSError:
                pass

    def test_motor(self):
        self.motor_error.hide()
        if self.studio.motor in ("administrado", "externo"):
            self.update_motor(self.studio.motor)
            return
        self.test_button.setEnabled(False)
        self.motor_check.set("busy", "Iniciando ComfyUI…")
        self.engine.start(lambda ok: self.test_button.setEnabled(not ok), remember=False)

    def motor_message(self, text):
        if text and self.pages.currentIndex() == 1:
            self.motor_error.setText(text)
            self.motor_error.show()
            self.motor_check.set("error", "No se pudo iniciar el motor.")
            self.test_button.setEnabled(True)

    def update_motor(self, motor):
        states = {"administrado": ("ok", "ComfyUI funciona. Los modelos se cargan solos."),
                  "externo": ("ok", "Hay un ComfyUI abierto por fuera y responde."),
                  "iniciando": ("busy", "Iniciando ComfyUI… la primera carga puede tardar un minuto."),
                  "fallo": ("error", "ComfyUI se detuvo. Revisá el registro en Motor y modelos."),
                  "apagado": ("off", "ComfyUI está apagado.")}
        state, text = states.get(motor, ("off", "Esperando al puente local…"))
        self.motor_check.set(state, text)
        self.test_button.setEnabled(motor in ("apagado", "fallo"))
        self.test_button.setText("Iniciar y probar" if motor != "fallo" else "Reintentar")

    # 3. Modelos --------------------------------------------------------------------
    def page_models(self):
        widget, layout = self.page("Modelos", "Detectamos el perfil de cada modelo y le asignamos su configuración "
                                              "recomendada. Podés ajustar cualquiera antes de seguir.")
        card = Card(margins=16)
        body = QHBoxLayout()
        body.setSpacing(16)
        self.model_list = QListWidget()
        self.model_list.setFixedWidth(250)
        self.model_list.currentItemChanged.connect(self.pick_model)
        body.addWidget(self.model_list)
        self.editor = ModelEditor(self.context.model_settings, compact=True)
        self.editor.saved.connect(lambda: self.update_models(self.studio.models))
        body.addWidget(self.editor, 1)
        card.add(body, 1)
        self.models_hint = label("", "hint", True)
        card.add(self.models_hint)
        self.models_barra = QProgressBar()
        self.models_barra.hide()
        card.add(self.models_barra)
        layout.addWidget(card, 1)
        self.apply_all = QCheckBox("Guardar la configuración recomendada en los modelos que todavía no tienen una")
        self.apply_all.setChecked(True)
        layout.addWidget(self.apply_all)
        return widget

    def enter_models(self):
        if self.studio.online and not self.studio.models:
            self.studio.load_catalog()
        self.update_models(self.studio.models)
        self.revisar_modelos()

    def update_models(self, models):
        selected = self.editor.model["nombre"] if self.editor.model else None
        self.model_list.blockSignals(True)
        self.model_list.clear()
        current = None
        for model in models:
            values = self.context.model_settings.get(model)
            item = QListWidgetItem(f"{model_title(model)}\n{PROFILES[values['perfil']]['nombre']} · "
                                   f"{values['pasos']} pasos · CFG {values['cfg']:g}")
            item.setData(Qt.ItemDataRole.UserRole, model)
            self.model_list.addItem(item)
            if model["nombre"] == selected:
                current = item
        self.model_list.blockSignals(False)
        if current is None and self.model_list.count():
            current = self.model_list.item(0)
        if current:
            self.model_list.setCurrentItem(current)
        else:
            self.editor.load(None)
        if not self.studio.online:
            text = "El motor no está activo. Volvé al paso anterior e iniciá ComfyUI, o seguí y configuralo después."
        elif not models:
            text = "ComfyUI no tiene modelos de Anima ni checkpoints. Copialos en su carpeta models y recargá."
        else:
            text = f"{len(models)} modelo{'s' if len(models) != 1 else ''} detectado{'s' if len(models) != 1 else ''}."
        if self.descarga_tipo != "modelos":
            self.models_hint.setText(text)
        self.model_list.setVisible(bool(models))
        self.editor.setVisible(bool(models))

    # Instalación automática ---------------------------------------------------------
    def mostrar_destino(self):
        self.dest_label.setText(f"Carpeta: {self.dest}")
        python, main = self.engine.paths()
        otra = bool(main) and Path(main).is_file() and not Path(main).resolve().is_relative_to(self.dest.resolve())
        self.chk_traer.setVisible(otra)

    def elegir_destino(self):
        carpeta = QFileDialog.getExistingDirectory(self, "Carpeta para el motor y los modelos", str(self.dest))
        if carpeta:
            self.dest = Path(carpeta)
            self.context.preferences.setValue("motor/carpeta", str(self.dest))
            self.mostrar_destino()

    def modelos_elegidos(self):
        return [ident for ident, chk in (("anima_turbo", self.chk_turbo), ("anima_aesthetic", self.chk_aesthetic))
                if chk.isChecked()]

    def alternar_instalacion(self):
        if self.descarga.activa():
            self.descarga.cancelar()
            self.inst_boton.setEnabled(False)
        else:
            self.instalar_motor()

    def instalar_motor(self):
        python, main = self.engine.paths()
        actual = instalacion.carpeta_models(main) if main and Path(main).is_file() else None
        traer = actual if actual and self.chk_traer.isVisible() and self.chk_traer.isChecked() else None
        self.context.preferences.setValue("motor/carpeta", str(self.dest))
        self.descarga_tipo = "motor"
        self.inst_boton.setText("Cancelar")
        self.inst_boton.setObjectName("ghost")
        self.inst_boton.style().polish(self.inst_boton)
        self.inst_barra.show()
        self.inst_estado.setText("Preparando la instalación…")
        self.descarga.iniciar(destino=self.dest, motor=True, modelos=self.modelos_elegidos(), traer=traer,
                              buscar_en=[actual] if actual else [])

    def instalar_modelos(self, models):
        self.descarga_tipo = "modelos"
        self.models_barra.show()
        self.descarga.iniciar(destino=models, motor=False, modelos=("anima_turbo", "anima_aesthetic"))

    def progreso_descarga(self, texto, hecho, total):
        barra, estado = ((self.inst_barra, self.inst_estado) if self.descarga_tipo == "motor"
                         else (self.models_barra, self.models_hint))
        estado.setText(texto)
        if total:
            barra.setRange(0, 1000)
            barra.setValue(int(hecho / total * 1000))
        else:
            barra.setRange(0, 0)

    def fin_descarga(self, ok, error, rutas):
        tipo, self.descarga_tipo = self.descarga_tipo, None
        if tipo == "motor":
            self.inst_boton.setEnabled(True)
            self.inst_boton.setText("Descargar e instalar" if not ok else "Reinstalar o completar")
            self.inst_boton.setObjectName("accent" if not ok else "ghost")
            self.inst_boton.style().polish(self.inst_boton)
            self.inst_barra.hide()
            self.inst_estado.setText("ComfyUI y los modelos Anima quedaron instalados." if ok else error)
            if ok and rutas:
                python, main = (str(p) for p in rutas)
                aviso = instalacion.AVISO_PERFIL.get(instalacion.perfil_motor(python))
                if aviso:
                    self.inst_estado.setText(f"ComfyUI y los modelos Anima quedaron instalados. {aviso}")
                self.installs.setCurrentItem(self.add_install(python, main))
                if self.studio.motor in ("administrado", "externo"):
                    self.engine.stop(remember=False)
                    QTimer.singleShot(4000, self.test_motor)
                else:
                    self.test_motor()
        else:
            self.models_barra.hide()
            self.models_hint.setText("Anima Turbo y Anima Aesthetic quedaron instalados." if ok else error)
            if ok:
                self.studio.load_catalog()

    def revisar_modelos(self):
        """Si el motor configurado no tiene Anima Turbo / Aesthetic, se descargan solos."""
        python, main = self.engine.paths()
        if self.auto_modelos or self.descarga.activa() or not main or not Path(main).is_file():
            return
        models = instalacion.carpeta_models(main)
        if instalacion.faltantes(models, {"anima_turbo", "anima_aesthetic"}):
            self.auto_modelos = True
            self.instalar_modelos(models)

    def pick_model(self, item, _=None):
        self.editor.load(item.data(Qt.ItemDataRole.UserRole) if item else None)

    def apply_pending_models(self):
        if not self.apply_all.isChecked():
            return
        settings = self.context.model_settings
        for model in self.studio.models:
            if not settings.is_custom(model):
                settings.reset(model)

    # 4. Red y firewall -------------------------------------------------------------
    def page_network(self):
        widget, layout = self.page("Red y firewall", "Configurá el acceso por Wi‑Fi o habilitá HTTPS con Funnel para "
                                                     "conectarte desde otras redes.")
        card = Card(margins=20, spacing=12)
        self.net_address = Check("")
        self.net_profile = Check("Revisando el tipo de red…")
        self.net_firewall = Check("Revisando el firewall…")
        for check in (self.net_address, self.net_profile, self.net_firewall):
            card.add(check)
        self.net_fix = button("Reparar ahora", "check", "accent")
        self.net_fix.clicked.connect(self.fix_network)
        self.net_fix.hide()
        recheck = button("Revisar de nuevo", "refresh", "ghost")
        recheck.clicked.connect(self.connection.diagnose)
        card.add(row(None, recheck, self.net_fix))
        self.net_note = label("Reparar crea dos reglas de entrada (TCP 8870 y UDP 8871) solo para redes privadas. "
                              "Windows te va a pedir permiso de administrador.", "hint", True)
        card.add(self.net_note)
        layout.addWidget(card)
        funnel = Card("Funnel HTTPS", "Publica el acceso remoto de Kizuna Image Forge con una dirección HTTPS de Tailscale.",
                      icon="open", margins=20, spacing=10)
        self.funnel_status = Check("Consultando estado de Funnel…")
        funnel.add(self.funnel_status)
        self.funnel_url = label("", "code")
        self.funnel_url.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        copy = button("Copiar URL", "copy", "ghost")
        copy.clicked.connect(lambda: self.funnel_url.text() and
                             QGuiApplication.clipboard().setText(self.funnel_url.text()))
        funnel.add(row(self.funnel_url, copy, None))
        self.funnel_toggle = button("Activar Funnel HTTPS", "open", "accent")
        self.funnel_toggle.clicked.connect(self.connection.toggle_funnel)
        funnel.add(row(self.funnel_toggle, None))
        funnel.add(label("Requiere Tailscale instalado y con sesión iniciada en esta PC. La URL será accesible desde "
                         "Internet; la app móvil pide el código y la guarda sola al conectarse por Wi‑Fi.",
                         "hint", True))
        layout.addWidget(funnel)
        layout.addStretch()
        return widget

    def enter_network(self):
        best = self.connection.best_address()
        self.net_address.set("ok" if best else "error",
                             f"Dirección de esta PC en la red: {best}" if best else
                             "La PC no tiene una red local activa. Conectala al Wi‑Fi o por cable.")
        self.net_profile.set("busy", "Revisando el tipo de red…")
        self.net_firewall.set("busy", "Revisando el firewall…")
        self.net_fix.hide()
        self.connection.diagnose()
        self.connection.refresh_funnel()

    def show_funnel(self, result):
        if not hasattr(self, "funnel_toggle"):
            return
        self.funnel_status.set("busy" if result.get("busy") else "ok" if result.get("enabled") else "off",
                               result.get("message", "Estado de Funnel desconocido."))
        self.funnel_url.setText(result.get("url", ""))
        self.funnel_toggle.setText("Desactivar Funnel HTTPS" if result.get("enabled") else "Activar Funnel HTTPS")
        self.funnel_toggle.setEnabled(bool(result.get("available")) and not result.get("conflict"))

    def show_diagnosis(self, result):
        if "error" in result:
            self.net_firewall.set("warn", result["error"])
            return
        public = result["publicas"]
        self.net_profile.set("ok" if not public else "warn",
                             "La red está marcada como privada." if not public else
                             "La red " + ", ".join(public) + " es pública: Windows bloquea las conexiones entrantes.")
        self.net_firewall.set("ok" if result["firewall_ok"] else "warn",
                              "El firewall permite la conexión del teléfono." if result["firewall_ok"] else
                              "Faltan las reglas del firewall para Kizuna Image Forge.")
        needs = not result["firewall_ok"] or bool(public)
        self.net_fix.setVisible(needs)
        self.net_fix.setEnabled(True)

    def fix_network(self):
        self.net_fix.setEnabled(False)
        self.net_firewall.set("busy", "Esperando el permiso de Windows…")
        self.connection.fix((self.connection.last or {}).get("publicas", []))

    def show_fixed(self, ok, message):
        if not ok:
            self.net_firewall.set("error", message or "Windows no aplicó los cambios.")
            self.net_fix.setEnabled(True)

    # 5. APK ------------------------------------------------------------------------
    def page_apk(self):
        widget, layout = self.page("Instalar la app en el celular", "La PC sirve la APK por el Wi‑Fi. No hace falta cable.")
        card = Card(margins=22, spacing=14)
        steps = [("1", "Conectá el teléfono al mismo Wi‑Fi que esta PC."),
                 ("2", "Abrí el navegador del teléfono (Chrome) y entrá a:"),
                 ("3", "Tocá «Descargar». Si Android lo pide, permití instalar apps desde el navegador."),
                 ("4", "Abrí la app «Kizuna Image Forge». Requiere Android 10 o posterior.")]
        for number, text in steps:
            badge = label(number, "badge")
            badge.setFixedWidth(28)
            badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
            card.add(row(badge, label(text, None, True), spacing=12))
            if number == "2":
                self.apk_url = label("", "code")
                self.apk_url.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
                copy = button("Copiar", "copy", "ghost")
                copy.clicked.connect(lambda: QGuiApplication.clipboard().setText(self.apk_url.text()))
                card.add(row(self.apk_url, copy, None, margins=0))
        self.apk_missing = label("Esta instalación no incluye la APK. Copiala al teléfono a mano.", "error", True)
        card.add(self.apk_missing)
        layout.addWidget(card)
        layout.addWidget(label("Si el navegador no carga la página, volvé al paso Red y firewall.", "faint", True))
        layout.addStretch()
        return widget

    def enter_apk(self):
        self.apk_url.setText(f"http://{self.connection.best_address()}:{red.HTTP_PORT}")
        self.apk_missing.setVisible(not (self.context.apk and Path(self.context.apk).is_file()))

    # 6. Vincular -------------------------------------------------------------------
    def page_pair(self):
        widget, layout = self.page("Vincular el celular", "En la app tocá «Buscar PC en el Wi‑Fi» y escribí este código.")
        card = Card(margins=24, spacing=16)
        self.code = label(self.connection.code, "code")
        self.code.setStyleSheet("font-size: 30pt; letter-spacing: 8px; padding: 14px 26px;")
        self.code.setAlignment(Qt.AlignmentFlag.AlignCenter)
        card.add(row(None, self.code, None))
        self.pair_address = label("", "muted")
        self.pair_address.setAlignment(Qt.AlignmentFlag.AlignCenter)
        card.add(self.pair_address)
        card.add(divider())
        self.pair_check = Check("Esperando que el teléfono se conecte…")
        card.add(self.pair_check)
        card.add(label("El código queda guardado en el teléfono: la app se reconecta sola cada vez que la abrís, "
                       "aunque reinicies la PC.", "faint", True))
        layout.addWidget(card)
        layout.addStretch()
        self.pulse = QTimer(self, interval=600)
        self.pulse.timeout.connect(self.blink)
        self.blink_on = False
        return widget

    def enter_pair(self):
        best = self.connection.best_address()
        self.code.setText(self.connection.code)
        self.pair_address.setText(f"Si la búsqueda no encuentra la PC, escribí la dirección {best}" if best else "")
        if self.paired:
            self.phone_connected(self.paired)
        else:
            self.pulse.start()

    def blink(self):
        if self.paired:
            self.pulse.stop()
            return
        self.blink_on = not self.blink_on
        self.pair_check.set("busy" if self.blink_on else "off")

    def update_pairing(self, state):
        if not self.paired:
            phones = self.connection.connected()
            if phones:
                self.phone_connected(phones[0]["ip"])

    def phone_connected(self, ip):
        self.paired = ip
        self.pulse.stop()
        self.pair_check.set("ok", f"¡Listo! El teléfono {ip} se conectó a la PC.")

    # 7. Listo ----------------------------------------------------------------------
    def page_done(self):
        widget, layout = self.page("Todo listo", "Este es el estado de la configuración.")
        card = Card(margins=22, spacing=12)
        self.done_motor = Check("")
        self.done_models = Check("")
        self.done_gallery = Check("")
        self.done_network = Check("")
        self.done_phone = Check("")
        for check in (self.done_motor, self.done_models, self.done_gallery, self.done_network, self.done_phone):
            card.add(check)
        layout.addWidget(card)
        layout.addWidget(label("Lo pendiente se puede completar después en Motor y modelos o en Ajustes.", "faint", True))
        layout.addStretch()
        return widget

    def enter_done(self):
        motor = self.studio.motor
        self.done_motor.set("ok" if motor in ("administrado", "externo") else "warn" if self.engine.configured() else "error",
                            "Motor ComfyUI funcionando" if motor in ("administrado", "externo") else
                            "Motor configurado, todavía no está activo" if self.engine.configured() else
                            "Falta configurar el motor")
        models = self.studio.models
        configured = sum(self.context.model_settings.is_custom(model) for model in models)
        self.done_models.set("ok" if models and configured == len(models) else "warn",
                             f"{configured} de {len(models)} modelos con configuración guardada" if models else
                             "Los modelos se configuran cuando el motor está activo")
        folder = self.context.gallery.folder
        self.done_gallery.set("ok" if Path(folder).is_dir() else "warn", f"Galería: {folder}")
        result = self.connection.last or {}
        network_ok = result.get("firewall_ok") and not result.get("publicas")
        self.done_network.set("ok" if network_ok else "warn",
                              "Red y firewall listos para el celular" if network_ok else
                              "Red o firewall sin revisar o con problemas")
        self.done_phone.set("ok" if self.paired else "off",
                            f"Celular vinculado ({self.paired})" if self.paired else "Celular sin vincular todavía")
