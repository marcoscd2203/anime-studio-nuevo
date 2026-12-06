import json
import os
from pathlib import Path
import subprocess

from puente.comfy import EngineError
from puente.marca import motor_con_marca
from puente.procesos import pid_en_puerto, ruta, terminar


class ManagedMotor:
    def __init__(self, engine, log_path, brand=None):
        self.engine = engine
        self.brand = brand  # (icono .ico, versión): ComfyUI corre como KizunaImageForgeMotor.exe con ese icono
        self.log_path = log_path
        self.process = None
        self.closed = False

    def owns_process(self):
        return self.process is not None and self.process.poll() is None

    def start(self, interpreter, script):
        with self.engine.lock:
            if self.closed:
                raise EngineError("Kizuna Image Forge se está cerrando.", 409)
            if self.owns_process():
                return
            try:
                self.engine.request("/queue")
            except EngineError:
                pass
            else:
                raise EngineError(f"Ya hay un ComfyUI externo en el puerto {self.engine.port}.", 409)
            python = Path(interpreter).expanduser()
            main = Path(script).expanduser()
            if (not python.is_file() or python.name.lower() not in
                    ("python.exe", "pythonw.exe", "python", "python3")
                    or not main.is_file() or main.name.lower() != "main.py"):
                raise EngineError("Seleccioná el ejecutable de Python y el main.py de ComfyUI.", 400)
            executable = python.resolve()
            if self.brand:
                executable = motor_con_marca(executable, *self.brand)
            try:
                self.log_path.parent.mkdir(parents=True, exist_ok=True)
                with self.log_path.open("ab") as log:
                    self.process = subprocess.Popen(
                        [str(executable), "-u", str(main.resolve()), "--listen", "127.0.0.1",
                         "--port", str(self.engine.port), "--disable-auto-launch", *opciones_placa(python)],
                        cwd=main.resolve().parent, stdin=subprocess.DEVNULL, stdout=log,
                        stderr=subprocess.STDOUT,
                        creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
                    )
            except OSError as error:
                raise EngineError(f"No se pudo iniciar ComfyUI. {error}") from error
            self.resolve_lost_job()

    def stop(self):
        with self.engine.lock:
            if self.owns_process():
                try:
                    self.process.terminate()
                    try:
                        self.process.wait(timeout=3)
                    except subprocess.TimeoutExpired:
                        self.process.kill()
                        self.process.wait(timeout=3)
                except (OSError, subprocess.TimeoutExpired) as error:
                    raise EngineError("No se pudo apagar el proceso de ComfyUI.") from error
            elif self.process is None:
                self.stop_external()
            if self.process is not None:
                self.resolve_lost_job()
                self.process = None

    def stop_external(self):
        """Apaga un ComfyUI que no abrió este programa (quedó huérfano o se abrió con su .bat).

        Antes «Apagar» no hacía nada con él y respondía que sí: el motor seguía ocupando la GPU.
        """
        pid = pid_en_puerto(self.engine.port)
        if not pid:
            return  # no hay nada escuchando: ya está apagado
        name = Path(ruta(pid)).name.lower()
        if name not in ("python.exe", "pythonw.exe", "animestudiomotor.exe", "kizunaimageforgemotor.exe"):
            raise EngineError(f"El puerto {self.engine.port} lo usa otro programa ({name or 'desconocido'}). "
                              "Cerralo desde ahí.", 409)
        if not terminar(pid):
            raise EngineError("No se pudo apagar el ComfyUI que estaba abierto por fuera.")
        self.resolve_lost_job()

    def close(self):
        with self.engine.lock:
            self.closed = True
            self.stop()

    def resolve_lost_job(self):
        job = self.engine.job
        if job and job["estado"] in ("en_cola", "generando", "cancelando"):
            job["estado"] = "cancelada"

    def status(self, online):
        with self.engine.lock:
            if self.owns_process():
                return "administrado" if online else "iniciando"
            if self.process is not None:
                self.resolve_lost_job()
                if not online:
                    return "fallo"
                self.process = None
            return "externo" if online else "apagado"


def opciones_placa(python):
    """Banderas de ComfyUI según cómo se adaptó el motor a la placa al instalarlo (kizuna_motor.json)."""
    try:
        perfil = json.loads((Path(python).resolve().parent.parent / "kizuna_motor.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return ["--cpu"] if isinstance(perfil, dict) and perfil.get("perfil") == "procesador" else []
