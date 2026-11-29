# Ton3K

Procesador de guitarra con modelos NAM, respuestas a impulsos, efectos, presets y modo de práctica. **Base** es la edición principal. Raspberry Pi 5 con PiSound es su plataforma de referencia.

| Rama | Edición | Plataforma y uso |
| --- | --- | --- |
| [`base`](https://github.com/tinker-net/Ton3K/tree/base) | Base | Raspberry Pi 5 con o sin PiSound y Linux ARM64 o x86-64. Funciona sin escritorio y se controla desde el navegador. |
| [`standalone`](https://github.com/tinker-net/Ton3K/tree/standalone) | Standalone | Aplicación de escritorio para Windows, macOS y Linux. Base PiSound define la interfaz, las funciones y el comportamiento de audio que debe reproducir. |
| [`plugin`](https://github.com/tinker-net/Ton3K/tree/plugin) | Plugin | Código de la edición para DAW. Desarrollo en pausa. |

## Descargas

- [Releases de Ton3K](https://github.com/tinker-net/Ton3K/releases)
- [Base 0.60 Beta 3](https://github.com/tinker-net/Ton3K/releases/tag/base-v0.60-beta.3)
- [Base 0.60 Beta 2](https://github.com/tinker-net/Ton3K/releases/tag/base-v0.60-beta.2)
- [Base 0.60 Beta 1](https://github.com/tinker-net/Ton3K/releases/tag/base-v0.60-beta.1)
- [Base 0.51 Beta 1](https://github.com/tinker-net/Ton3K/releases/tag/base-v0.51-beta.1)
- [Standalone 0.51 Preview 1](https://github.com/tinker-net/Ton3K/releases/tag/standalone-v0.51-preview.1) para Windows, macOS y Linux de escritorio.

## Qué paquete de Base elegir

Todos parten del mismo código y se publican juntos en cada release de Base.

| Tu equipo | Paquete | Motor |
| --- | --- | --- |
| Raspberry Pi 5 con Blokas PiSound | `rpi-ton3k-pisound_*_arm64-cortex-a76.deb` | Embedded / NAM Core |
| Raspberry Pi 5 sin PiSound | `rpi-ton3k_*_arm64-cortex-a76.deb` | Embedded / NAM Core |
| Linux ARM64 genérico | `rpi-ton3k_*_arm64.deb` | NAM Core |
| Linux x86-64 | `rpi-ton3k_*_amd64.deb` | NAM Core |

## Guías y versiones

- [PiSound](README-PISOUND.md) · [General](README-GENERAL.md) · [Empaquetado de Base](packaging/README.md)
- Una versión de Base tiene un release con los paquetes de PiSound y General, construidos a partir del mismo commit.
- Una versión de Standalone tiene su propio release con las compilaciones de Windows, macOS y Linux correspondientes a esa versión.
