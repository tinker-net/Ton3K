#!/usr/bin/env bash
set -euo pipefail
root="$(cd "$(dirname "$0")" && pwd)"
output="${1:-$root/build}"
mkdir -p "$output"
output="$(cd "$output" && pwd)"
bundle="$output/Ton3K-Practice.lv2"
mkdir -p "$bundle"
cp -R "$root/bundle/." "$bundle/"
read -r -a lv2_flags <<< "${LV2_CFLAGS:-$(pkg-config --cflags lv2)}"
"${CXX:-c++}" -std=c++17 -O2 -Wall -Wextra -fPIC -fvisibility=hidden -shared "${lv2_flags[@]}" \
    "$root/plugins.cpp" -o "$bundle/ton3k-practice.so"
temp="$(mktemp -d)"
trap 'rm -rf "$temp"' EXIT
curl -fsSL https://registry.npmjs.org/@coderline/alphatab/-/alphatab-1.8.4.tgz -o "$temp/alphatab.tgz"
printf '%s  %s\n' 70b2c77abc9698a055d90a11d77308b6b41247936476e969d85770e3d4db4602 "$temp/alphatab.tgz" | sha256sum -c -
tar -xzf "$temp/alphatab.tgz" -C "$temp"
cp "$temp/package/dist/alphaTab.min.js" "$bundle/web/alphaTab.min.js.txt"
cp "$temp/package/dist/font/Bravura.woff2" "$bundle/web/Bravura.woff2.txt"
# PiPedal’s MOD resource server accepts .txt but rejects JS, WOFF2 and SF2.
cp "$temp/package/dist/soundfont/sonivox.sf2" "$bundle/web/sonivox.sf2.txt"
cp "$temp/package/dist/soundfont/LICENSE" "$bundle/web/SONiVOX-LICENSE.txt"
find "$temp/package" "$temp/package/dist" "$temp/package/dist/font" -maxdepth 1 \( -iname '*license*' -o -iname '*OFL*' \) -type f -exec cp {} "$bundle/web/" \;
printf '%s\n' "$bundle"
