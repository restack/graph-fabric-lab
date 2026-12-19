#!/usr/bin/env bash
# Build third_party/uet-htsim/build/htsim_breakout, htsim_graph with a NIC rate apart from the
# fabric link rate (P3-U21). Run third_party/uet-htsim/build.sh first: this reuses its pinned
# upstream checkout, copies overlay/ to a scratch folder under build/, applies
# breakout/htsim_breakout.patch there and builds in build/breakout/. overlay/, upstream and
# build/htsim_graph stay as they are. Safe to rerun: unchanged sources keep their timestamps.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
HTSIM="$ROOT/third_party/uet-htsim"
SRC="$HTSIM/src"
WORK="$HTSIM/build/breakout"
JOBS="${JOBS:-2}"

COMMIT="$(tr -d '[:space:]' < "$HTSIM/COMMIT")"
if [ ! -d "$SRC/.git" ] || [ "$(git -C "$SRC" rev-parse HEAD)" != "$COMMIT" ]; then
    echo "p3u21_build.sh: no upstream checkout at $COMMIT in $SRC; run third_party/uet-htsim/build.sh" >&2
    exit 1
fi
if [ -n "$(git -C "$SRC" status --porcelain --untracked-files=no)" ]; then
    echo "p3u21_build.sh: $SRC has local changes; the overlay must not patch upstream" >&2
    exit 1
fi

# Patch a fresh copy, then move only changed files into the CMake source folder.
STAGE="$WORK/stage"
rm -rf "$STAGE"
mkdir -p "$WORK/overlay"
cp -a "$HTSIM/overlay" "$STAGE"
patch -s -p1 --forward --batch --no-backup-if-mismatch -d "$STAGE" < "$HTSIM/breakout/htsim_breakout.patch"
for f in "$STAGE"/*; do
    name="$(basename "$f")"
    cmp -s "$f" "$WORK/overlay/$name" || cp -p "$f" "$WORK/overlay/$name"
done
for f in "$WORK/overlay"/*; do
    [ -e "$STAGE/$(basename "$f")" ] || rm -f "$f"
done
rm -rf "$STAGE"

cmake -S "$WORK/overlay" -B "$WORK/cmake" -DCMAKE_BUILD_TYPE=Release -DHTSIM_SIM="$SRC/htsim/sim" > /dev/null
cmake --build "$WORK/cmake" --target htsim_breakout --parallel "$JOBS"
cp -f "$WORK/cmake/htsim_breakout" "$HTSIM/build/htsim_breakout.tmp"
mv -f "$HTSIM/build/htsim_breakout.tmp" "$HTSIM/build/htsim_breakout"
echo "built $HTSIM/build/htsim_breakout at uet-htsim $COMMIT"
