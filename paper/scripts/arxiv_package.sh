#!/usr/bin/env bash
# Builds the arXiv source package from the committed paper.
#
# arXiv uses main.bbl when present. Ship Tectonic's generated bibliography
# alongside main.tex, the sections, cited figures and refs.bib so the build
# uses the same references as the paper. Only committed files go in, so
# local notes in paper/ never reach the archive.
#
# Usage: paper/scripts/arxiv_package.sh   ->  paper/arxiv-source.tar.gz
set -euo pipefail

repo=$(git -C "$(dirname "$0")" rev-parse --show-toplevel)
out="$repo/paper/arxiv-source.tar.gz"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

git -C "$repo" archive HEAD paper | tar -x -C "$work"
cd "$work/paper"
if ! tectonic -X compile main.tex --keep-intermediates --keep-logs >build.log 2>&1; then
    tail -n 30 build.log >&2
    exit 1
fi
if ! grep -Fq '\bibitem' main.bbl || grep -Ei 'undefined (references|citations)|multiply defined labels|There were undefined' main.log; then
    echo "Check the bibliography and cross-references before submitting." >&2
    exit 1
fi
figures=$(grep -ho 'figures/[A-Za-z0-9_.-]*\.pdf' main.tex sections/*.tex | sort -u)
tar -czf "$out" main.tex main.bbl refs.bib sections $figures

echo "$out ($(git -C "$repo" rev-parse --short HEAD))"
tar -tzf "$out"
