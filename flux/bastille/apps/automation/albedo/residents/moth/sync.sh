#!/bin/sh
set -eu

cd "$(dirname "$0")"
for file in thermals.py AGENTS.md; do
  checksum=$(cksum < "$file")
  kubectl exec -i -n automation deploy/albedo -c app -- sh -eu -c '
    umask 077
    mkdir -p /home/albedo/residents/moth
    cd /home/albedo/residents/moth
    tmp=$(mktemp "./.$1.XXXXXX")
    trap "rm -f $tmp" 0
    cat > "$tmp"
    test "$(cksum < "$tmp")" = "$2"
    mv -f "$tmp" "$1"
  ' sh "$file" "$checksum" < "$file"
done
