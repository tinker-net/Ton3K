# Ton3K Standalone

Desktop application based on [Ton3K Base 0.51 Beta 1](https://github.com/tinker-net/Ton3K/releases/tag/base-v0.51-beta.1). The audio engine, application controller and interface come from the same Base reference. The desktop host owns the window, device selection, file dialogs and desktop data paths.

- [Standalone 0.51 Preview 1](https://github.com/tinker-net/Ton3K/releases/tag/standalone-v0.51-preview.1)
- [Desktop architecture and build validation](standalone/README.md)
- [Base and PiSound](https://github.com/tinker-net/Ton3K/tree/base)

Previous desktop previews are retained in the [release history](https://github.com/tinker-net/Ton3K/releases).

## Desktop library

Use **Library → Choose folder…** to select an existing folder. Ton3K lists NAM captures, WAV impulse responses, backing tracks and Guitar Pro scores from that folder and its subfolders. It reads the files in place. Presets reference paths relative to the library folder, so preserve those relative paths if you relocate it.

Ton3K stores its presets and preferences separately. The backup of application data does not include files in an external library folder. Back up those files with your regular computer backup.
