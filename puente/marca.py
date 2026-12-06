"""Copia del Python del motor con el icono y el nombre de Kizuna Image Forge.

Windows muestra en el Administrador de tareas el icono y la descripción del ejecutable. ComfyUI corre con
python.exe, así que aparecía como «Python». Se hace una copia al lado (KizunaImageForgeMotor.exe) con los recursos
de icono y versión reemplazados; si algo falla se sigue usando el python.exe original.
"""
import ctypes
from ctypes import wintypes
import os
from pathlib import Path
import shutil
import struct

NOMBRE = "KizunaImageForgeMotor.exe"
DESCRIPCION = "Kizuna Image Forge · Motor"
RT_ICON, RT_GROUP_ICON, RT_VERSION, RT_MANIFEST = 3, 14, 16, 24


def _alinear(datos):
    return datos + b"\0" * (-len(datos) % 4)


def _nodo(clave, valor=b"", hijos=(), tipo=1, largo_valor=None):
    """Bloque de VS_VERSIONINFO: largo, largo del valor, tipo, clave UTF-16, relleno, valor, hijos alineados."""
    cuerpo = _alinear(struct.pack("<HHH", 0, 0, 0) + (clave + "\0").encode("utf-16-le")) + valor
    for hijo in hijos:
        cuerpo = _alinear(cuerpo) + hijo
    if largo_valor is None:
        largo_valor = len(valor)
    return struct.pack("<HHH", len(cuerpo), largo_valor, tipo) + cuerpo[6:]


