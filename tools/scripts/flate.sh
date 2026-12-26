#!/usr/bin/env bash
set -euo pipefail

tools_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
kube_version=$(yq -er '.kubeVersion' "$tools_dir/flate.yaml")
api_versions=$(yq -r '.apiVersions | join(",")' "$tools_dir/flate.yaml")

# ci renders each checkout separately. older revisions have no heaps source.
cluster_dir=${FLATE_PATH:-.}
previous=
for arg in "$@"; do
  if [[ $previous == --path || $previous == -p ]]; then
    cluster_dir=$arg
  elif [[ $arg == --path=* || $arg == -p=* ]]; then
    cluster_dir=${arg#*=}
  elif [[ $arg == -p?* ]]; then
    cluster_dir=${arg#-p}
  fi
  previous=$arg
done
if [[ -f $cluster_dir/apps/flux-system/heaps/app/gitrepository.yaml ]]; then
  set -- "$@" --source-root flux-system/heaps=tools/scripts/fixtures/heaps
fi

exec flate "$@" --kube-version "$kube_version" --api-versions "$api_versions" \
  --supply "$tools_dir/flate-supply.yaml" --no-progress
