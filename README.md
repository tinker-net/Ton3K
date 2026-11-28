# Ton3K

Procesador de guitarra con modelos NAM, respuestas a impulsos, efectos, presets y modo de práctica. **Base PiSound** es la edición principal y la referencia funcional del proyecto.

| Rama | Edición | Plataforma y uso |
| --- | --- | --- |
| [`base`](https://github.com/tinker-net/Ton3K/tree/base) | Base PiSound | Raspberry Pi 5 con Blokas PiSound. Control desde el navegador y funciones específicas de PiSound. |
| [`base`](https://github.com/tinker-net/Ton3K/tree/base) | Base General | Linux x86-64 y ARM64, con ALSA. Funciona sin escritorio y se controla desde el navegador. Los paquetes ARM64 actuales están compilados para Cortex-A76. |
| [`standalone`](https://github.com/tinker-net/Ton3K/tree/standalone) | Standalone | Aplicación de escritorio para Windows, macOS y Linux. Base PiSound define la interfaz, las funciones y el comportamiento de audio que debe reproducir. |
| [`plugin`](https://github.com/tinker-net/Ton3K/tree/plugin) | Plugin | Código de la edición para DAW. Desarrollo en pausa. |

## Descargas

- [Releases de Ton3K](https://github.com/tinker-net/Ton3K/releases)
- [Base PiSound y General, preview 13](https://github.com/tinker-net/RPiT3K/releases/tag/ton3k-experimental-13). Incluye el DEB PiSound para Pi 5 y los DEB General para x86-64 y ARM64 A76.
- [Standalone Linux, preview 29](https://github.com/tinker-net/RPiT3K/releases/tag/desktop-base-preview-29) y [Standalone portátil, preview 16](https://github.com/tinker-net/RPiT3K/releases/tag/standalone-portable-preview-16). Son compilaciones del mismo commit, con DEB para Linux y ZIP/DMG para Windows y macOS.
- [Standalone JUCE, preview 14](https://github.com/tinker-net/RPiT3K/releases/tag/standalone-juce-preview-14). Compilación experimental separada para Windows y macOS.

Estos binarios se publicaron como versiones preliminares en el [archivo de RPiT3K](https://github.com/tinker-net/RPiT3K/releases). La paridad completa de Standalone con Base queda pendiente de validación conjunta en los tres sistemas.

## Guías y versiones

- [PiSound](README-PISOUND.md) · [General](README-GENERAL.md) · [Empaquetado de Base](packaging/README.md)
- Una versión de Base tiene un release con los paquetes de PiSound y General, construidos a partir del mismo commit.
- Una versión de Standalone tiene su propio release con las compilaciones de Windows, macOS y Linux correspondientes a esa versión.
