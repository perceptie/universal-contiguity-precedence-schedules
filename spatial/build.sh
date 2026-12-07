#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")"
export TMPDIR="$PWD/native/tmp"
mkdir -p "$TMPDIR"
make -B -C native
c++ -O3 -std=c++20 native/peak_area.cpp -o native/peak_area
rmdir "$TMPDIR"

