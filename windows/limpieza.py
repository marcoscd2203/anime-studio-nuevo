"""Limpieza inteligente: busca cachés y archivos que sobran, dice cuánto ocupa cada cosa y recomienda limpiar.

Cada categoría dice si es segura (caché que el programa vuelve a armar, restos de entrenamientos fallidos,
papelera vieja: viene marcada y se borra) o si conviene revisarla (LoRA que ninguna ficha usa, imágenes sueltas del
motor, datasets de LoRA ya entrenadas: no viene marcada y va a la Papelera de reciclaje, así se puede recuperar).
Aparte, «Comprimir» no borra nada: pasa a NTFS LZX los modelos y LoRA que todavía no lo están (ComfyUI los lee igual).
Los tamaños son lo que ocupa cada archivo en el disco (ya contando la compresión), o sea lo que de verdad se libera.
El análisis no toca nada; solo `limpiar` borra o comprime, y solo lo que se eligió.
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import threading
import time
from pathlib import Path

DIA = 86400
CADA = 7 * DIA            # cada cuánto se analiza solo
AVISO = 500 * 1024 ** 2   # desde cuánto recomendado avisa (500 MB)
IMAGENES = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp"}
MODELOS = {".safetensors", ".ckpt", ".pt", ".pth", ".bin", ".onnx", ".gguf", ".sft"}
MINIMO_COMPRIMIR = 20 * 1024 ** 2   # archivos más chicos no valen la pena
AHORRO_LZX = 0.18                   # lo que suele ahorrar LZX en pesos de modelos (medido: 16-24 %)
BASE_ENTRENAR = "anima-turbo-v1.1.safetensors"   # el entrenador la carga entera: queda sin comprimir


_TAMANO_COMPRIMIDO = None


def en_disco(path):
    """Bytes que el archivo ocupa de verdad en el disco (con la compresión de NTFS); fuera de Windows, el tamaño."""
    global _TAMANO_COMPRIMIDO
    path = str(path)
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes
        if _TAMANO_COMPRIMIDO is None:
            funcion = ctypes.WinDLL("kernel32", use_last_error=True).GetCompressedFileSizeW
            funcion.argtypes = (wintypes.LPCWSTR, ctypes.POINTER(wintypes.DWORD))
            funcion.restype = wintypes.DWORD
            _TAMANO_COMPRIMIDO = funcion
        alto = wintypes.DWORD(0)
        ctypes.set_last_error(0)
        bajo = _TAMANO_COMPRIMIDO(path, ctypes.byref(alto))
        if bajo != 0xFFFFFFFF or ctypes.get_last_error() == 0:
            return (alto.value << 32) + bajo
    return os.path.getsize(path)


def tamano(path):
    path = Path(path)
    try:
        if path.is_file():
            return en_disco(path)
        total = 0
        for f in path.rglob("*"):
            try:
                if f.is_file():
                    total += en_disco(f)
            except OSError:
                pass
        return total
    except OSError:
        return 0


def comprimido(path):
    try:
        return en_disco(path) < Path(path).stat().st_size * 0.97
    except OSError:
        return True


def antiguedad(path):
    try:
        return time.time() - Path(path).stat().st_mtime
    except OSError:
        return 0


def texto_mb(n):
    if n >= 1024 ** 3:
        return f"{n / 1024 ** 3:.2f} GB".replace(".", ",")
    return f"{max(n, 0) / 1024 ** 2:.0f} MB"


def categoria(clave, nombre, detalle, archivos, segura, papelera=False, comprimir=False):
    archivos = [Path(a) for a in archivos]
    if comprimir:   # no se borra nada: se libera lo que ahorra la compresión (estimado)
        bytes_ = int(sum(tamano(a) for a in archivos) * AHORRO_LZX)
    else:
        bytes_ = sum(tamano(a) for a in archivos)
    return {"clave": clave, "nombre": nombre, "detalle": detalle, "archivos": archivos, "bytes": bytes_,
            "segura": segura, "papelera": papelera, "comprimir": comprimir}


# Categorías -------------------------------------------------------------------------------------------------
def miniaturas_sobrantes(datos, galeria):
    """Miniaturas de imágenes que ya no existen o de una versión vieja de la misma imagen. Se vuelven a armar."""
    carpeta = Path(datos) / "miniaturas"
    if not carpeta.is_dir():
        return []
    vivos = set()
    if galeria and Path(galeria).is_dir():
        for raiz in (Path(galeria), Path(datos)):
            for base, carpetas, nombres in os.walk(raiz):
                carpetas[:] = [c for c in carpetas if c.lower() != "miniaturas"]
                for nombre in nombres:
                    if os.path.splitext(nombre)[1].lower() in IMAGENES:
                        ruta = os.path.join(base, nombre)
                        vivos.add(hashlib.sha1(ruta.lower().encode()).hexdigest()[:16])
        try:
            from puente.marco_retrato import ROSA, VERSION, VIOLETA
            for retrato in (Path(datos) / "retratos").glob("*"):
                for color in (ROSA, VIOLETA):
                    marca = f"{str(retrato).lower()}|marco{VERSION}|{color}"
                    vivos.add(hashlib.sha1(marca.encode()).hexdigest()[:16])
        except ImportError:
            pass
    ultimas, sobran = {}, []
    for archivo in carpeta.iterdir():
        partes = archivo.name.split("-")
        if not archivo.is_file() or len(partes) != 3 or not partes[1].isdigit():
            sobran.append(archivo)   # formato viejo o resto a medio escribir
            continue
        if partes[1] == "0":   # vista previa de una imagen recién generada (para el celular): sirve unos días
            if antiguedad(archivo) > 3 * DIA:
                sobran.append(archivo)
            continue
        if vivos and partes[0] not in vivos:
            sobran.append(archivo)
            continue
        llave = (partes[0], partes[2])
        previa = ultimas.get(llave)
        if previa is None:
            ultimas[llave] = archivo
        else:   # dos versiones de la misma imagen: sobra la de fecha más vieja
            vieja, nueva = sorted((previa, archivo), key=lambda f: int(f.name.split("-")[1]))
            sobran.append(vieja)
            ultimas[llave] = nueva
    return sobran


def entrenamientos_fallidos(datos):
    """Carpetas de entrenamientos que no terminaron (sin resultado) y tienen más de 2 días."""
    carpeta = Path(datos) / "entrenamientos"
    activos = set()
    for nombre in ("actual.json", "cola.json"):
        try:
            activos.add(json.dumps(json.loads((carpeta / nombre).read_text(encoding="utf-8")), ensure_ascii=False))
        except (OSError, ValueError):
            pass
    activos = " ".join(activos)
    propias = {"retratos", "anteriores", "galeria"}   # carpetas del programa, no trabajos
    return [d for d in carpeta.iterdir() if d.is_dir() and d.name.lower() not in propias
            and (d / "trabajo.json").is_file() and not (d / "resultado.json").is_file()
            and antiguedad(d) > 2 * DIA and d.name not in activos] if carpeta.is_dir() else []


def papelera_vieja(galeria):
    """Lo que está hace más de 30 días en la papelera de la galería."""
    carpeta = Path(galeria) / "_papelera" if galeria else None
    if not carpeta or not carpeta.is_dir():
        return []
    return [f for f in carpeta.rglob("*") if f.is_file() and antiguedad(f) > 30 * DIA]


def retratos_anteriores(datos):
    """Retratos reemplazados por el entrenador hace más de 90 días."""
    carpeta = Path(datos) / "retratos" / "anteriores"
    return [f for f in carpeta.iterdir() if f.is_file() and antiguedad(f) > 90 * DIA] if carpeta.is_dir() else []


def registros_viejos(datos, comfy):
    """Registros de sesiones anteriores y registros que crecieron demasiado."""
    candidatos = list(Path(datos).glob("*.anterior.log"))
    for log in [*Path(datos).glob("*.log"), *(Path(comfy).glob("*.log") if comfy else [])]:
        if log not in candidatos and tamano(log) > 20 * 1024 ** 2 and antiguedad(log) > 600:
            candidatos.append(log)
    return candidatos


def temporales_motor(comfy):
    """Vistas previas que ComfyUI deja en su carpeta temp."""
    carpeta = Path(comfy) / "temp" if comfy else None
    return [f for f in carpeta.iterdir() if antiguedad(f) > DIA] if carpeta and carpeta.is_dir() else []


def sueltas_motor(comfy, galeria):
    """Carpetas e imágenes en la salida de ComfyUI que no son la galería del programa (pruebas, comparaciones)."""
    salida = Path(comfy) / "output" if comfy else None
    if not salida or not salida.is_dir():
        return []
    protegidas = {"animestudionuevo", "kizunaimageforge"}
    galeria = Path(galeria).resolve() if galeria else None
    out = []
    for item in salida.iterdir():
        try:
            dentro = galeria is not None and (item.resolve() == galeria or galeria.is_relative_to(item.resolve()))
        except OSError:
            dentro = True
        if item.name.lower() in protegidas or dentro or item.name.startswith("_"):
            continue
        if (item.is_dir() or item.suffix.lower() in IMAGENES) and antiguedad(item) > 2 * DIA:
            out.append(item)
    return out


def loras_sin_uso(datos, loras):
    """LoRA que ninguna ficha, lote ni prompt guardado nombra, bajadas hace más de 14 días."""
    if not loras or not Path(loras).is_dir():
        return []
    texto = _texto_fichas(datos)
    if "safetensors" not in texto:   # sin fichas legibles no se puede saber qué se usa: no recomienda nada
        return []
    return [f for f in Path(loras).rglob("*.safetensors")
            if f.name.lower() not in texto and f.stem.lower() not in texto and antiguedad(f) > 14 * DIA]


def datasets_entrenados(datos):
    """Imágenes de datasets cuya LoRA ya se entrenó hace más de 30 días (sirven solo para reentrenar)."""
    carpeta = Path(datos) / "datasets"
    if not carpeta.is_dir():
        return []
    entrenados = set()
    for resultado in (Path(datos) / "entrenamientos").glob("*/trabajo.json"):
        try:
            trabajo = json.loads(resultado.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if (resultado.parent / "resultado.json").is_file() and trabajo.get("carpeta"):
            entrenados.add(str(Path(trabajo["carpeta"])).lower())
    return [d for d in carpeta.iterdir() if d.is_dir() and str(d).lower() in entrenados and antiguedad(d) > 30 * DIA]


def respaldos_viejos(datos):
    """Copias de LoRA que el entrenador guarda antes de reentrenar: de cada personaje queda la más nueva; las demás
    con más de 2 días, y también la última si tiene más de 60."""
    carpeta = Path(datos) / "entrenamientos" / "respaldos"
    if not carpeta.is_dir():
        return []
    grupos = {}
    for f in carpeta.glob("*.safetensors"):
        nombre = re.sub(r"-\d{8}(-\d{6})?$", "", f.stem).lower()
        grupos.setdefault(nombre, []).append(f)
    out = []
    for archivos in grupos.values():
        archivos.sort(key=lambda f: f.stat().st_mtime, reverse=True)
        out += [f for f in archivos[1:] if antiguedad(f) > 2 * DIA]
        if antiguedad(archivos[0]) > 60 * DIA:
            out.append(archivos[0])
    return out


def _huella(path):
    """Hash del archivo entero: solo se calcula para archivos del mismo tamaño exacto."""
    h = hashlib.sha1()
    with open(path, "rb") as f:
        for bloque in iter(lambda: f.read(4 * 1024 ** 2), b""):
            h.update(bloque)
    return h.hexdigest()


def loras_duplicadas(datos, loras):
    """LoRA idénticas byte a byte con otro nombre. Queda la que nombran las fichas (o la más vieja)."""
    if not loras or not Path(loras).is_dir():
        return []
    por_tamano = {}
    for f in Path(loras).rglob("*.safetensors"):
        try:
            por_tamano.setdefault(f.stat().st_size, []).append(f)
        except OSError:
            pass
    texto = _texto_fichas(datos)
    out = []
    for archivos in por_tamano.values():
        if len(archivos) < 2:
            continue
        por_huella = {}
        for f in archivos:
            try:
                por_huella.setdefault(_huella(f), []).append(f)
            except OSError:
                pass
        for iguales in por_huella.values():
            if len(iguales) < 2:
                continue
            iguales.sort(key=lambda f: (f.name.lower() not in texto and f.stem.lower() not in texto, f.stat().st_mtime))
            out += iguales[1:]
    return out


def descargas_cortadas(datos, comfy):
    """Descargas que quedaron a medias hace más de 3 días (modelos, LoRA, herramientas, actualizaciones)."""
    carpetas = [Path(datos) / "herramientas", Path(datos) / "actualizaciones"]
    if comfy:
        carpetas.append(Path(comfy) / "models")
    out = []
    for carpeta in carpetas:
        if carpeta.is_dir():
            for patron in ("*.part", "*.part.json", "*.descargando", "*.tmp"):
                out += [f for f in carpeta.rglob(patron) if f.is_file() and antiguedad(f) > 3 * DIA]
    return out


def cache_pip():
    """Caché de descargas de Python (pip): se usó para instalar las herramientas del entrenador."""
    base = os.environ.get("LOCALAPPDATA")
    carpeta = Path(base) / "pip" / "cache" if base else None
    return [d for d in carpeta.iterdir()] if carpeta and carpeta.is_dir() else []


def _incomprimibles(datos):
    try:
        return set(json.loads((Path(datos) / "limpieza_incomprimibles.json").read_text(encoding="utf-8")))
    except (OSError, ValueError, TypeError):
        return set()


def _marca(path):
    st = Path(path).stat()
    return f"{str(path).lower()}|{st.st_size}|{int(st.st_mtime)}"


def sin_comprimir(datos, comfy, excluir=()):
    """Modelos, LoRA y modelos del entrenador que todavía no están comprimidos. Quedan afuera el modelo elegido para
    crear y la base del entrenador (se cargan más rápido sin comprimir) y lo que ya se probó y no achica."""
    carpetas = [Path(datos) / "herramientas" / "modelos", Path(datos) / "entrenamientos" / "respaldos"]
    if comfy:
        carpetas.insert(0, Path(comfy) / "models")
    excluir = {str(n).lower() for n in (*excluir, BASE_ENTRENAR) if n}
    probados = _incomprimibles(datos)
    out = []
    for carpeta in carpetas:
        if not carpeta.is_dir():
            continue
        for f in carpeta.rglob("*"):
            try:
                if (f.suffix.lower() not in MODELOS or f.name.lower() in excluir or not f.is_file()
                        or f.stat().st_size < MINIMO_COMPRIMIR or antiguedad(f) < 3600 or comprimido(f)
                        or _marca(f) in probados):
                    continue
            except OSError:
                continue
            out.append(f)
    return out


def comprimir(path):
    """Comprime un archivo con NTFS LZX, sin ventana. Devuelve los bytes ahorrados (0 si no se pudo o no achica)."""
    if os.name != "nt":
        return 0
    antes = en_disco(path)
    try:
        subprocess.run(["compact", "/c", "/q", "/i", "/exe:lzx", str(path)], capture_output=True, timeout=3600,
                       creationflags=subprocess.CREATE_NO_WINDOW)
    except (OSError, subprocess.SubprocessError):
        return 0
    return max(antes - en_disco(path), 0)


def _texto_fichas(datos):
    texto = []
    for json_ in [*Path(datos).glob("*.json"), *(Path(datos) / "entrenamientos").glob("*.json")]:
        try:
            texto.append(json_.read_text(encoding="utf-8", errors="ignore").lower())
        except OSError:
            pass
    return "\n".join(texto)


def espacio_libre(*carpetas):
    """[(unidad, libres, total)] de los discos donde están las carpetas, sin repetir."""
    vistos, out = set(), []
    for carpeta in carpetas:
        if not carpeta:
            continue
        unidad = Path(carpeta).anchor or str(carpeta)
        if unidad.lower() in vistos or not Path(carpeta).exists():
            continue
        vistos.add(unidad.lower())
        try:
            uso = shutil.disk_usage(carpeta)
        except OSError:
            continue
        out.append((unidad.rstrip("\\/"), uso.free, uso.total))
    return out


def texto_libre(*carpetas):
    return " · ".join(f"Libre en {u} {texto_mb(libre)} de {texto_mb(total)}"
                      for u, libre, total in espacio_libre(*carpetas))


def analizar(datos, galeria=None, comfy=None, loras=None, excluir=()):
    """Lista de categorías con algo para limpiar, de la más pesada a la más liviana."""
    pasos = [
        ("miniaturas", "Miniaturas que sobran", "Vistas chicas de imágenes borradas o cambiadas. "
         "El programa las vuelve a armar si hacen falta.", lambda: miniaturas_sobrantes(datos, galeria), True, False),
        ("entrenamientos", "Entrenamientos que no terminaron", "Carpetas de entrenamientos cortados o fallidos "
         "de hace más de 2 días.", lambda: entrenamientos_fallidos(datos), True, False),
        ("papelera", "Papelera vieja de la galería", "Imágenes borradas hace más de 30 días.",
         lambda: papelera_vieja(galeria), True, False),
        ("temporales", "Temporales del motor", "Vistas previas que ComfyUI deja en su carpeta temp.",
         lambda: temporales_motor(comfy), True, False),
        ("registros", "Registros viejos", "Registros de sesiones anteriores o de más de 20 MB.",
         lambda: registros_viejos(datos, comfy), True, False),
        ("retratos", "Retratos reemplazados", "Retratos anteriores guardados hace más de 90 días al poner uno "
         "nuevo.", lambda: retratos_anteriores(datos), True, False),
        ("descargas", "Descargas cortadas", "Descargas de modelos o herramientas que quedaron a medias hace más de "
         "3 días.", lambda: descargas_cortadas(datos, comfy), True, False),
        ("pip", "Caché de instalación de Python", "Paquetes que se bajaron para instalar las herramientas del "
         "entrenador. Si hacen falta, se vuelven a bajar.", cache_pip, True, False),
        ("comprimir", "Modelos y LoRA sin comprimir", "No se borra nada: se comprimen con NTFS LZX (ocupan ~18 % "
         "menos y se usan igual). Quedan sin comprimir el modelo elegido para crear y la base del entrenador.",
         lambda: sin_comprimir(datos, comfy, excluir), True, False),
        ("duplicadas", "LoRA repetidas", "Archivos idénticos con otro nombre; queda el que usan las fichas. "
         "Van a la Papelera de reciclaje.", lambda: loras_duplicadas(datos, loras), False, True),
        ("respaldos", "Respaldos de LoRA reentrenadas", "Copias que se guardan antes de reentrenar; de cada "
         "personaje queda la más nueva. Van a la Papelera de reciclaje.", lambda: respaldos_viejos(datos), False,
         True),
        ("loras", "LoRA que ninguna ficha usa", "No las nombra ninguna ficha, lote ni prompt guardado. "
         "Revisalas: van a la Papelera de reciclaje.", lambda: loras_sin_uso(datos, loras), False, True),
        ("sueltas", "Imágenes sueltas del motor", "Pruebas y comparaciones en la salida de ComfyUI, fuera de la "
         "galería. Van a la Papelera de reciclaje.", lambda: sueltas_motor(comfy, galeria), False, True),
        ("datasets", "Datasets ya entrenados", "Imágenes de LoRA entrenadas hace más de 30 días; solo sirven para "
         "reentrenar. Van a la Papelera de reciclaje.", lambda: datasets_entrenados(datos), False, True),
    ]
    out, vistos = [], set()
    for clave, nombre, detalle, buscar, segura, papelera in pasos:
        try:
            archivos = buscar()
        except OSError:
            continue
        # un archivo va en una sola categoría (la primera que lo encuentra): una LoRA repetida y sin uso no se
        # manda dos veces a la Papelera
        archivos = [a for a in archivos if str(a).lower() not in vistos]
        vistos.update(str(a).lower() for a in archivos)
        if archivos:
            out.append(categoria(clave, nombre, detalle, archivos, segura, papelera, clave == "comprimir"))
    # lo que se va a borrar no se comprime
    for c in out:
        if c["comprimir"]:
            borrar = {str(a).lower() for o in out if not o["comprimir"] for a in o["archivos"]}
            c["archivos"] = [a for a in c["archivos"] if str(a).lower() not in borrar]
    return sorted([c for c in out if c["archivos"]], key=lambda c: -c["bytes"])


def recomendado(categorias):
    return sum(c["bytes"] for c in categorias if c["segura"])


def limpiar(categorias, claves, enviar=None, progreso=None, datos=None):
    """Borra las categorías elegidas. Las de revisar van a la Papelera de reciclaje con `enviar(path) -> bool`
    (por defecto, la de Windows); la de comprimir comprime. `progreso(texto)` cuenta por dónde va.
    Devuelve (bytes liberados, cantidad de errores)."""
    enviar = enviar or a_papelera
    liberado, errores = 0, 0
    elegidas = [c for c in categorias if c["clave"] in claves]
    elegidas.sort(key=lambda c: c["comprimir"])   # primero se borra; comprimir (lo más lento) va al final
    for c in elegidas:
        total = len(c["archivos"])
        for n, archivo in enumerate(c["archivos"], 1):
            if progreso:
                progreso(f"{c['nombre']}: {n} de {total}" + (f" · {archivo.name}" if c["comprimir"] else "") + "…")
            if c["comprimir"]:
                ahorro = comprimir(archivo) if archivo.exists() else 0
                liberado += ahorro
                if not ahorro:   # en uso, o no achica: no se vuelve a proponer
                    errores += 0 if _anotar_incomprimible(datos, archivo) else 1
                continue
            peso = tamano(archivo)
            try:
                if c["papelera"]:
                    if not enviar(archivo):
                        errores += 1
                        continue
                elif archivo.is_dir():
                    shutil.rmtree(archivo)
                else:
                    archivo.unlink(missing_ok=True)
                liberado += peso
            except OSError:
                errores += 1
    return liberado, errores


def _anotar_incomprimible(datos, archivo):
    """Anota un archivo que no achicó. Si está abierto (motor usándolo) no se anota y cuenta como error."""
    try:
        with open(archivo, "r+b"):
            pass
    except OSError:
        return False
    if datos:
        lista = _incomprimibles(datos)
        try:
            lista.add(_marca(archivo))
            (Path(datos) / "limpieza_incomprimibles.json").write_text(json.dumps(sorted(lista)[-500:]),
                                                                     encoding="utf-8")
        except OSError:
            pass
    return True


def a_papelera(path):
    """Manda un archivo o carpeta a la Papelera de reciclaje de Windows, sin diálogos ni sonido."""
    if os.name != "nt":
        return False
    import ctypes
    from ctypes import wintypes

    class SHFILEOPSTRUCTW(ctypes.Structure):
        _fields_ = [("hwnd", wintypes.HWND), ("wFunc", wintypes.UINT), ("pFrom", wintypes.LPCWSTR),
                    ("pTo", wintypes.LPCWSTR), ("fFlags", ctypes.c_uint16), ("fAnyOperationsAborted", wintypes.BOOL),
                    ("hNameMappings", ctypes.c_void_p), ("lpszProgressTitle", wintypes.LPCWSTR)]

    # FO_DELETE con FOF_ALLOWUNDO | FOF_NOCONFIRMATION | FOF_SILENT | FOF_NOERRORUI | FOF_NOCONFIRMMKDIR
    op = SHFILEOPSTRUCTW(None, 3, str(Path(path).resolve()) + "\0", None, 0x0040 | 0x0010 | 0x0004 | 0x0400 | 0x0200,
                         False, None, None)
    return ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op)) == 0 and not op.fAnyOperationsAborted


def rutas(engine, galeria):
    """(galería, carpeta de ComfyUI, carpeta de LoRA) a partir del motor configurado."""
    try:
        main = engine.paths()[1]
    except Exception:   # el escritorio del puente no tiene paths(): se lee la preferencia
        main = _preferencia(getattr(engine, "preferences", None), "motor/main")
    comfy = Path(main).parent if main else None
    return galeria, comfy, (comfy / "models" / "loras") if comfy else None


def _preferencia(preferencias, clave):
    """Lee una preferencia con un QSettings propio sobre el mismo archivo (sirve desde otro hilo)."""
    try:
        from PySide6.QtCore import QSettings
        propias = QSettings(preferencias.fileName(), preferencias.format())
        return propias.value(clave, "", type=str)
    except Exception:
        return ""


def modelo_elegido(preferencias):
    """El modelo con el que se crea (se carga más rápido sin comprimir)."""
    return _preferencia(preferencias, "crear/modelo")


class Servicio:
    """Análisis y limpieza en segundo plano, para pedirlos desde el celular (el puente consulta `estado`)."""

    def __init__(self):
        self.lock = threading.Lock()
        self.fase, self.categorias, self.texto, self.libre, self.hora = "nada", [], "", "", 0

    def estado(self):
        with self.lock:
            return {"estado": self.fase, "texto": self.texto, "libre": self.libre, "hora": self.hora,
                    "recomendado": texto_mb(recomendado(self.categorias)),
                    "categorias": [{"clave": c["clave"], "nombre": c["nombre"], "detalle": c["detalle"],
                                    "bytes": c["bytes"], "tamano": ("≈ " if c["comprimir"] else "") + texto_mb(c["bytes"]),
                                    "cantidad": len(c["archivos"]), "segura": c["segura"],
                                    "papelera": c["papelera"], "comprimir": c["comprimir"]} for c in self.categorias]}

    def _correr(self, fase, texto, trabajo):
        with self.lock:
            if self.fase in ("analizando", "limpiando"):
                return False
            self.fase, self.texto = fase, texto
        threading.Thread(target=trabajo, daemon=True).start()
        return True

    def analizar(self, datos, galeria, comfy, loras, excluir=()):
        def trabajo():
            try:
                encontradas = analizar(datos, galeria, comfy, loras, excluir)
            except Exception:
                encontradas = []
            with self.lock:
                self.fase, self.categorias, self.hora = "listo", encontradas, time.time()
                self.libre = texto_libre(comfy, datos)
                total = sum(c["bytes"] for c in encontradas)
                self.texto = (f"Se pueden liberar {texto_mb(total)}." if encontradas
                              else "Está todo limpio: no hay nada que valga la pena borrar.")
        return self._correr("analizando", "Analizando…", trabajo)

    def limpiar(self, claves, datos, comfy=None):
        with self.lock:
            categorias = list(self.categorias)
        if not any(c["clave"] in claves for c in categorias):
            return False

        def avance(texto):
            with self.lock:
                self.texto = texto

        def trabajo():
            try:
                liberado, errores = limpiar(categorias, set(claves), progreso=avance, datos=datos)
            except Exception:
                liberado, errores = 0, 1
            texto = f"Listo: se liberaron {texto_mb(liberado)}."
            if errores:
                texto += f" {errores} archivo(s) no se pudieron tocar (en uso o sin permiso)."
            with self.lock:
                self.fase, self.texto = "listo", texto
                self.categorias = [c for c in self.categorias if c["clave"] not in claves]
                self.libre = texto_libre(comfy, datos)
        return self._correr("limpiando", "Limpiando…", trabajo)


SERVICIO = Servicio()


def toca_analizar(ultima):
    """True si pasó una semana desde el último análisis automático."""
    try:
        return time.time() - float(ultima or 0) > CADA
    except (TypeError, ValueError):
        return True


if __name__ == "__main__":   # para probar: python -m windows.limpieza
    datos = Path(os.environ.get("LOCALAPPDATA", ".")) / "Anime Studio Nuevo"
    comfy = Path(os.environ.get("KIF_COMFY", r"F:\Kizuna Image Forge\motor\ComfyUI_windows_portable\ComfyUI"))
    for c in analizar(datos, None, comfy, comfy / "models" / "loras"):
        print(f"{texto_mb(c['bytes']):>10}  {c['nombre']} ({len(c['archivos'])}) {'segura' if c['segura'] else ''}")
    print(texto_libre(comfy, datos))
