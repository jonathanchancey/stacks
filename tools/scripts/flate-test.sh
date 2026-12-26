#!/usr/bin/env bash
set -euo pipefail

cluster_dir=${1:?cluster directory required}
script_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
args=(--path "$cluster_dir")

# tests always cover the selected namespace or the full tree, never a git diff.
unset FLATE_BASE FLATE_PATH_ORIG FLATE_NAMESPACE CLICOLOR_FORCE
if [[ $# -gt 1 ]]; then
  [[ -n $2 ]] || { echo 'namespace must not be empty' >&2; exit 1; }
  args+=(--namespace "$2")
fi

# get ks cannot resolve local source aliases. check the actual test selection
# so an empty namespace still fails without a second discovery pass.
report=$(mktemp)
trap 'rm -f "$report"' EXIT
NO_COLOR=1 "$script_dir/flate.sh" test all "${args[@]}" | tee "$report"
if ! grep -qE '^[[:space:]]+[^[:space:]]+[[:space:]]+Kustomization[[:space:]]' "$report"; then
  echo "no kustomizations found in $cluster_dir${2:+ for namespace $2}" >&2
  exit 1
fi
