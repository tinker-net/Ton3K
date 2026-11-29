# Ton3K para PiPedal

Instala el DEB con `sudo apt install ./ton3k-practice-lv2_0.1.0_arm64.deb`, reinicia PiPedal con `sudo systemctl restart pipedald` y añade **Ton3K Metronome** o **Ton3K Practice** al preset. Colócalos después del ampli y la pantalla para que la pista y el clic se mezclen con el sonido procesado.

- **Metronome** presenta tempo, compás, acento y volumen en los controles de PiPedal. Las luces **Pulse** y **Downbeat** y el número de tiempo salen del reloj de muestras. PiPedal muestra su control de tap tempo en el parámetro BPM.
- **Practice** usa **Backing track** para escoger una pista en PiPedal. Tiene reproducción/pausa, volumen, velocidad, tono, bucle A/B y búsqueda. El archivo se guarda con el estado del plugin. El sonido de esta pista pasa por la interfaz de audio de la Pi. Al cambiar velocidad o tono, FFmpeg carga el resultado fuera del hilo de audio. El límite de la versión inicial es diez minutos de audio decodificado.
- En **Practice**, selecciona el efecto y pulsa **MOD UI** en su barra de controles. En esa vista tienes los controles principales y un panel para la forma de onda y Guitar Pro. El selector de ese panel abre archivos del dispositivo que tiene abierto el navegador. Su pista y su sintetizador de partituras suenan por ese dispositivo y tienen su propio transporte. **Open Practice in a new tab** amplía esa misma vista.

El plugin y la vista se instalan en el propio PiPedal. El lector de partituras usa alphaTab 1.8.4, Bravura y SONiVOX, incluidos en el paquete. No necesita acceso a Internet para leer una partitura después de instalarlo. Para cambios de tono en la pista LV2, FFmpeg debe incluir el filtro `rubberband`.

## Compilación

En Debian 12 o posterior instala `g++ lv2-dev pkg-config ffmpeg curl`. Ejecuta `bash lv2-practice/build.sh` y copia `lv2-practice/build/Ton3K-Practice.lv2` a una ruta LV2 del host, como `/usr/local/lib/lv2`.
