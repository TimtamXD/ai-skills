#!/usr/bin/env bash
# Lists every name a change declares on its added lines (types, fields, functions, parameters, locals and test helpers),
# so each one can be held to the naming principle before the change is called done.
# Usage, from the repository root: new_names.sh <base> [<head>]
set -euo pipefail
base=${1:?usage: new_names.sh <base> [<head>]}
head=${2:-HEAD}
git diff "$base" "$head" -- '*.kt' '*.java' '*.ts' '*.tsx' |
  grep '^+' | grep -v '^+++' |
  grep -oE '\b(fun|val|var|class|object|interface|enum class|typealias|const|let|function|type)[[:space:]]+[A-Za-z_][A-Za-z0-9_.]*|[(,][[:space:]]*[a-z][A-Za-z0-9_]*[[:space:]]*:[[:space:]]*[A-Z][A-Za-z0-9_<>?.]*' |
  sed -E 's/^(fun|val|var|class|object|interface|enum class|typealias|const|let|function|type)[[:space:]]+//; s/^[(,][[:space:]]*//; s/[[:space:]]*:.*//; s/.*\.//' |
  sort -u
