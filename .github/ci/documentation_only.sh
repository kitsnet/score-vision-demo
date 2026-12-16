#!/usr/bin/env bash
# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

set -euo pipefail
export LC_ALL=C

git_dir=$1
base=$2
merge=$3
[[ "$base" =~ ^[0-9a-f]{40}$ && "$merge" =~ ^[0-9a-f]{40}$ ]] || exit 1
paths=$(mktemp)
trap 'rm -f "$paths"' EXIT

# Classify both sides of renames and all mode changes using the full tree diff.
git --git-dir="$git_dir" diff-tree --no-commit-id --no-renames --ignore-submodules=none \
  --raw -r -z "$base" "$merge" -- > "$paths"
[[ -s "$paths" ]] || exit 1
while IFS= read -r -d '' change; do
  IFS= read -r -d '' path || exit 1
  [[ "$change" =~ ^:(000000|100644)\ (000000|100644)\ [0-9a-f]{40}\ [0-9a-f]{40}\ [ADM]$ ]] || exit 1
  case "$path" in
    README.md|CONTRIBUTING.md|docs/tutorials/AGENTS.example.md) ;;
    docs/*)
      [[ "$path" =~ ^docs/((quickstart|tutorials|verification|experiments)/)?[A-Za-z0-9][A-Za-z0-9_-]*\.md$ ]] || exit 1
      ;;
    *) exit 1 ;;
  esac
done < "$paths"
# A partial final record must not turn a mixed diff into a documentation-only one.
[[ -z "$change" ]]
