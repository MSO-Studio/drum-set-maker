#!/bin/bash
# Debian / MinGW-w64. Build without pulling any plug-in SDKs.
set -eu
cd "$(dirname "$0")/.."
out=${1:-build/collector}
mkdir -p "$out"
flags=(-static -std=c11 -O2 -Wall -Wextra -Werror -s -Wl,--no-insert-timestamp)
libs=(-lole32 -lshell32 -luuid -lcomdlg32 -lcomctl32 -lwinmm -lgdi32)
for arch in x86_64 i686; do
    name=x64
    if [ "$arch" = i686 ]; then name=x86; fi
    compiler=$arch-w64-mingw32-gcc-posix
    mkdir -p "$out/$name" "$out/tests/$name"
    "$compiler" "${flags[@]}" -municode -mwindows collector/collector.c \
        -o "$out/$name/DrumCollector-$name.exe" "${libs[@]}"
    "$compiler" "${flags[@]}" -shared -Wl,--disable-auto-image-base tests/test_instrument.c -o "$out/$name/TestInstrument.dll"
    cp "$out/$name/TestInstrument.dll" "$out/tests/$name/"
    "$compiler" "${flags[@]}" tests/collector_test.c -o "$out/tests/$name/check.exe" "${libs[@]}"
done
