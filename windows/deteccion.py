"""Búsqueda de instalaciones de ComfyUI en las unidades de la PC."""
import os
import string
import sys
from pathlib import Path

SKIP = {"windows", "program files", "program files (x86)", "programdata", "$recycle.bin",
        "system volume information", "node_modules", ".git", "site-packages", "__pycache__",
        "appdata", "models", "output", "input", "custom_nodes", "temp", "tmp", "steamapps"}
PYTHONS = ("python_embeded/python.exe", "python_embedded/python.exe", "venv/Scripts/python.exe",
           ".venv/Scripts/python.exe", "../python_embeded/python.exe", "../venv/Scripts/python.exe",
           "../.venv/Scripts/python.exe")


def install_from(comfy_dir):
    """Devuelve (python, main) si la carpeta es un ComfyUI con intérprete propio."""
    comfy_dir = Path(comfy_dir)
    main = comfy_dir / "main.py"
    if not main.is_file() or not (comfy_dir / "comfy").is_dir():
        return None
    for relative in PYTHONS:
        python = Path(os.path.normpath(comfy_dir / relative))
        if python.is_file():
            return str(python), str(Path(os.path.normpath(main)))
    return None


def roots():
    home = Path.home()
    yield from (home / "Desktop", home / "Documents", home / "Downloads", home)
    for letter in string.ascii_uppercase[2:]:
        drive = Path(f"{letter}:/")
        if drive.exists():
            yield drive


HINTS = ("comfy", "anime", "studio", "stable", "diffusion", "engine", "portable", "ai", "sd", "respaldo")


def bundled_installs():
    """El motor que trae el setup completo (carpeta «motor» al lado del programa) y el de la instalación
    automática (la misma carpeta, o LOCALAPPDATA/Anime Studio Nuevo/motor en versiones viejas)."""
    bases = []
    if getattr(sys, "frozen", False):
        bases.append(Path(sys.executable).resolve().parent / "motor")
    from windows import rutas
    bases += [rutas.motor_predeterminado(), rutas.programa() / "motor", rutas.vieja() / "motor"]
    found = []
    for base in bases:
        result = install_from(base / "ComfyUI_windows_portable" / "ComfyUI")
        if result and result not in found:
            found.append(result)
    return found


def find_installs(max_depth=6, budget=25_000, seconds=25):
    """Recorre primero las carpetas con nombres prometedores y se detiene por tiempo o presupuesto."""
    import heapq
    import time
    deadline = time.monotonic() + seconds
    found = bundled_installs()
    seen, queued = {os.path.realpath(main).lower() for _, main in found}, set()
    heap, order = [], 0
    for root in roots():
        heapq.heappush(heap, (0, order, str(root), 0))
        order += 1
    visited = 0
    while heap and visited < budget and time.monotonic() < deadline:
        _, _, folder, depth = heapq.heappop(heap)
        key = folder.lower()
        if key in queued:
            continue
        queued.add(key)
        visited += 1
        try:
            entries = [entry for entry in os.scandir(folder) if entry.is_dir(follow_symlinks=False)]
        except OSError:
            continue
        for entry in entries:
            name = entry.name.lower()
            if name == "comfyui":
                result = install_from(entry.path)
                real = os.path.realpath(result[1]).lower() if result else ""
                if result and real not in seen:
                    seen.add(real)
                    found.append(result)
                continue
            if depth < max_depth and name not in SKIP and not name.startswith((".", "$")):
                bonus = 4 if any(hint in name for hint in HINTS) else 0
                heapq.heappush(heap, (depth + 1 - bonus, order, entry.path, depth + 1))
                order += 1
    return found


def output_folder(main):
    """Carpeta donde ComfyUI guarda las imágenes de Kizuna Image Forge."""
    return Path(main).parent / "output" / "AnimeStudioNuevo" if main else None


def models_folder(main):
    return Path(main).parent / "models" if main else None
