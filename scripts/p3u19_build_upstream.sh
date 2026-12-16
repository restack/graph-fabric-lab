#!/usr/bin/env bash
# P3-U19: build upstream htsim_uec at the pinned commit and at the commit that recorded
# htsim/sim/datacenter/validate_outputs/validate_load_balancing_snd.out.
#
#   scripts/p3u19_build_upstream.sh
#     -> third_party/uet-htsim/build/htsim/datacenter/htsim_uec          (pinned, COMMIT)
#     -> third_party/uet-htsim/build/p3u19/build-<recorded>/datacenter/htsim_uec
#
# Both live under third_party/uet-htsim/build/, which git ignores. The recorded commit is a
# --shared clone of the pinned checkout, so nothing is fetched twice. Neither checkout may carry
# local changes. JOBS defaults to 2.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
HTSIM="$ROOT/third_party/uet-htsim"
RECORDED="${P3U19_RECORDED:-26582774401d2679e13a1141b3aad652dff34b63}"
JOBS="${JOBS:-2}"

JOBS="$JOBS" "$HTSIM/build.sh" > /dev/null
cmake --build "$HTSIM/build" --target htsim_uec --parallel "$JOBS" > /dev/null
echo "pinned   $(cat "$HTSIM/COMMIT") $HTSIM/build/htsim/datacenter/htsim_uec"

WORK="$HTSIM/build/p3u19"
SRC="$WORK/src-$RECORDED"
BUILD="$WORK/build-$RECORDED"
mkdir -p "$WORK"
if [ ! -d "$SRC/.git" ]; then
    git clone --quiet --shared --no-checkout "$HTSIM/src" "$SRC"
fi
if [ "$(git -C "$SRC" rev-parse HEAD 2>/dev/null)" != "$RECORDED" ]; then
    git -C "$SRC" checkout --quiet --detach "$RECORDED"
fi
if [ -n "$(git -C "$SRC" status --porcelain --untracked-files=no)" ]; then
    echo "p3u19_build_upstream.sh: $SRC has local changes" >&2
    exit 1
fi
cmake -S "$SRC/htsim/sim" -B "$BUILD" -DCMAKE_BUILD_TYPE=Release > /dev/null
cmake --build "$BUILD" --target htsim_uec --parallel "$JOBS" > /dev/null
echo "recorded $RECORDED $BUILD/datacenter/htsim_uec"
