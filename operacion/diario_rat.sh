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
# Latencia 3 días: IMERG Late ya está publicado y RAT no necesita pronóstico GFS (gfs_days = 0).
rat run -p ~/crw/config/alto_magdalena.yml -o 3 > ~/crw/logs/diario_$(date +%Y%m%d).log 2>&1
RUNLOG=$(ls -t ~/crw/data/runs/logs/*.log | head -1)
if grep -aq "is before the end date" "$RUNLOG"; then
  # RAT necesita al menos un día nuevo desde la corrida anterior; no es un error.
  echo "Sin días nuevos para RAT desde la corrida anterior"
  exit 0
fi
if grep -aqE "Error Executing Step|ERROR:run_rat" "$RUNLOG"; then
  grep -aE "Error Executing Step|ERROR:run_rat" "$RUNLOG"
  echo "RAT terminó con errores; no se exportan resultados" >&2
  exit 1
fi
# En modo operativo RAT reescribe la configuración con el inicio de esta corrida (fecha del
# estado inicial de VIC). Solo se exportan fechas desde ahí: lo anterior ya está guardado y
# no debe reemplazarse.
INICIO=$(grep -m1 "^  start:" ~/crw/config/alto_magdalena.yml | awk '{print $2}')
echo "Exportando fechas desde $INICIO"
python "$REPO/pipeline/rat_export.py" ~/crw/data/magdalena/basins/alto_magdalena/final_outputs "$INICIO"
