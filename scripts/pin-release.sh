#!/usr/bin/env bash
# Point every internal composite-action reference at the release being cut,
# so a caller that pins a workflow to that release's commit also gets the
# actions of that release, not whatever main holds later.
#
#   scripts/pin-release.sh v1.2.0
#
# Run it in the release PR, merge, then tag the merge commit with the same
# version. workflow-hygiene.py fails a PR whose references are not all one vX.Y.Z.
set -euo pipefail

version="${1:?usage: scripts/pin-release.sh vX.Y.Z}"
[[ "$version" =~ ^v[0-9]+\.[0-9]+\.[0-9]+$ ]] || { echo "not a vX.Y.Z version: $version" >&2; exit 1; }

cd "$(dirname "$0")/.."
files=$(grep -rlE 'NeuralTrust/workflows-oss/\.github/actions/[A-Za-z0-9_-]+@' .github || true)
[ -n "$files" ] || { echo "no internal action references found" >&2; exit 1; }
for f in $files; do
  sed -E -i.bak "s#(NeuralTrust/workflows-oss/\.github/actions/[A-Za-z0-9_-]+)@[^[:space:]\"']+#\1@${version}#g" "$f"
  rm -f "$f.bak"
done
echo "Internal action references now point at ${version}:"
grep -rhoE 'NeuralTrust/workflows-oss/\.github/actions/[A-Za-z0-9_-]+@[^[:space:]]+' .github | sort | uniq -c
