# Regla del Firewall de Windows para Kizuna Image Forge: permite que el celular llegue al puente (TCP 8870) y a la
# búsqueda en la red (UDP 8871) sin que Windows pregunte «Permitir o Rechazar». La regla va por programa, en redes
# privadas y de dominio. El setup (que corre como administrador) la crea al terminar de instalar; -Comprobar solo
# revisa si existe.
param(
    [Parameter(Mandatory = $true)][string]$Programa,
    [switch]$Comprobar
)

$nombre = 'Kizuna Image Forge'

function Test-Regla {
    $filtros = Get-NetFirewallApplicationFilter -ErrorAction SilentlyContinue | Where-Object { $_.Program -eq $Programa }
    foreach ($filtro in $filtros) {
        $regla = $filtro | Get-NetFirewallRule -ErrorAction SilentlyContinue
        if ($regla -and $regla.Enabled -eq 'True' -and $regla.Direction -eq 'Inbound' -and $regla.Action -eq 'Allow' -and
            ($regla.Profile -eq 'Any' -or $regla.Profile -match 'Private')) {
            return $true
        }
    }
    return $false
}

if ($Comprobar) {
    if (Test-Regla) { exit 0 } else { exit 1 }
}

# Hasta 1.6.40 el programa se llamaba Anime Studio Nuevo (AnimeStudioNuevo.exe): se borran sus reglas.
$viejo = Join-Path (Split-Path -Parent $Programa) 'AnimeStudioNuevo.exe'
Get-NetFirewallApplicationFilter -ErrorAction SilentlyContinue | Where-Object { $_.Program -eq $viejo } |
    Get-NetFirewallRule -ErrorAction SilentlyContinue | Remove-NetFirewallRule -ErrorAction SilentlyContinue
foreach ($n in @('AnimeStudioNuevo.Puente.8870', 'AnimeStudioNuevo.Busqueda.8871')) {
    Remove-NetFirewallRule -Name $n -ErrorAction SilentlyContinue
}
Get-NetFirewallRule -Group 'Anime Studio Nuevo' -ErrorAction SilentlyContinue | Remove-NetFirewallRule -ErrorAction SilentlyContinue
Get-NetFirewallRule -DisplayName 'Anime Studio Nuevo' -ErrorAction SilentlyContinue | Remove-NetFirewallRule -ErrorAction SilentlyContinue

# Las reglas que Windows creó al preguntar (bloqueos incluidos) se reemplazan por la del programa.
Get-NetFirewallApplicationFilter -ErrorAction SilentlyContinue | Where-Object { $_.Program -eq $Programa } |
    Get-NetFirewallRule -ErrorAction SilentlyContinue | Remove-NetFirewallRule -ErrorAction SilentlyContinue
New-NetFirewallRule -DisplayName $nombre -Description 'Puente del celular y búsqueda en la red local' `
    -Direction Inbound -Action Allow -Program $Programa -Profile Private, Domain | Out-Null
# Las dos reglas que revisa el programa (Ajustes → Teléfono, windows/red.py): mismos nombres y valores que
# red.fix_firewall. Cualquier perfil de red, solo desde la red local y Tailscale.
$remotas = @('LocalSubnet', '100.64.0.0/10')
foreach ($r in @(@('KizunaImageForge.Puente.8870', 'TCP', 8870, 'Kizuna Image Forge - Puente móvil'),
                 @('KizunaImageForge.Busqueda.8871', 'UDP', 8871, 'Kizuna Image Forge - Búsqueda desde el celular'))) {
    Remove-NetFirewallRule -Name $r[0] -ErrorAction SilentlyContinue
    New-NetFirewallRule -Name $r[0] -DisplayName $r[3] -Direction Inbound -Action Allow -Profile Any `
        -RemoteAddress $remotas -Program $Programa -Protocol $r[1] -LocalPort $r[2] | Out-Null
}
# Por puertos, sin ruta: vale para cualquier versión del programa, esté donde esté (compilaciones de prueba incluidas).
Get-NetFirewallRule -Group 'Kizuna Image Forge' -ErrorAction SilentlyContinue | Remove-NetFirewallRule -ErrorAction SilentlyContinue
New-NetFirewallRule -DisplayName "$nombre (puente TCP 8870)" -Group 'Kizuna Image Forge' -Direction Inbound -Action Allow `
    -Protocol TCP -LocalPort 8870 -Profile Private, Domain | Out-Null
New-NetFirewallRule -DisplayName "$nombre (búsqueda UDP 8871)" -Group 'Kizuna Image Forge' -Direction Inbound -Action Allow `
    -Protocol UDP -LocalPort 8871 -Profile Private, Domain | Out-Null
if (Test-Regla) { exit 0 } else { exit 1 }