def _cadena(clave, valor):
    texto = (valor + "\0").encode("utf-16-le")
    return _nodo(clave, texto, largo_valor=len(texto) // 2)


def version_info(version):
    numeros = (list(map(int, str(version).split(".")))[:4] + [0, 0, 0, 0])[:4]
    ms, ls = (numeros[0] << 16) | numeros[1], (numeros[2] << 16) | numeros[3]
    fijo = struct.pack("<13I", 0xFEEF04BD, 0x00010000, ms, ls, ms, ls, 0x3F, 0, 0x40004, 1, 0, 0, 0)
    tabla = _nodo("0C0A04B0", hijos=[
        _cadena("CompanyName", "Kizuna Image Forge"),
        _cadena("FileDescription", DESCRIPCION),
        _cadena("ProductName", "Kizuna Image Forge"),
        _cadena("FileVersion", str(version)),
        _cadena("ProductVersion", str(version)),
        _cadena("OriginalFilename", NOMBRE),
    ])
    cadenas = _nodo("StringFileInfo", hijos=[tabla])
    variables = _nodo("VarFileInfo", hijos=[_nodo("Translation", struct.pack("<HH", 0x0C0A, 1200), tipo=0)])
    return _nodo("VS_VERSION_INFO", fijo, hijos=[cadenas, variables], tipo=0)


def _iconos(ico):
    datos = ico.read_bytes()
    _, tipo, cantidad = struct.unpack_from("<HHH", datos)
    if tipo != 1 or not cantidad:
        raise ValueError("icono inválido")
    imagenes, grupo = [], struct.pack("<HHH", 0, 1, cantidad)
    for i in range(cantidad):
        ancho, alto, colores, _, planos, bits, tamano, desde = struct.unpack_from("<BBBBHHII", datos, 6 + 16 * i)
        imagenes.append(datos[desde:desde + tamano])
        grupo += struct.pack("<BBBBHHIH", ancho, alto, colores, 0, planos, bits, tamano, i + 1)
    return imagenes, grupo


def _manifiesto(exe):
    """Lee el manifiesto del python.exe original para conservarlo."""
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.LoadLibraryExW.restype = wintypes.HMODULE
    k32.FindResourceW.restype = ctypes.c_void_p
    k32.FindResourceW.argtypes = [wintypes.HMODULE, ctypes.c_void_p, ctypes.c_void_p]
    k32.LoadResource.restype = ctypes.c_void_p
    k32.LoadResource.argtypes = [wintypes.HMODULE, ctypes.c_void_p]
    k32.LockResource.restype = ctypes.c_void_p
    k32.LockResource.argtypes = [ctypes.c_void_p]
    k32.SizeofResource.argtypes = [wintypes.HMODULE, ctypes.c_void_p]
    k32.FreeLibrary.argtypes = [wintypes.HMODULE]
    modulo = k32.LoadLibraryExW(str(exe), None, 0x2)  # LOAD_LIBRARY_AS_DATAFILE
    if not modulo:
        return None
    try:
        recurso = k32.FindResourceW(modulo, ctypes.c_void_p(1), ctypes.c_void_p(RT_MANIFEST))
        if not recurso:
            return None
        tamano = k32.SizeofResource(modulo, recurso)
        puntero = k32.LockResource(k32.LoadResource(modulo, recurso))
        return ctypes.string_at(puntero, tamano) if puntero else None
    finally:
        k32.FreeLibrary(modulo)


def _escribir_recursos(exe, ico, version, manifiesto):
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.BeginUpdateResourceW.restype = wintypes.HANDLE
    k32.BeginUpdateResourceW.argtypes = [wintypes.LPCWSTR, wintypes.BOOL]
    k32.UpdateResourceW.argtypes = [wintypes.HANDLE, ctypes.c_void_p, ctypes.c_void_p, wintypes.WORD,
                                    ctypes.c_void_p, wintypes.DWORD]
    k32.EndUpdateResourceW.argtypes = [wintypes.HANDLE, wintypes.BOOL]
    imagenes, grupo = _iconos(ico)
    recursos = [(RT_ICON, i + 1, img) for i, img in enumerate(imagenes)]
    recursos += [(RT_GROUP_ICON, 1, grupo), (RT_VERSION, 1, version_info(version))]
    if manifiesto:
        recursos.append((RT_MANIFEST, 1, manifiesto))
    manejador = k32.BeginUpdateResourceW(str(exe), True)
    if not manejador:
        raise OSError(ctypes.get_last_error(), "BeginUpdateResource")
    ok = True
    for tipo, nombre, datos in recursos:
        buffer = ctypes.create_string_buffer(datos, len(datos))
        if not k32.UpdateResourceW(manejador, ctypes.c_void_p(tipo), ctypes.c_void_p(nombre), 0x0C0A
                                   if tipo == RT_VERSION else 0, buffer, len(datos)):
            ok = False
            break
    if not k32.EndUpdateResourceW(manejador, not ok) or not ok:
        raise OSError(ctypes.get_last_error(), "UpdateResource")


def _es_venv(python):
    return any((carpeta / "pyvenv.cfg").is_file() for carpeta in (python.parent, python.parent.parent))


def motor_con_marca(python, ico, version):
    """Devuelve la ruta del Python con la marca (la crea o actualiza si hace falta) o el original si no se puede."""
    python = Path(python)
    if os.name != "nt" or python.suffix.lower() != ".exe" or _es_venv(python) or not Path(ico).is_file():
        return python
    copia = python.with_name(NOMBRE)
    marca = python.with_name(NOMBRE + ".version")
    firma = f"{version}|{python.stat().st_size}|{int(python.stat().st_mtime)}|{Path(ico).stat().st_size}"
    try:
        if copia.is_file() and marca.is_file() and marca.read_text(encoding="utf-8") == firma:
            return copia
        temporal = python.with_name(NOMBRE + ".tmp")
        shutil.copy2(python, temporal)
        _escribir_recursos(temporal, Path(ico), version, _manifiesto(python))
        os.replace(temporal, copia)
        marca.write_text(firma, encoding="utf-8")
        for viejo in ("AnimeStudioMotor.exe", "AnimeStudioMotor.exe.version"):  # nombre hasta 1.6.40
            try:
                python.with_name(viejo).unlink(missing_ok=True)
            except OSError:
                pass  # sigue abierto: se borra la próxima vez
        return copia
    except (OSError, ValueError, struct.error):
        try:
            python.with_name(NOMBRE + ".tmp").unlink(missing_ok=True)
        except OSError:
            pass
        return copia if copia.is_file() else python
