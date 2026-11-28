# Ton3K

Procesador de guitarra con modelos NAM, respuestas a impulsos, efectos, presets y modo de práctica. **Base PiSound** es la edición principal y la referencia funcional del proyecto.

| Rama | Edición | Plataforma y uso |
| --- | --- | --- |
| [`base`](https://github.com/tinker-net/Ton3K/tree/base) | Base PiSound | Raspberry Pi 5 con Blokas PiSound. Control desde el navegador y funciones específicas de PiSound. |
| [`base`](https://github.com/tinker-net/Ton3K/tree/base) | Base General para Pi 5 | Raspberry Pi 5 sin PiSound, con audio ALSA y selección automática Embedded/NAM Core. |
| [`base`](https://github.com/tinker-net/Ton3K/tree/base) | Base General | Linux x86-64 y ARM64, con ALSA. Funciona sin escritorio y se controla desde el navegador. La compilación ARM64 genérica usa NAM Core. |
| [`standalone`](https://github.com/tinker-net/Ton3K/tree/standalone) | Standalone | Aplicación de escritorio para Windows, macOS y Linux. Base PiSound define la interfaz, las funciones y el comportamiento de audio que debe reproducir. |
| [`plugin`](https://github.com/tinker-net/Ton3K/tree/plugin) | Plugin | Código de la edición para DAW. Desarrollo en pausa. |

## Descargas

- [Releases de Ton3K](https://github.com/tinker-net/Ton3K/releases)
- [Base PiSound y General, 0.2.1 preview 4](https://github.com/tinker-net/Ton3K/releases/tag/ton3k-experimental-4). Incluye PiSound para Pi 5 y tres paquetes General para Pi 5 sin PiSound, ARM64 genérico y x86-64.
- [Standalone, preview 29](https://github.com/tinker-net/Ton3K/releases/tag/standalone-v0.3.0-preview.29). Incluye compilaciones del mismo commit para Linux, Windows y macOS.
- [Standalone JUCE, preview 14](https://github.com/tinker-net/RPiT3K/releases/tag/standalone-juce-preview-14). Compilación experimental separada para Windows y macOS.

El historial de versiones anteriores está en el [archivo de RPiT3K](https://github.com/tinker-net/RPiT3K/releases). La paridad completa de Standalone con Base queda pendiente de validación conjunta en los tres sistemas.

## Guías y versiones

- [PiSound](README-PISOUND.md) · [General](README-GENERAL.md) · [Empaquetado de Base](packaging/README.md)
- Una versión de Base tiene un release con los paquetes de PiSound y General, construidos a partir del mismo commit.
- Una versión de Standalone tiene su propio release con las compilaciones de Windows, macOS y Linux correspondientes a esa versión.
