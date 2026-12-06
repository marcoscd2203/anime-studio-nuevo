# Kizuna Image Forge

**Generador de imágenes anime con IA local para Windows, con app para Android.** Usa ComfyUI (Anima, Illustrious, NoobAI-XL) y todo corre en tu PC, sin nube ni cuentas.

**[Descargar la última versión](https://github.com/marcoscd2203/kizuna-image-forge/releases/latest)** · [Instructivo](instalador/instructivo.html) · [Capturas](diseno/artwork/README.md)

![Pestaña Crear de Kizuna Image Forge](diseno/artwork/capturas/pc-crear.png)

## Funciones

- Personajes con retrato, prompt y LoRA; escenas, ControlNet y lotes.
- Galería con editor y entrenamiento de LoRA propias.
- App de Android por Wi‑Fi o Tailscale.
- Se actualiza sola sin tocar tu configuración (antes se llamaba Anime Studio Nuevo).

## Requisitos

Windows 10/11 de 64 bits, placa de video con 6 GB de VRAM o más (recomendado NVIDIA RTX 8–12 GB), 16 GB de RAM y 25 GB libres. App: Android 10 o posterior.

## Instalación

Descargá `KizunaImageForge-Setup-<versión>.exe` y ejecutalo. El asistente prepara ComfyUI, los modelos y el celular.

## Compilar

Python 3.12, Inno Setup 6 y, para la APK, Android SDK 37 y JDK 17. Detalle en [LEEME.md](LEEME.md).

```powershell
python compilar.py setup
```
