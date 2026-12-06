# Kizuna Image Forge

**Generador de imágenes anime con IA local para Windows, con app para Android.** Usa ComfyUI con modelos Anima, Illustrious y NoobAI-XL, y suma personajes, LoRA, ControlNet, escenas y galería. Todo corre en tu PC: sin nube, sin cuentas y sin pagar por imagen.

[![Descargar](https://img.shields.io/github/v/release/marcoscd2203/kizuna-image-forge?label=descargar&color=8b5cf6)](https://github.com/marcoscd2203/kizuna-image-forge/releases/latest)
![Windows 10/11](https://img.shields.io/badge/Windows-10%20%7C%2011-0078d4)
![Android 10+](https://img.shields.io/badge/Android-10%2B-3ddc84)

![Kizuna Image Forge](diseno/artwork/capturas/pc-crear.png)

> Antes se llamaba **Anime Studio Nuevo**. Las instalaciones anteriores se actualizan solas y conservan toda su configuración.

## Funciones

- **Perfiles por modelo:** cada modelo (Anima, Illustrious / NoobAI, V-Pred) arranca con sus pasos, CFG, sampler y etiquetas de calidad.
- **Personajes:** fichas con retrato, prompt Danbooru y LoRA. El setup incluye una biblioteca lista y **Personaje Express** crea fichas desde Civitai.
- **Escena:** ropa, pose, lugar, cámara, luz y clima, con modo aleatorio.
- **Crear:** hasta 4 LoRA, ControlNet, lotes y variaciones.
- **Galería y editor:** reusa el prompt de cualquier imagen; retoca, recorta y agrega texto.
- **Entrenamiento de LoRA** propias.
- **App de Android:** genera y ve la galería por Wi‑Fi (o Tailscale fuera de casa).
- **Se actualiza sola** desde este repositorio, sin tocar tu configuración.

## Requisitos

| | Mínimo | Recomendado |
| --- | --- | --- |
| Sistema | Windows 10 de 64 bits | Windows 11 |
| Placa de video | 6 GB de VRAM (NVIDIA, AMD o Intel) | NVIDIA RTX con 8–12 GB |
| RAM | 16 GB | 32 GB |
| Disco | 25 GB libres | 50 GB en SSD |
| Internet | Para la primera configuración (~16 GB) | Banda ancha |
| Celular (opcional) | Android 10 en la misma red Wi‑Fi | Android 12 o posterior |

## Instalación

1. Descargá `KizunaImageForge-Setup-<versión>.exe` desde [la última versión](https://github.com/marcoscd2203/kizuna-image-forge/releases/latest) y ejecutalo. Pide permiso de administrador para la regla del Firewall.
2. Abrí **Kizuna Image Forge**. El asistente instala o encuentra ComfyUI, baja los modelos, revisa la red y vincula el celular.

## Uso

1. En **Crear**, elegí modelo y personaje, o escribí etiquetas Danbooru (`1girl, long hair, ...`).
2. Armá la **Escena** o usá *Todo aleatorio*, y tocá **Generar**.
3. Las imágenes quedan en la **Galería**.
4. **Celular:** abrí `http://<IP de la PC>:8870` en el teléfono, instalá la app y vinculala con el código de **Ajustes → Celular**.

El [instructivo](instalador/instructivo.html) tiene la guía paso a paso con capturas.

## Privacidad

Las imágenes y los prompts nunca salen de tu PC. Los modelos se bajan solo de Civitai y Hugging Face y se verifican con SHA-256. El celular se conecta por la red local con código de vinculación.

## Compilar

Requiere Python 3.12, `pip install -r requirements.txt` e Inno Setup 6. Para la APK hacen falta Android SDK 37 y JDK 17.

```powershell
python compilar.py android --sdk "<Android SDK>" --jdk "<JDK 17>"
python compilar.py setup
```

Detalle técnico en [LEEME.md](LEEME.md).
