"""Una sola carpeta: el programa, sus datos, el motor y las herramientas viven juntos.

Instalado, todo queda dentro de la carpeta del programa:
    KizunaImageForge.exe, _internal\\   el programa
    datos\\                            biblioteca, preferencias, entrenamientos, miniaturas, herramientas, registros
    motor\\                            ComfyUI y los modelos
    datos\\cache\\                     cachés de Python, pip y Hugging Face (antes en el perfil del usuario)

Hasta 1.6.122 los datos estaban en %LOCALAPPDATA%\\Anime Studio Nuevo: la primera vez se mudan solos (también lo
hace el setup) y las rutas guardadas en preferencias y JSON se corrigen. Desde el código fuente (sin empaquetar)
se sigue usando la carpeta vieja, salvo que KIF_DATOS diga otra.
"""
import os
import shutil
import sys
from pathlib import Path

NOMBRE_VIEJO = "Anime Studio Nuevo"
MARCA = "carpeta-unica.txt"
# Instalación portable: el setup deja este archivo al lado del exe. Sin desinstalador, sin tareas programadas ni
# accesos en el menú Inicio: todo vive en la carpeta y se lleva (o se borra) entera.
MARCA_PORTABLE = "portable.txt"
# Carpeta para el motor y los modelos que se eligió en el setup (UTF-8, una línea). Si no está, van a «motor».
MOTOR_ELEGIDO = "carpeta-motor.txt"
# Portable: dónde estaba la carpeta la última vez que se abrió (dentro de datos). Si se mudó (otro disco, otra letra
# de unidad u otra PC), las rutas guardadas se corrigen al abrir.
UBICACION = "ubicacion.txt"


