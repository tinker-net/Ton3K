# TON3K Base General — ALSA

General is the same Base application as PiSound, without Blokas provisioning. The portable ARM64 and x86-64 packages use NAM Core. ARM64 requires a 64-bit Linux installation and a working ALSA audio device. Use Debian 13 / Raspberry Pi OS Trixie 64-bit. Install the matching package from [current downloads](https://github.com/tinker-net/Ton3K/releases).

For a Raspberry Pi 5 without PiSound, select the General package ending in `_arm64-cortex-a76.deb` with the `rpi-ton3k_` prefix. It uses Embedded for compatible A2 models and NAM Core for other models. Connect an ALSA interface with both input and output, such as a USB audio interface.

    sudo apt install ./rpi-ton3k_*_arm64-cortex-a76.deb

For portable ARM64 or x86-64, install the matching `_arm64.deb` or `_amd64.deb` file instead.

Select one package only. Stop and disable a previous source service before migrating. Default web address http://localhost:8080; use SSH forwarding or configure trusted LAN access explicitly. Never expose unauthenticated controls to the Internet. Configure PCM in /etc/default/rpi-ton3k (PCM=default initially); restart rpi-ton3k.service after changes. Audio starts OFF. General has no Blokas driver, button, hotspot or power provisioning. All shared guitar functions, practice/GP reader, library and backups are retained. Input calibration must use your interface's actual ADC reference.

Data: /var/lib/rpi-ton3k/data. Use Settings backup/restore with Audio OFF. Preserve old data until physical tests pass. See [packaging guide](packaging/README.md) and [engine guide](rpi/README.md). Physical audio acceptance pending.
