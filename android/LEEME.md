# Anime Studio Android

## APK nativa 1.63

La APK actual es `dist/android/AnimeStudioNuevo.apk` (paquete `studio.nuevo`, codigo 151), para Android 10 o posterior. La interfaz se implementa con vistas Android nativas y se comunica con Anime Studio en la PC por el puente local.

Para compilar desde el proyecto, usa Python 3, Android SDK 37 (build-tools 37) y JDK 17:

```powershell
python compilar.py android --sdk "F:\Herramientas\android-sdk" --jdk "F:\Herramientas\jdk\jdk-17.0.21.1+2"
```

En la PC, **Ajustes > Celular** muestra la direccion y el codigo de vinculacion de 6 digitos. En el telefono, conecta a la misma red, abre la APK, busca la PC o escribe la IPv4 y el codigo. La app recuerda el vinculo y reconecta al abrirse. Si cambias el codigo desde la PC, vuelve a vincular el telefono.

La APK incluye Crear (lotes, variaciones, escena, personajes, LoRA y ControlNet), Personajes y Personaje Express, Escena, Galeria y visor, y Ajustes de conexion/modelo/motor/avisos/actualizaciones. Para la generacion, Anime Studio debe estar abierto en la PC y ComfyUI configurado. El puente usa TCP 8870 y la busqueda local UDP 8871; el firewall de Windows debe permitir Anime Studio en la red local.

Desde la 1.48 toda la interfaz es nativa y reproduce la de la 1.45 (la antigua interfaz web `/movil/`, ya borrada): `EstudioNativo` (encabezado, pestañas, barra Generar, estado y cartel de actualizacion), `PantallaCrear`, `PantallaPersonajes`, `PantallaEscena`, `PantallaGaleria`, `Visor`, `PantallaAjustes`, `VinculacionNativa` y `SinConexionNativa`. Las piezas comunes estan en `Estilo` (paleta y componentes de `app.css`), `Capas` (hojas, tostadas, dialogos), `Selector`, `Iconos`, `Logo`, `Lienzo`, `CapaGenerando`, `Rejilla` e `Imagenes` (cache de miniaturas).

La 1.62 trae un visor nuevo: a pantalla completa, se abre y se cierra desde la miniatura, con pellizco con goma, arrastre con inercia, doble toque, deslizar para cerrar, pase con la imagen vecina, presentacion, favorito, copiar prompt y Deshacer al borrar. Con el programa de PC cerrado y solo el puente activo, el encabezado lo avisa y Encender vuelve a abrir el programa y el motor.

La 1.63 corrige bugs del visor y la galeria (cargar mas sin red, borrar mientras se navega, presentacion) y pule la interfaz: las hojas se cierran arrastrando hacia abajo, el cambio entre hojas apiladas se desliza y las tostadas ya no quedan invisibles.

La 1.49 suma la optimizacion a fondo (d8 en release, logo liviano, cola de imagenes LIFO que descarta lo que ya no se ve, decodificacion al tamaño justo, sin asignaciones por cuadro; detalle en `PENDIENTES.md`). La compilacion 1.49 se firmo con `build/android-dev.jks` y la PC la publica sola. Falta probarla en un telefono: la lista de lo que hay que validar esta en `PENDIENTES.md`, seccion «Próximo: interfaz nativa idéntica a la anterior».

## Referencia de la APK 1.35 anterior

Esta sección documenta la **APK publicada del programa anterior**, versión 1.35, paquete `com.animestudio.movil`. Es la referencia de interfaz para desarrollar la nueva app de Android.

### Interfaz y arte

La pantalla de vinculación centra el logotipo ilustrado circular de Anime Studio sobre un fondo casi negro `#0b0b12`. Usa tarjetas redondeadas `#15151f`, texto claro `#f0f0f7`, un degradado violeta `#8b5cf6` a rosa `#ec4899` para **Conectar** y un halo celeste alrededor del logo. El PIN se presenta en casillas grandes. **Opciones avanzadas** despliega las direcciones de Wi‑Fi y acceso por internet.

![Pantalla de vinculación de Anime Studio 1.35](../diseno/artwork/capturas/android-135-conexion.png)

[Ver Opciones avanzadas](../diseno/artwork/capturas/android-135-opciones.png). Ambas imágenes se renderizaron en un navegador con encuadre móvil a partir del HTML y el logo incluidos en la APK 1.35. Los campos de la segunda imagen contienen valores de ejemplo. Queda pendiente capturar la APK ejecutándose en un teléfono o emulador.

Una vez vinculada, la interfaz del puente reúne **Generar**, **Personajes**, **Escena**, **Galería** y **Ajustes**. El menú del logo da acceso a favoritos, fichas y acciones de generación. La galería tiene visor, selección múltiple y controles para guardar, compartir y fijar como fondo. Los ajustes agrupan conexión, notificaciones y actualizaciones.

### Base técnica y conexión

La APK usa **Java y el SDK de Android** (Android 10 o posterior), sin WebView ni librerías: todas las pantallas son vistas nativas y el código Java también integra los avisos, el almacenamiento, compartir y actualizar. El puente anterior está escrito en **Python** y conecta el cliente a ComfyUI en la PC.

En casa, la APK se vincula por Wi‑Fi con el PIN de la PC y el puente usa el puerto **8770** por defecto. Fuera de casa usa una dirección **HTTPS de Tailscale**. El flujo y las funciones completas están en el [inventario del programa anterior](../LEEME.md#conexión-y-funciones-móviles-del-programa-anterior).

La [carpeta de artwork](../diseno/artwork/README.md) reúne las referencias de ambas plataformas.
