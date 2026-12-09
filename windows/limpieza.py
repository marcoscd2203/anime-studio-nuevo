"""Limpieza inteligente: busca cachés y archivos que sobran, dice cuánto ocupa cada cosa y recomienda limpiar.

Cada categoría dice si es segura (caché que el programa vuelve a armar, restos de entrenamientos fallidos,
papelera vieja: viene marcada y se borra) o si conviene revisarla (LoRA que ninguna ficha usa, imágenes sueltas del
motor, datasets de LoRA ya entrenadas: no viene marcada y va a la Papelera de reciclaje, así se puede recuperar).
El análisis no toca nada; solo `limpiar` borra, y solo lo que se eligió.
"""
import hashlib
import json
import os
import shutil
import time
from pathlib import Path

DIA = 86400
CADA = 7 * DIA            # cada cuánto se analiza solo
AVISO = 500 * 1024 ** 2   # desde cuánto recomendado avisa (500 MB)
IMAGENES = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp"}


def tamano(path):
    path = Path(path)
    try:
        if path.is_file():
            return path.stat().st_size
        return sum(f.stat().st_size for f in path.rglob("*") if f.is_file())
    except OSError:
        return 0


def antiguedad(path):
    try:
        return time.time() - Path(path).stat().st_mtime
    except OSError:
        return 0


def texto_mb(n):
    if n >= 1024 ** 3:
        return f"{n / 1024 ** 3:.2f} GB".replace(".", ",")
    return f"{max(n, 0) / 1024 ** 2:.0f} MB"


def categoria(clave, nombre, detalle, archivos, segura, papelera=False):
    archivos = [Path(a) for a in archivos]
    return {"clave": clave, "nombre": nombre, "detalle": detalle, "archivos": archivos,
            "bytes": sum(tamano(a) for a in archivos), "segura": segura, "papelera": papelera}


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
    texto = []
    for json_ in [*Path(datos).glob("*.json"), *(Path(datos) / "entrenamientos").glob("*.json")]:
        try:
            texto.append(json_.read_text(encoding="utf-8", errors="ignore").lower())
        except OSError:
            pass
    texto = "\n".join(texto)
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


def analizar(datos, galeria=None, comfy=None, loras=None):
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
        ("loras", "LoRA que ninguna ficha usa", "No las nombra ninguna ficha, lote ni prompt guardado. "
         "Revisalas: van a la Papelera de reciclaje.", lambda: loras_sin_uso(datos, loras), False, True),
        ("sueltas", "Imágenes sueltas del motor", "Pruebas y comparaciones en la salida de ComfyUI, fuera de la "
         "galería. Van a la Papelera de reciclaje.", lambda: sueltas_motor(comfy, galeria), False, True),
        ("datasets", "Datasets ya entrenados", "Imágenes de LoRA entrenadas hace más de 30 días; solo sirven para "
         "reentrenar. Van a la Papelera de reciclaje.", lambda: datasets_entrenados(datos), False, True),
    ]
    out = []
    for clave, nombre, detalle, buscar, segura, papelera in pasos:
        try:
            archivos = buscar()
        except OSError:
            continue
        if archivos:
            out.append(categoria(clave, nombre, detalle, archivos, segura, papelera))
    return sorted(out, key=lambda c: -c["bytes"])


def recomendado(categorias):
    return sum(c["bytes"] for c in categorias if c["segura"])


def limpiar(categorias, claves, enviar=None):
    """Borra las categorías elegidas. Las de revisar van a la Papelera de reciclaje con `enviar(path) -> bool`
    (por defecto, la de Windows). Devuelve (bytes liberados, cantidad de errores)."""
    enviar = enviar or a_papelera
    liberado, errores = 0, 0
    for c in categorias:
        if c["clave"] not in claves:
            continue
        for archivo in c["archivos"]:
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
    except Exception:
        main = None
    comfy = Path(main).parent if main else None
    return galeria, comfy, (comfy / "models" / "loras") if comfy else None


def toca_analizar(ultima):
    """True si pasó una semana desde el último análisis automático."""
    try:
        return time.time() - float(ultima or 0) > CADA
    except (TypeError, ValueError):
        return True


if __name__ == "__main__":   # para probar: python -m windows.limpieza
    datos = Path(os.environ.get("LOCALAPPDATA", ".")) / "Anime Studio Nuevo"
    for c in analizar(datos):
        print(f"{texto_mb(c['bytes']):>10}  {c['nombre']} ({len(c['archivos'])})")
