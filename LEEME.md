# Anime Studio Nuevo 1.6.0 para Windows

Anime Studio Nuevo es una reescritura en Python y PySide6 que usa ComfyUI para generar imágenes. Esta entrega distribuye la aplicación de PC como instalador y paquete portable, e incluye la APK de Android 1.35 (paquete `studio.nuevo`), que la PC sirve por Wi‑Fi. Reemplaza a la APK de desarrollo 0.4, cuyo uso sigue en el [LEEME de Android](android/LEEME.md#apk-de-desarrollo-04) hasta validar la 1.35 en el teléfono.

## Instalar y primer uso

1. Ejecutá `AnimeStudioNuevo-Setup-1.6.0.exe`. Si había otra versión abierta, el instalador la cierra y la reemplaza. Si usás el ZIP portable, extraé todo su contenido y conservá la carpeta `_internal` junto a `AnimeStudioNuevo.exe`.
2. La primera vez que se abre, el **asistente de configuración** recorre siete pasos:
   - **Motor:** busca ComfyUI en las unidades de la PC, deja elegir la instalación o el `main.py` a mano y la prueba con **Iniciar y probar**. Al elegirla, la galería pasa a la carpeta `output/AnimeStudioNuevo` de ese ComfyUI. **Instalación automática** descarga ComfyUI portable (variante NVIDIA, AMD o Intel según la placa de video) y lo extrae con el `tar` de Windows. También descarga **Anima Turbo** (`anima-turbo-v1.2`), **Anima Aesthetic** (`anima-aesthetic-v1.1`), el codificador de texto `qwen_3_06b_base` y el VAE `qwen_image_vae` del repositorio oficial `circlestone-labs/Anima`, en total unos 16 GB. La descarga usa varias conexiones en paralelo, se puede reanudar y verifica el SHA-256 de cada archivo. Si un archivo idéntico ya está en la instalación actual, lo copia en lugar de bajarlo. Con **Traer LoRA, checkpoints y ControlNet** copia los modelos de la instalación anterior. La carpeta se elige con **Cambiar…** y por defecto es `%LOCALAPPDATA%\Anime Studio Nuevo\motor`. Si no se encuentra ComfyUI, la instalación arranca sola. Por consola: `python -m windows.instalacion DESTINO [--traer CARPETA_MODELS]`.
   - **Modelos:** detecta el perfil de cada modelo y guarda su configuración recomendada. Cada una se puede ajustar antes de seguir. Si el motor elegido no tiene Anima Turbo ni Anima Aesthetic, se descargan solos en su carpeta `models`.
   - **Red y firewall:** comprueba la dirección de la PC, que la red sea privada y que existan las reglas del firewall. **Reparar ahora** las crea con permiso de administrador.
   - **Instalar la APK:** muestra la dirección que hay que abrir en el navegador del teléfono para descargar la app.
   - **Vincular el celular:** muestra el código de 6 dígitos y confirma en vivo cuando el teléfono se conecta.
   - **Listo:** resume lo que quedó configurado y lo pendiente.
3. El asistente se puede volver a abrir desde **Ajustes → Asistente de configuración**.

## Uso diario

| Sección | Qué hace |
| --- | --- |
| **Crear** | Modelo con su perfil y nota de uso, hasta cuatro LoRA con fuerza, personaje guardado (con Illustrious / NoobAI aplica identidad + ropa y sus LoRA de esa familia; con Anima aplica el prompt Danbooru de la ficha y sus LoRA de Anima; al cambiar de modelo cambian las LoRA y también el prompt si no lo editaste), prompts positivo y negativo, etiquetas de calidad del perfil, tamaño, pasos, CFG, sampler, scheduler y semilla fija o aleatoria. Muestra estado, tiempo y resultado. Permite abrir la imagen, mostrarla en la carpeta y copiar o fijar la semilla. Guarda los últimos resultados de la sesión. **Ctrl + Enter** genera. La tarjeta **ControlNet Canny** guía la composición con los bordes de una imagen de referencia: muestra la vista previa de bordes y guarda modelo, fuerza, inicio, fin y umbrales. Solo funciona con Illustrious/NoobAI y se desactiva con Anima. Usa los modelos de `models/controlnet` de ComfyUI y sube la referencia una sola vez por imagen. |
| **Personajes** | Grilla de retratos con nombre; ◆ marca las fichas con LoRA. Panel con retrato, familias de LoRA, prompt y notas. Ficha con nombre, identidad, ropa original, prompt Danbooru (Anima, con **Armar desde la identidad**, que deja solo las etiquetas que existen en Danbooru y conserva los disparadores cuando todas las LoRA son de Anima), negativo, negativo de la ropa, LoRA con fuerza, notas y retrato. Búsqueda por nombre o etiqueta, nueva ficha, editar, duplicar, eliminar, **Usar en Crear** o doble clic. **Importar** lee el `characters.json` del Anime Studio anterior (con sus retratos o con un ZIP de retratos) y asigna retratos desde un ZIP por nombre. **Personaje express** busca la LoRA del personaje en Civitai, Hugging Face y LoRA AI (Tensor.Art se abre en el navegador porque no tiene API pública), filtra por Anima o Illustrious / NoobAI, muestra la miniatura del retrato al lado de cada LoRA, deja elegir el retrato entre las vistas previas o desde un archivo, descarga la LoRA y abre la ficha con identidad, ropa, LoRA y notas completadas. En el editor de fichas, **Buscar LoRA…** hace lo mismo sobre la ficha abierta sin pisar lo que ya está escrito. |
| **Escena** | Vestimenta, expresión, pose, escenario, contexto, cámara, iluminación, paleta, efectos y clima. Podés buscar dentro de cada selector, escribir tu propia vestimenta y revisar los tags antes de generar. Cada categoría tiene su ícono. **Todo aleatorio** pone todas las categorías en «🎲 Aleatorio», y cada imagen sortea una opción nueva con su semilla, sin opciones explícitas. **Sortear una vez** elige una opción fija por categoría y **Limpiar** las quita. Crear muestra la escena activa. |
| **Galería** | Miniaturas de lo más reciente a lo más antiguo, armadas en segundo plano. Búsqueda por nombre con contador «X de N». Vista previa con tamaño, fecha, semilla, pasos, CFG, modelo, LoRA, ControlNet y prompt leídos del PNG. Permite usar el prompt en Crear, usar la imagen como referencia de ControlNet, copiar el prompt o la imagen, editar, mover, mostrar en el Explorador y enviar a la papelera, también con clic derecho. **Enter**, **Espacio** o doble clic abren el **visor** a pantalla completa, que se abre desde la miniatura. En el visor: zoom con la rueda, arrastre con inercia, pase con ← → (o deslizando), **0** encaja, **I** muestra los datos, **Supr** borra, **Espacio** inicia la presentación y **Esc** cierra. |
| **Motor y modelos** | Estado de ComfyUI, iniciar y apagar, rutas de Python y `main.py`, búsqueda de instalaciones, inicio automático, configuración guardada por modelo, resumen de LoRA y registro de ComfyUI en vivo. **Buscar y descargar** busca checkpoints y LoRA en las mismas fuentes y los guarda en `models/checkpoints`, `models/diffusion_models` (Anima) o `models/loras`. |
| **Ajustes** | Pestaña **Motores y modelos**: cada modelo instalado con su perfil óptimo (Anima Turbo, Anima Aesthetic, Anima Base, Illustrious / NoobAI, V-Pred): negativo, etiquetas de calidad, pasos, CFG, sampler, scheduler y proporción inicial. Lo guardado se usa en Crear, en la PC y en el celular, que también la edita desde **Ajustes → Motores y modelos**. En Crear quedan modelo, LoRA, prompt, relación de aspecto (16 opciones de 21:9 a 9:21), semilla y ControlNet; el negativo de la ficha o de la imagen se suma al del modelo. Pestaña **General**: código del celular y dirección de la PC, teléfonos conectados, diagnóstico y reparación del firewall, enlace de descarga de la APK, carpeta de imágenes, inicio con Windows y bandeja. |

### Formato de prompts

Las fichas se guardan en formato Anima: minúsculas, espacios en lugar de guiones bajos (salvo `score_N`), sin duplicados. Al generar, el puente ordena el prompt para Anima (calidad → clasificación → cantidad como `1girl` → personaje, serie y resto), escapa los paréntesis de Danbooru (`rem \(re:zero\)`) y respeta la sintaxis de peso `(etiqueta:1.2)`. Illustrious/NoobAI recibe el mismo formato sin reordenar. La clasificación del prompt queda a elección del usuario.

### Perfiles de modelo

| Perfil | Se detecta por | Pasos | CFG | Sampler · scheduler |
| --- | --- | --- | --- | --- |
| Anima Turbo | modelo Anima con `turbo` en el nombre | 10 | 1 | er_sde · simple |
| Anima Aesthetic | modelo Anima con `aesthetic` | 30 | 4 | er_sde · simple |
| Anima Base | otros modelos Anima | 30 | 4 | er_sde · simple |
| Illustrious / NoobAI | checkpoints | 28 | 5,5 | euler_ancestral · normal |
| NoobAI-XL V-Pred | checkpoints con `vpred` en el nombre | 28 | 4,5 | euler · normal, con v-prediction |

Cada perfil trae sus etiquetas de calidad y su negativo recomendado. El tamaño por defecto es retrato 832 × 1216. La configuración guardada de cada modelo se usa cada vez que se lo elige en Crear.

### Bandeja, inicio y datos

Cerrar la ventana la oculta en el área de notificaciones y el puente sigue activo para el celular. **Salir**, desde el icono, o **Apagar motor** desde el celular cierran el programa entero y apagan el ComfyUI que inició la app. Solo queda el puente, sin ventana ni icono (`AnimeStudioNuevo.exe --solo-puente`): el celular sigue conectado, ve la galería, los personajes y las actualizaciones, y puede volver a iniciar ComfyUI. Al abrir otra vez el programa, el puente suelto se cierra solo y el programa toma su lugar. Con **Servicios en segundo plano** apagado, **Salir** cierra también el puente. `AnimeStudioNuevo.exe --bandeja` inicia oculto, y **Ajustes → Iniciar con Windows** lo agrega al inicio de sesión. Si ya hay una copia abierta, abrir otra muestra su ventana.

Los ajustes, la configuración por modelo, el código del celular y el registro `comfyui.log` se guardan en `%LOCALAPPDATA%\Anime Studio Nuevo`. Las fichas están en `personajes.json`, en la misma carpeta, y el celular también puede editarlas. La 1.2.0 las migra sola desde `preferencias.ini` la primera vez que arranca.

### Personaje express y descargas

La app muestra los resultados compatibles y las vistas previas que devuelve cada fuente, sin aplicar un filtro de contenido local. Cada descarga se verifica con el SHA-256 publicado por la fuente y deja al lado un `.civitai.json` con la base del modelo, para que Crear sepa a qué familia pertenece la LoRA. Las descargas solo se aceptan desde Civitai y Hugging Face; de LoRA AI se usan únicamente las entradas que enlazan a Civitai. Los nombres y textos de las fuentes se muestran como texto plano. **Ajustes → Personaje express y descargas** guarda la clave de API de Civitai, que piden algunos archivos. Desde el celular, **Personajes → ⚡ Express** y **Buscar LoRA…** en el editor hacen lo mismo: la PC busca, descarga con la misma verificación y arma la ficha, y el teléfono elige el resultado y el retrato.

### Conexión con el celular

El puente escucha en TCP **8870** y responde la búsqueda de la APK en UDP **8871**. El código de 6 dígitos queda fijo entre reinicios. **Ajustes → Nuevo código** lo cambia y desvincula los teléfonos. Ocho códigos incorrectos desde una misma dirección la bloquean cinco minutos. La página `http://<IP de la PC>:8870` ofrece la descarga de la APK sin código.

## Interfaz de PC y base técnica

La ventana usa una barra lateral con el retrato circular del logo, la navegación y dos indicadores: el motor y el celular. La paleta viene del arte de la APK 1.35: fondo `#0b0b12`, tarjetas `#15151f` con bordes `#25253a`, texto `#f0f0f7`, degradado violeta `#8b5cf6` a rosa `#ec4899` para **Generar** y la sección activa, y un halo celeste `#38bdf8` alrededor del logo. Los iconos usan Segoe Fluent Icons o Segoe MDL2 Assets.

El escritorio está escrito en **Python** con **PySide6 (Qt 6)**, con Qt Widgets y una hoja de estilos QSS. El puente HTTP está escrito en Python y ComfyUI ejecuta la generación. PyInstaller empaqueta el escritorio e Inno Setup crea el instalador.

![Crear en Anime Studio Nuevo 1.1.0](diseno/artwork/capturas/pc-crear.png)

Capturas de la app renderizada fuera de pantalla con una generación real de Anima Turbo. La [carpeta de artwork](diseno/artwork/README.md) reúne todas las pantallas de PC, el asistente y las referencias de Android.

## Referencia funcional del Anime Studio anterior

Este inventario describe el programa del respaldo **Anime Studio 22** a partir de su código de escritorio, su servidor móvil y el LEEME de su cliente Android. Los nombres sirven para ubicar los controles y entender el recorrido de uso.

### Interfaz de PC

| Zona | Funciones |
| --- | --- |
| Menús **Archivo**, **Ver** y **Motor** y barra de herramientas | Acceso a la carpeta de salida y configuración, panel de personajes, galería, reconexión y preparación de ComfyUI, importación desde Civitai, asistente del celular y salida. |
| Columna izquierda | Editor del prompt, guardado y recuperación de prompts, etiquetas de calidad y normalización. Pestañas **Escena**, **Ajustes**, **Imagen** y **Anima Aesthetic**. Control para generar y cancelar. |
| Centro | Pestaña **Generar** para seguir el trabajo y ver resultados. Pestaña **Galería** para explorar las salidas y recuperar los parámetros usados. |
| Panel lateral **Personajes** | Panel acoplable y ocultable con lista y retratos. Permite elegir, cargar o sumar personajes, editar, duplicar y quitar fichas. |
| Área de notificación | Abre u oculta la ventana, genera con el último prompt, muestra el estado del celular y permite abrir el asistente, configuración o salir. |

### Funciones de PC

- **Generación y modelos.** Texto a imagen para Anima y checkpoints SDXL/Illustrious, con perfiles de modelo, selección de codificador y VAE para Anima, prompt negativo, tamaños y relaciones de aspecto, pasos, CFG, sampler, scheduler, semilla fija o aleatoria, número de imágenes, ajuste v-prediction y refinado hires. Lista de varias LoRA con intensidad editable y valores recomendados por perfil.
- **Imagen de entrada y retoque.** Cargar o arrastrar una imagen, reutilizar una salida, ajustar el denoise, retocar con máscara y trabajar en una zona a resolución alta. Incluye ControlNet y FaceDetailer cuando están disponibles en el motor. El editor de efectos permite comparar con el original y guardar una copia.
- **Fichas y etiquetas.** Nombre, prompt base y negativo, ropa original y su negativo, LoRA con pesos, notas y retrato. El retrato puede venir de un archivo o de una imagen generada. El editor ofrece autocompletado y revisión de etiquetas. **Personaje express** busca en Civitai, permite elegir retrato y rellena datos y LoRA. Hay utilidades de búsqueda y descarga de modelos y LoRA.
- **Escena y composición.** Selectores por categorías para ropa, pose, entorno y otras condiciones visuales, con selecciones múltiples donde se admiten. Permite dejar opciones libres, sortear combinaciones, usar el contexto de la escena y revisar las etiquetas que se incorporan al prompt.
- **Galería.** Miniaturas e índice de imágenes, búsqueda y filtros, selección múltiple, navegación individual y a pantalla completa, metadatos y copia de prompt, guardar imágenes, abrir archivo o carpeta y enviar a la papelera. Una imagen también se puede reutilizar con sus ajustes, como imagen inicial, para máscara o como referencia de ControlNet.
- **Instalación y datos.** Asistente inicial del motor y herramientas para compilar Windows, generar el instalador y publicar la APK del puente. El respaldo conserva configuración, biblioteca y retratos, entradas, salidas, papelera, modelos y registros.

### Ajustes del programa anterior

| Página | Ajustes y acciones |
| --- | --- |
| **Resumen** | Estado de la instalación y conexión, accesos a los diagnósticos y al asistente del celular. |
| **Celular** | Activación y estado del puente, versión publicada de la APK y acceso al actualizador, PIN visible o regenerable, IP de casa, puerto editable y diagnóstico de firewall. |
| **Fuera de casa** | Detección y configuración de Tailscale, comprobaciones y copia de la dirección HTTPS. Modo privado para dispositivos autorizados en Tailscale y opción de publicación documentada por el programa anterior. |
| **General** | Carpeta de salida, ejecución en segundo plano, inicio con Windows, conservar el puente y arranque oculto en la bandeja. |
| **Motor** | Inicio automático, ubicación del motor, host y puerto de ComfyUI. |
| **Estilo** | Etiquetas de calidad globales incorporadas a la generación. |
| **Civitai** | Configuración de la credencial del servicio para búsqueda y descargas. |

### Conexión y funciones móviles del programa anterior

La referencia al **2 de diciembre de 2026** es `Anime Studio 22/Anime Studio/movil/apk/AnimeStudio.apk`. El archivo publicado se identifica como **Anime Studio 1.35** (código 36, paquete `com.animestudio.movil`) y requiere Android 10 o posterior. La actividad principal usa una WebView para la interfaz del puente y ofrece funciones nativas de Android para conectividad, archivos, avisos y actualizaciones. Para el inventario se revisaron el manifiesto de la APK, `MainActivity.java`, los servicios Android y la interfaz web de escritorio.

1. **En casa.** El puente escucha por defecto en TCP **8770**. El asistente revisa la red privada y el firewall, y muestra la dirección de la PC. En Android se elige **WiFi de casa**, se ingresa la dirección y se valida el PIN. El cliente puede recordar la sesión. Cambiar el PIN invalida la sesión anterior.
2. **Fuera de casa.** La APK guarda una segunda dirección HTTPS de Tailscale y puede alternar al cambiar de red. El puente comprueba las rutas disponibles y ofrece las direcciones actuales al cliente. El acceso directo por HTTP a la IP de Tailscale se rechaza. La opción privada usa los dispositivos autorizados de la red Tailscale.
3. **Estado y encendido.** El puente anterior puede correr como proceso aparte y quedar activo con la ventana o la aplicación de escritorio cerrada, según configuración. El botón del celular puede abrir la PC en la bandeja o enviar la orden de salida. El indicador muestra si la app y el motor están abiertos, en transición o apagados.
4. **Generación compartida.** La interfaz sirve la biblioteca, los retratos, las opciones de escena y generación y los modelos. El cliente puede componer y sortear escenas, guardar y reciclar prompts o combinaciones, consultar progreso de trabajos, ver la vista previa y guardar la imagen final. Permite cancelar, repetir con la misma semilla, crear una variación o empezar de cero.
5. **Fichas y Civitai.** Permite crear, editar, duplicar y borrar fichas, usar una foto del teléfono o una imagen de la galería como retrato, y revisar etiquetas. La búsqueda y la descarga de Civitai se hacen en la PC, con seguimiento del progreso y cancelación.
6. **Galería móvil.** Consulta de historial, favoritos, imágenes, carpetas y ajustes de generación. Permite recuperar ajustes de una imagen, copiar o mover, eliminar y restaurar desde la papelera, reencuadrar o guardar una edición como copia. Algunas ediciones del respaldo limitaban la vista al historial móvil.
7. **Distribución.** El puente informa la APK publicada y entrega la descarga con una autorización temporal. La APK sirve de cliente para la interfaz entregada por el puente. El escritorio, la galería y el motor siguen en la PC.

#### Interfaz y ajustes de la APK 1.35

| Zona | Funciones |
| --- | --- |
| **Cabecera y menú del logo** | Estado de PC y conexión, encendido remoto, accesos a Personajes, Escena, Galería y Ajustes, recarga, fichas, favoritos y acciones de generación. |
| **Generación** | Composición de prompts y personajes, prompts guardados, etiquetas de calidad, modelo y formato, parámetros según perfil, semilla, repetición y variaciones, vista previa, progreso y cancelación. Incluye el perfil Anima Aesthetic. |
| **Personajes y escena** | Biblioteca con retratos, selección de personajes, editor de fichas y personaje express. Composición de escena por categorías y sorteo, con combinaciones que se pueden recuperar desde favoritos. |
| **Galería y visor** | Búsqueda, filtros y favoritos, selección múltiple, visor a pantalla completa, ver el prompt, reutilizar ajustes, guardar en el teléfono y compartir con otras apps. Permite poner una sola imagen como fondo de inicio, de bloqueo o de ambos. El puente ofrece operaciones de carpeta, edición, reencuadre y restauración. |
| **Conexión** | Configura Wi‑Fi de casa, URL HTTPS fuera de casa y PIN. Comprueba las rutas, muestra la conexión activa y vuelve a conectar al cambiar de red. |
| **Notificaciones** | Ajustes para seguimiento en segundo plano, pérdida de conexión, progreso, resultados y actualizaciones. El seguimiento usa un servicio con un indicador de Android y permite pausar avisos. Puede reanudarse al arrancar el dispositivo cuando está habilitado y tiene permisos. |
| **Actualizaciones** | Consulta la versión publicada por el puente, muestra avisos, descarga y valida el archivo. Incluye instalación en segundo plano cuando está habilitada y Android concede los permisos que requiere. |

### Diferencias funcionales de la reescritura

La 1.4 de PC cubre generación con perfiles por modelo, ControlNet Canny, Personaje express, cancelación, fichas, escena, galería con metadatos, motor, asistente de configuración, conexión con el celular y bandeja. El programa anterior conserva el flujo avanzado de imagen y máscara, perfiles y controles avanzados, búsquedas y descargas integradas, galería con metadatos y edición, control remoto de la app, reconexión fuera de casa y actualizador de APK. Las fichas nuevas y las del programa anterior usan formatos de almacenamiento distintos.

Para rastrear funciones en el respaldo, consultá `Anime Studio 22/anime-studio/app/ui/`, `app/services/`, `app/movil/`, `app/data/movil.html` y `movil/LEEME.md`. El inventario se basa en esos archivos y cubre las funciones visibles en el código.

## Compilar

Instalá `requirements.txt`. Primero compilá la APK con `python compilar.py android`, porque el paquete de Windows la incluye: queda en `dist/android/AnimeStudioNuevo.apk` junto a `AnimeStudioNuevo.json`, con la versión y el código que usa el actualizador del celular. Para el SDK y el JDK de esta PC: `--sdk "E:\Respaldo Studio\movil\herramientas\android-sdk" --jdk "E:\Respaldo Studio\movil\herramientas\jdk\jdk-17.0.21.1+2"`. Después ejecutá `python compilar.py windows`. El resultado queda en `dist/windows/1.6.0/AnimeStudioNuevo` y `dist/windows/AnimeStudioNuevo-1.6.0-Windows.zip`. Para desarrollo también podés ejecutar `python -m windows`.

Con Inno Setup instalado, `python compilar.py setup` genera también `dist/windows/AnimeStudioNuevo-Setup-1.6.0.exe`. Si el compilador está en otra ruta, indicá `--iscc` con la ubicación de `ISCC.exe`.

El compilador conserva los destinos `android` y `todo`, con `--sdk` y `--jdk` o las variables `ANDROID_HOME` y `JAVA_HOME`.
