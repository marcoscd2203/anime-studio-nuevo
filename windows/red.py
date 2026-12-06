"""Red local y firewall de Windows para la conexión con la APK."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from PySide6.QtNetwork import QAbstractSocket, QNetworkInterface

HTTP_PORT = 8870
DISCOVERY_PORT = 8871
RULES = {"KizunaImageForge.Puente.8870": ("TCP", HTTP_PORT, "Kizuna Image Forge - Puente móvil"),
         "KizunaImageForge.Busqueda.8871": ("UDP", DISCOVERY_PORT, "Kizuna Image Forge - Búsqueda desde el celular")}
# Solo la red local y Tailscale pueden entrar, en cualquier perfil (privada o pública): así una red que Windows
# vuelve a marcar como pública no rompe la conexión del teléfono.
OLD_RULES = ("AnimeStudioNuevo.Puente.8870", "AnimeStudioNuevo.Busqueda.8871")  # nombre hasta 1.6.40
REMOTE = "LocalSubnet,100.64.0.0/10"
VIRTUAL = ("vethernet", "virtualbox", "vmware", "hyper-v", "loopback", "bluetooth", "wsl", "docker")
NO_WINDOW = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0


def executable():
    return str(Path(sys.executable).resolve())


def local_addresses():
    """IPv4 utilizables por el teléfono, la más probable primero: [(ip, nombre, tipo)]."""
    found = []
    for interface in QNetworkInterface.allInterfaces():
        flags = interface.flags()
        if not (flags & QNetworkInterface.InterfaceFlag.IsUp and flags & QNetworkInterface.InterfaceFlag.IsRunning):
            continue
        if flags & QNetworkInterface.InterfaceFlag.IsLoopBack:
            continue
        name = interface.humanReadableName()
        lowered = name.lower()
        for entry in interface.addressEntries():
            ip = entry.ip()
            if ip.protocol() != QAbstractSocket.NetworkLayerProtocol.IPv4Protocol or ip.isLinkLocal():
                continue
            text = ip.toString()
            first, second = (int(part) for part in text.split(".")[:2])
            if first == 100 and 64 <= second <= 127 or "tailscale" in lowered:
                kind = "tailscale"
            elif any(mark in lowered for mark in VIRTUAL):
                kind = "virtual"
            elif interface.type() == QNetworkInterface.InterfaceType.Wifi or "wi-fi" in lowered or "wlan" in lowered:
                kind = "wifi"
            else:
                kind = "ethernet"
            found.append((text, name, kind))
    order = {"wifi": 0, "ethernet": 0, "tailscale": 2, "virtual": 3}
    private = lambda ip: ip.startswith(("192.168.", "10.")) or ip.startswith("172.") and 16 <= int(ip.split(".")[1]) <= 31
    return sorted(found, key=lambda item: (order[item[2]], not private(item[0]), item[0]))


def powershell(script, timeout=25):
    result = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
                            capture_output=True, text=True, timeout=timeout, creationflags=NO_WINDOW)
    return result.stdout.strip()


def diagnose():
    """Estado de la red y las reglas del firewall. Tarda unos segundos: llamar fuera del hilo de la UI."""
    names = ",".join(f"'{name}'" for name in RULES)
    script = f"""