def programa():
    """Carpeta del programa instalado (o la raíz del repositorio desde el código fuente)."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def vieja():
    return Path(os.getenv("LOCALAPPDATA") or Path.home()) / NOMBRE_VIEJO


def datos():
    propia = os.environ.get("KIF_DATOS")
    if propia:
        return Path(propia)
    if getattr(sys, "frozen", False):
        return programa() / "datos"
    return vieja()


def portable():
    return getattr(sys, "frozen", False) and (programa() / MARCA_PORTABLE).is_file()


def motor_elegido():
    """La carpeta del motor que se eligió al instalar, o None."""
    try:
        texto = (programa() / MOTOR_ELEGIDO).read_text(encoding="utf-8-sig").strip().strip('"')
    except (OSError, UnicodeDecodeError):
        return None
    return Path(texto) if texto and Path(texto).is_absolute() else None


def motor_predeterminado():
    if not getattr(sys, "frozen", False):
        return vieja() / "motor"
    return motor_elegido() or programa() / "motor"


def preparar_entorno():
    """Deja la carpeta de datos en el entorno (la heredan el puente, el entrenador y el motor) y manda las cachés
    de Python adentro, para que nada se escriba en el perfil del usuario."""
    carpeta = datos()
    os.environ["KIF_DATOS"] = str(carpeta)
    if getattr(sys, "frozen", False):
        cache = carpeta / "cache"
        for variable, sub in (("PIP_CACHE_DIR", "pip"), ("HF_HOME", "huggingface"), ("TORCH_HOME", "torch"),
                              ("XDG_CACHE_HOME", "general")):
            os.environ.setdefault(variable, str(cache / sub))
    return carpeta


def _reemplazos(viejo, nuevo):
    """Las formas en que una ruta queda escrita: tal cual, escapada en JSON/INI y con barras normales."""
    viejo, nuevo = str(viejo), str(nuevo)
    return [(viejo.replace("\\", "\\\\"), nuevo.replace("\\", "\\\\")),
            (viejo, nuevo),
            (viejo.replace("\\", "/"), nuevo.replace("\\", "/"))]


def _corregir_rutas(carpeta, pares):
    """Corrige las rutas absolutas guardadas en los archivos de texto chicos (preferencias, JSON, listas)."""
    for archivo in carpeta.rglob("*"):
        if archivo.suffix.lower() not in (".json", ".ini", ".txt") or not archivo.is_file():
            continue
        try:
            if archivo.stat().st_size > 50_000_000:
                continue
            texto = archivo.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        nuevo = texto
        for viejo, reemplazo in pares:
            nuevo = nuevo.replace(viejo, reemplazo)
        if nuevo != texto:
            try:
                archivo.write_text(nuevo, encoding="utf-8")
            except OSError:
                pass


def _mover(origen, destino):
    """Mueve el contenido de una carpeta dentro de otra sin pisar lo que ya exista en el destino."""
    destino.mkdir(parents=True, exist_ok=True)
    for item in list(origen.iterdir()):
        objetivo = destino / item.name
        if objetivo.exists():
            if item.is_dir() and objetivo.is_dir():
                _mover(item, objetivo)
            continue
        try:
            shutil.move(str(item), str(objetivo))
        except OSError:
            pass
    try:
        origen.rmdir()
    except OSError:
        pass


def migrar():
    """Muda los datos de %LOCALAPPDATA%\\Anime Studio Nuevo a la carpeta del programa (una sola vez)."""
    if not getattr(sys, "frozen", False) or os.environ.get("KIF_DATOS_FIJA"):
        return False
    nuevo, anterior = datos(), vieja()
    # Portable: no se lleva los datos de una instalación vieja de esta PC (la carpeta puede ir en un disco externo).
    if (nuevo / MARCA).is_file() or portable() or not anterior.is_dir() or anterior.resolve() == nuevo.resolve():
        nuevo.mkdir(parents=True, exist_ok=True)
        (nuevo / MARCA).touch(exist_ok=True)
        return False
    pares = []
    # El motor que bajó el asistente va al lado del programa, no dentro de datos.
    motor_viejo = anterior / "motor"
    if motor_viejo.is_dir():
        motor = motor_predeterminado()
        _mover(motor_viejo, motor)
        pares += _reemplazos(motor_viejo, motor)
    _mover(anterior, nuevo)
    pares += _reemplazos(anterior, nuevo)
    _corregir_rutas(nuevo, pares)
    (nuevo / MARCA).write_text(f"Datos mudados desde {anterior}\n", encoding="utf-8")
    return True


def _ubicacion_anterior():
    try:
        texto = (datos() / UBICACION).read_text(encoding="utf-8").strip()
    except (OSError, UnicodeDecodeError):
        return None
    return Path(texto) if texto else None


def _se_mudo():
    anterior = _ubicacion_anterior()
    return portable() and anterior is not None and os.path.normcase(str(anterior)) != os.path.normcase(str(programa()))


def reubicar():
    """Portable: si la carpeta cambió de lugar desde la última vez, corrige las rutas guardadas (preferencias del
    motor, entrenamientos, galería…) y la carpeta del motor elegida si estaba dentro. Después anota la ubicación."""
    if not portable() or os.environ.get("KIF_DATOS"):
        return False
    actual, anterior = programa(), _ubicacion_anterior()
    mudada = anterior is not None and os.path.normcase(str(anterior)) != os.path.normcase(str(actual))
    if mudada:
        pares = _reemplazos(anterior, actual)
        _corregir_rutas(datos(), pares)
        elegido = programa() / MOTOR_ELEGIDO
        try:
            texto = elegido.read_text(encoding="utf-8-sig")
            nuevo = texto
            for viejo, reemplazo in pares:
                nuevo = nuevo.replace(viejo, reemplazo)
            if nuevo != texto:
                elegido.write_text(nuevo, encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            pass
    if mudada or anterior is None:
        try:
            datos().mkdir(parents=True, exist_ok=True)
            (datos() / UBICACION).write_text(str(actual) + "\n", encoding="utf-8")
        except OSError:
            pass
    return mudada


def iniciar():
    """Punto de entrada de cada proceso del programa: muda lo viejo si hace falta y prepara el entorno.

    Un candado evita que dos procesos (la bandeja y el puente, por ejemplo) muden a la vez: el segundo espera."""
    import time
    candado = programa() / "datos.mudando"
    if getattr(sys, "frozen", False) and (not (datos() / MARCA).is_file() or _se_mudo()):
        fin = time.monotonic() + 900
        while True:
            try:
                descriptor = os.open(str(candado), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                break
            except FileExistsError:
                try:   # un candado de un proceso que se cortó hace más de 15 minutos no traba para siempre
                    if time.time() - candado.stat().st_mtime > 900:
                        candado.unlink()
                        continue
                except OSError:
                    pass
                if time.monotonic() > fin:
                    descriptor = None
                    break
                time.sleep(1)
            except OSError:
                descriptor = None
                break
        try:
            migrar()
            reubicar()
        except OSError:
            pass
        finally:
            if descriptor is not None:
                os.close(descriptor)
                try:
                    candado.unlink()
                except OSError:
                    pass
    if portable() and _ubicacion_anterior() is None:
        try:
            reubicar()   # primera vez: solo anota dónde está
        except OSError:
            pass
    return preparar_entorno()
