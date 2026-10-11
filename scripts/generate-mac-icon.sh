#!/bin/zsh
# Rebuild the Finder and Dock icon from the approved Book Keeper badge.
set -euo pipefail

repo_dir="$(cd -- "$(dirname -- "$0")/.." && pwd)"
source_svg="$repo_dir/frontend/src/assets/brand/book-keeper-badge.svg"
output_icns="$repo_dir/macos/AppIcon.icns"

for tool in rsvg-convert magick; do
  if ! command -v "$tool" >/dev/null 2>&1; then
    print -u2 "Missing $tool; install librsvg and ImageMagick to regenerate AppIcon.icns."
    exit 1
  fi
done

temp_dir="$(mktemp -d "${TMPDIR:-/tmp}/book-keeper-icon.XXXXXX")"
trap 'rm -rf -- "$temp_dir"' EXIT

# The badge has its own inset. Center it at 928 px on the 1024 px icon canvas
# so the visible mark has a normal macOS Dock margin.
rsvg-convert --width=928 --height=928 --output "$temp_dir/badge.png" "$source_svg"
magick -size 1024x1024 xc:none "$temp_dir/badge.png" -gravity center -composite "$temp_dir/master.png"
iconset="$temp_dir/AppIcon.iconset"
mkdir -p "$iconset"
for logical in 16 32 128 256 512; do
  /usr/bin/sips -z "$logical" "$logical" "$temp_dir/master.png" --out "$iconset/icon_${logical}x${logical}.png" >/dev/null
  doubled=$((logical * 2))
  /usr/bin/sips -z "$doubled" "$doubled" "$temp_dir/master.png" --out "$iconset/icon_${logical}x${logical}@2x.png" >/dev/null
done
# Pack PNG representations directly. iconutil on this host rejects even a
# round-trip iconset extracted from Apple's TextEdit icon.
/usr/bin/python3 - "$iconset" "$output_icns" <<'PY'
import struct
import sys
from pathlib import Path

iconset, output = map(Path, sys.argv[1:])
entries = [
    (b"icp4", "icon_16x16.png"), (b"ic11", "icon_16x16@2x.png"),
    (b"icp5", "icon_32x32.png"), (b"ic12", "icon_32x32@2x.png"),
    (b"ic07", "icon_128x128.png"), (b"ic13", "icon_128x128@2x.png"),
    (b"ic08", "icon_256x256.png"), (b"ic14", "icon_256x256@2x.png"),
    (b"ic09", "icon_512x512.png"), (b"ic10", "icon_512x512@2x.png"),
]
parts = []
for kind, name in entries:
    png = (iconset / name).read_bytes()
    parts.append(kind + struct.pack(">I", len(png) + 8) + png)
body = b"".join(parts)
output.write_bytes(b"icns" + struct.pack(">I", len(body) + 8) + body)
PY
print "Created $output_icns"
