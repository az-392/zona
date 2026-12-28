#!/bin/sh
# Copy what may be public into a clone of az-392/zona: export.sh <folder>
set -eu
cd "$(dirname "$0")/.."
git ls-files .github .gitignore SKILL.md reader.md assets scripts tests docs/animation-rules.md |
  tar -cf - -T - | tar -xf - -C "$1"
