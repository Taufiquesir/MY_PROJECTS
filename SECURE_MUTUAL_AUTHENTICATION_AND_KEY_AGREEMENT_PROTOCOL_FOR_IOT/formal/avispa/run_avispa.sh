#!/usr/bin/env bash
# Run both HLPSL models with the OFMC and CL-AtSe back-ends and save the output.
# Needs AVISPA (or the SPAN virtual machine), see formal/avispa/README.md.
set -euo pipefail
cd "$(dirname "$0")"
command -v avispa >/dev/null || { echo "avispa not found: run this inside the SPAN VM or install AVISPA 1.1"; exit 1; }
mkdir -p results
for model in old enhanced; do
  for backend in ofmc cl-atse; do
    echo "== $model / $backend"
    avispa "$model.hlpsl" --"$backend" | tee "results/${model}_${backend}.txt"
  done
done
grep -H -E "^(SAFE|UNSAFE|INCONCLUSIVE)" results/*.txt || true
