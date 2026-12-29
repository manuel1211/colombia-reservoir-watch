#!/usr/bin/env bash
# Corrida diaria de RAT (modo operacional) para el Alto Magdalena y exportación al repositorio.
# Se llama desde operacion/diario.ps1. Requiere el entorno descrito en operacion/README.md.
set -euo pipefail
source ~/miniforge3/etc/profile.d/conda.sh
conda activate ~/rat_eval/rat_project/.rat_env
export IMERG_BBOX="-77.0,1.2,-75.0,3.4"
export IMERG_NC_CACHE=/mnt/e/Documentos/Code/RAT/rat_cache/imerg_sub
REPO=/mnt/e/Documentos/Code/RAT/colombia-reservoir-watch
mkdir -p ~/crw/logs
rat run -p ~/crw/config/alto_magdalena.yml -o 4 > ~/crw/logs/diario_$(date +%Y%m%d).log 2>&1
RUNLOG=$(ls -t ~/crw/data/runs/logs/*.log | head -1)
if grep -aq "Error Executing Step" "$RUNLOG"; then
  grep -a "Error Executing Step" "$RUNLOG"
  echo "RAT terminó con errores; no se exportan resultados" >&2
  exit 1
fi
python "$REPO/pipeline/rat_export.py" ~/crw/data/magdalena/basins/alto_magdalena/final_outputs 2022-01-01
