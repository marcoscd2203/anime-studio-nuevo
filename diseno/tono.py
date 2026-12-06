"""Genera el tono de avisos de Anime Studio (≈3,5 s): motivo Si5 → Mi6 → Si6, eco y cola brillante."""
import math, struct, sys, wave
from pathlib import Path

RATE = 32000
DUR = 3.5
N = int(RATE * DUR)
buf = [0.0] * N

def campana(t0, freq, largo, vol):
    """Nota tipo campanita: armónicos con caída exponencial y ataque corto."""
    ini = int(t0 * RATE)
    for i in range(int(largo * RATE)):
        k = ini + i
        if k >= N: break
        t = i / RATE
        env = min(1.0, t / 0.006) * math.exp(-t * 3.2 / largo * 2.2)
        s = (math.sin(2*math.pi*freq*t) + 0.42*math.sin(2*math.pi*freq*2*t)*math.exp(-t*6)
             + 0.18*math.sin(2*math.pi*freq*3.01*t)*math.exp(-t*9) + 0.08*math.sin(2*math.pi*freq*4.2*t)*math.exp(-t*14))
        buf[k] += vol * env * s

B5, E6, Fs6, B6, E7 = 987.77, 1318.51, 1479.98, 1975.53, 2637.02
# Motivo principal
for t0, f in ((0.00, B5), (0.14, E6), (0.28, B6)):
    campana(t0, f, 1.1, 0.34)
campana(0.42, E7, 0.6, 0.12)          # destello
# Respuesta (más suave)
for t0, f in ((1.05, E6), (1.19, Fs6), (1.33, B6)):
    campana(t0, f, 1.0, 0.22)
# Acorde final sostenido (Mi mayor) que se apaga
for f, v in ((B5, 0.16), (E6, 0.14), (B6, 0.10), (E7, 0.04)):
    campana(1.62, f, 1.85, v)
# Brillo: arpegio rápido descendente muy suave
for j, f in enumerate((E7*1.5, E7*1.26, E7, B6*1.26)):
    campana(1.70 + j*0.07, f, 0.35, 0.05)

# Fundido final y normalización
fin = int(0.25 * RATE)
for i in range(fin):
    buf[N - fin + i] *= 1 - i / fin
pico = max(abs(x) for x in buf)
datos = b"".join(struct.pack("<h", int(x / pico * 0.89 * 32767)) for x in buf)
for destino in sys.argv[1:]:
    with wave.open(destino, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(RATE); w.writeframes(datos)
    print(destino, Path(destino).stat().st_size, "bytes", DUR, "s")
