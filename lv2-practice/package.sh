#!/usr/bin/env bash
set -euo pipefail
bundle="$(realpath "$1")"
output="$2"
version="${3:-0.1.0}"
arch="$(dpkg --print-architecture)"
temp="$(mktemp -d)"
trap 'rm -rf "$temp"' EXIT
mkdir -p "$output" "$temp/DEBIAN" "$temp/usr/lib/lv2" "$temp/usr/share/doc/ton3k-practice-lv2"
cp -R "$bundle" "$temp/usr/lib/lv2/Ton3K-Practice.lv2"
root="$(cd "$(dirname "$0")" && pwd)"
cp "$root/../LICENSE" "$temp/usr/share/doc/ton3k-practice-lv2/copyright"
cp "$root/README.md" "$temp/usr/share/doc/ton3k-practice-lv2/"
cat >"$temp/DEBIAN/control" <<CONTROL
Package: ton3k-practice-lv2
Version: $version
Architecture: $arch
Maintainer: Ton3K contributors
Depends: libc6 (>= 2.36), libstdc++6 (>= 12), ffmpeg
Section: sound
Priority: optional
Description: Ton3K metronome and Practice LV2 plugins
 Two LV2 plugins and a PiPedal web view for practice and Guitar Pro.
CONTROL
chmod -R a+rX "$temp"
chmod 755 "$temp"
dpkg-deb --root-owner-group --build "$temp" "$output/ton3k-practice-lv2_${version}_${arch}.deb"
