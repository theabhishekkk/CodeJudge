#!/usr/bin/env bash
# Build the sandbox images. Usage: build_images.sh [python cpp javascript java go rust]
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/.." && pwd)
declare -A TAGS=([python]=py [cpp]=cpp [javascript]=js [java]=java [go]=go [rust]=rust)
if [ "$#" -eq 0 ]; then set -- python cpp javascript java go rust; fi

pids=()
for language in "$@"; do
  tag="codejudge-${TAGS[$language]}:2"
  { docker build --quiet -t "$tag" -f "$ROOT/sandbox/Dockerfile.$language" "$ROOT" >/dev/null \
      && echo "built $tag"; } &
  pids+=("$!")
done
status=0
for pid in "${pids[@]}"; do wait "$pid" || status=1; done
exit "$status"
