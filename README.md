# Ton3K Standalone

Desktop application based on [Ton3K Base 0.51 Beta 1](https://github.com/tinker-net/Ton3K/releases/tag/base-v0.51-beta.1). The audio engine, application controller and interface come from the same Base reference. The desktop host owns the window, device selection, file dialogs and desktop data paths. Windows uses Windows Forms with WebView2 and a Setup executable. macOS and Linux use the Qt host.

- [Standalone 0.51 Windows Preview 3](https://github.com/tinker-net/Ton3K/releases/tag/standalone-v0.51-preview.3)
- [Standalone 0.51 Preview 2](https://github.com/tinker-net/Ton3K/releases/tag/standalone-v0.51-preview.2)
- [Standalone 0.51 Preview 1](https://github.com/tinker-net/Ton3K/releases/tag/standalone-v0.51-preview.1)
- [Desktop architecture and build validation](standalone/README.md)
- [Base and PiSound](https://github.com/tinker-net/Ton3K/tree/base)

Previous desktop previews are retained in the [release history](https://github.com/tinker-net/Ton3K/releases).

## Desktop library

Use **Library → Choose folder…** to select an existing folder. Ton3K lists NAM captures, WAV impulse responses, backing tracks and Guitar Pro scores from that folder and its subfolders. It reads the files in place. Rig and Practice share the Library picker and favorites. Open it from a slot to see compatible files, or choose a file in the Library panel and select where to load it. Use **Open folder** to manage the originals in your file manager. Presets reference paths relative to the library folder, so preserve those relative paths if you relocate it. If you move a file used by a preset, open the affected slot and select its replacement.

Ton3K stores its presets and preferences separately. The backup of application data does not include files in an external library folder. Back up those files with your regular computer backup.
