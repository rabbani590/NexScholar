#!/usr/bin/env bash
# The research engine is vendored, never edited here. This compares the engine
# folder with the git tree id recorded when it was vendored.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
want=$(sed -n 's/^tree=//p' infra/ci/engine.version)
have=$(git rev-parse HEAD:engine)
[[ $want == "$have" ]] || { echo "engine/ differs from the vendored version (tree $have, expected $want)" >&2; exit 1; }
echo "engine/ matches $(sed -n 's/^commit=//p' infra/ci/engine.version)"