$rules = foreach ($n in @({names})) {{
  $r = Get-NetFirewallRule -Name $n -ErrorAction SilentlyContinue
  if ($r) {{ [pscustomobject]@{{ name=$n; enabled=[string]$r.Enabled; action=[string]$r.Action;
     profile=[string]$r.Profile; program=($r | Get-NetFirewallApplicationFilter).Program;
     remote=(@(($r | Get-NetFirewallAddressFilter).RemoteAddress) -join ',') }} }}
}}
$profiles = Get-NetConnectionProfile | ForEach-Object {{ [pscustomobject]@{{ alias=$_.InterfaceAlias; category=[string]$_.NetworkCategory }} }}
[pscustomobject]@{{ rules=@($rules); profiles=@($profiles) }} | ConvertTo-Json -Depth 4 -Compress
"""
    data = None
    for _ in range(3):   # PowerShell a veces tarda o falla al arrancar Windows: reintenta antes de avisar
        try:
            data = json.loads(powershell(script) or "{}")
            if data:
                break
        except (ValueError, OSError, subprocess.SubprocessError):
            data = None
    if not data:
        return {"error": "No se pudo revisar el firewall ahora. Se vuelve a intentar solo."}
    exe = executable().lower()
    rules = {rule["name"]: rule for rule in data.get("rules") or []}
    missing = [name for name in RULES if name not in rules or rules[name]["enabled"] != "True"
               or rules[name]["action"] != "Allow"
               or (rules[name].get("program") or "").lower() != exe
               or not (rules[name]["profile"] == "Any" or "Public" in rules[name]["profile"])
               or "100.64.0.0" not in (rules[name].get("remote") or "")]
    profiles = data.get("profiles") or []
    if isinstance(profiles, dict):
        profiles = [profiles]
    # Reglas viejas (solo perfil privado): una red pública las deja sin efecto. Las nuevas cubren todos los perfiles.
    any_profile = not missing and all(rules[name]["profile"] in ("Any", "Domain, Private, Public")
                                      or "Public" in rules[name]["profile"] for name in RULES)
    # Tailscale y adaptadores virtuales no cuentan: el teléfono entra por el Wi‑Fi/Ethernet o por Funnel (local).
    ignored = lambda alias: "tailscale" in alias.lower() or any(mark in alias.lower() for mark in VIRTUAL)
    public = [] if any_profile else [item["alias"] for item in profiles
                                     if item.get("category") == "Public" and not ignored(item.get("alias", ""))]
    return {"firewall_ok": not missing, "faltan": missing, "redes": profiles, "publicas": public}


def is_admin():
    try:
        import ctypes
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except (AttributeError, OSError):
        return False


def run_elevated(script):
    """Ejecuta un script de PowerShell como administrador. Windows muestra el aviso de UAC (salvo que el programa ya
    corra como administrador)."""
    folder = Path(tempfile.mkdtemp(prefix="animestudio-"))
    path, log = folder / "red.ps1", folder / "red.log"
    path.write_text("$ErrorActionPreference = 'Stop'\ntry {\n" + script +
                    f"\n'OK' | Set-Content -LiteralPath '{log}'\n}} catch {{ $_.Exception.Message | "
                    f"Set-Content -LiteralPath '{log}' }}\n", encoding="utf-8-sig")
    launcher = (f"try {{ Start-Process powershell -Verb RunAs -WindowStyle Hidden -Wait -ArgumentList "
                f"'-NoProfile -ExecutionPolicy Bypass -File \"{path}\"' }} catch {{ 'CANCELADO' }}")
    try:
        answer = powershell(launcher, timeout=180)
    except (OSError, subprocess.SubprocessError):
        return False, "No se pudo pedir permisos de administrador."
    if "CANCELADO" in answer:
        return False, "Se canceló el permiso de administrador."
    try:
        text = log.read_text(encoding="utf-8-sig").strip()
    except OSError:
        return False, "Windows no aplicó el cambio."
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    return text == "OK", "" if text == "OK" else text


def fix_firewall():
    exe = executable().replace("'", "''")
    lines = [f"Remove-NetFirewallRule -Name '{name}' -ErrorAction SilentlyContinue" for name in OLD_RULES]
    for name, (protocol, port, display) in RULES.items():
        lines.append(f"Remove-NetFirewallRule -Name '{name}' -ErrorAction SilentlyContinue")
        lines.append(f"New-NetFirewallRule -Name '{name}' -DisplayName '{display}' -Direction Inbound "
                     f"-Action Allow -Profile Any -RemoteAddress {REMOTE} -Program '{exe}' "
                     f"-Protocol {protocol} -LocalPort {port} | Out-Null")
    return run_elevated("\n".join(lines))


def make_private(aliases):
    lines = [f"Set-NetConnectionProfile -InterfaceAlias '{alias.replace(chr(39), chr(39) * 2)}' -NetworkCategory Private"
             for alias in aliases]
    return run_elevated("\n".join(lines))
