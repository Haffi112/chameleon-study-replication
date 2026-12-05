#!/usr/bin/env bash
# Run the notebooks and save them with their output.
#   bash build_notebooks.sh            all notebooks (00_overview last, because it reads the others' checks)
#   bash build_notebooks.sh 02         only notebooks whose name starts with 02
set -euo pipefail
cd "$(dirname "$0")"
PY=${PY:-.venv/bin/python}
if [ $# -eq 0 ]; then set -- 01 02 03 04 05 00; fi
for prefix in "$@"; do
  for nb in "$prefix"*.ipynb; do
    "$PY" -m jupyter nbconvert --to notebook --execute --inplace --ExecutePreprocessor.timeout=7200 \
          --ExecutePreprocessor.kernel_name=python3 "$nb"
    echo "built $nb"
  done
done
