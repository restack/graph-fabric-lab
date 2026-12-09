#!/usr/bin/env bash
# Builds the arXiv source package from the committed paper.
#
# arXiv compiles TeX itself but does not run BibTeX, so the package carries the
# main.bbl that tectonic's BibTeX run produces, next to main.tex, the sections,
# the figures the paper includes and refs.bib. Only committed files go in, so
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
tectonic -X compile main.tex --keep-intermediates > /dev/null 2>&1
figures=$(grep -ho 'figures/[A-Za-z0-9_.-]*\.pdf' main.tex sections/*.tex | sort -u)
tar -czf "$out" main.tex main.bbl refs.bib sections $figures

echo "$out ($(git -C "$repo" rev-parse --short HEAD))"
tar -tzf "$out"
