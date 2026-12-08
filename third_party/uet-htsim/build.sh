#!/usr/bin/env bash
# Fetch uet-htsim at the pinned commit (if needed) and build htsim_graph with the overlay.
#   third_party/uet-htsim/build.sh            -> third_party/uet-htsim/build/htsim_graph
# Safe to rerun: it checks the checkout's commit and rebuilds only what changed.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_URL="https://github.com/ultraethernet/uet-htsim"
COMMIT="$(tr -d '[:space:]' < "$HERE/COMMIT")"
SRC="$HERE/src"
BUILD="$HERE/build"
JOBS="${JOBS:-$(nproc)}"

if [ ! -d "$SRC/.git" ]; then
    git clone --quiet "$REPO_URL" "$SRC"
fi
if [ "$(git -C "$SRC" rev-parse HEAD)" != "$COMMIT" ]; then
    git -C "$SRC" fetch --quiet origin "$COMMIT" 2>/dev/null || git -C "$SRC" fetch --quiet origin
    git -C "$SRC" checkout --quiet "$COMMIT"
fi
if [ -n "$(git -C "$SRC" status --porcelain --untracked-files=no)" ]; then
    echo "build.sh: $SRC has local changes; the overlay must not patch upstream" >&2
    exit 1
fi

cmake -S "$HERE/overlay" -B "$BUILD" -DCMAKE_BUILD_TYPE=Release -DHTSIM_SIM="$SRC/htsim/sim" > /dev/null
cmake --build "$BUILD" --target htsim_graph --parallel "$JOBS"
echo "built $BUILD/htsim_graph at uet-htsim $COMMIT"
