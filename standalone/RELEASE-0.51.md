## Ton3K Standalone 0.51 Preview 1

This desktop preview uses Base 0.51 Beta 1's interface, controller and production DSP. The desktop host adds native audio-device selection and file dialogs. It starts with Audio OFF. Desktop DSP uses NAM Core at 48 kHz with PortAudio (Windows and macOS) or ALSA (Linux).

- **Windows x64** — extract the entire ZIP and open `Ton3K.exe`.
- **macOS** — choose the Apple Silicon or Intel DMG and copy the app to Applications. The app is ad hoc signed and is not notarized.
- **Linux x86-64 and ARM64** — install the matching DEB with APT. Packages were built on Ubuntu 24.04 and use Debian-family runtime dependencies.

The packages share one source revision. CI checks the Base DSP, packaged application startup and shutdown, transcoding with Rubber Band, import and waveform generation, and backup restoration. A separate Chromium test covered Guitar Pro 8 rendering and playback. Physical interfaces and a live TONE3000 account were not available in validation.

PiSound-specific button, hotspot and system power provisioning are hardware features. Desktop updates use the Releases page.
