# Ton3K Standalone 0.51

Desktop implementation based on the immutable Base 0.51 Beta 1 tag (`5ed1280`).
The desktop host owns device selection, application data, file dialogs and the
window. It starts the Base controller in-process and embeds the Base view.
The local server uses an installation-specific port to preserve browser settings and per-session authentication. Desktop audio
uses the production Base DSP at 48 kHz with ALSA on Linux and PortAudio on macOS
and Windows. The older JUCE prototypes are in the Standalone history.

The shared application contains the dual NAM stages and IRs, effects, tuner,
Smart Library, presets, backups, TONE3000 and Practice (transcription,
metronome and Guitar Pro). The audio backend is NAM Core on desktop. Platform
power, Blokas controls, the Pi fallback hotspot and the appliance package
updater are hardware or OS features. Desktop release installation is separate.

The validation workflow builds Windows x64, macOS arm64 and Intel, and Linux
amd64 and arm64 from one commit. It checks Base DSP, the packaged WebEngine
window, the 48 kHz engine and the FFmpeg tempo/pitch filter. Physical audio,
input/output selection, cloud login and sustained practice playback need
platform acceptance before the complete release is published.
