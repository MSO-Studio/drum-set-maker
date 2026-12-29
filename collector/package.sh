#!/bin/bash
# Package a completed build. Only the host, the synthetic test plug-in and
# documentation go into the Windows download, never captured WAVs.
set -eu
cd "$(dirname "$0")/.."
out=${1:-build/collector}
dest="$PWD/DrumCollector-Windows.zip"
cp collector/README.md "$out/README.md"
cp "${MINGW_NOTICES:-/usr/share/doc/mingw-w64-common/copyright}" "$out/MinGW-notices.txt"
cd "$out"
sha256sum x64/DrumCollector-x64.exe x64/TestInstrument.dll x86/DrumCollector-x86.exe x86/TestInstrument.dll > SHA256SUMS.txt
zip -X -q - README.md MinGW-notices.txt SHA256SUMS.txt x64/DrumCollector-x64.exe x64/TestInstrument.dll x86/DrumCollector-x86.exe x86/TestInstrument.dll > "$dest"
