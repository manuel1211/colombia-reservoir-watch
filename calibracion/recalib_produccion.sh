#!/bin/bash
# Re-corre la hidrología de RAT con el suelo calibrado (operativa 2019-10-24..2026-12-26 e histórica)
# y exporta. Registro: ~/crw/logs/recalib.log
set -uo pipefail
source ~/miniforge3/etc/profile.d/conda.sh
conda activate ~/rat_eval/rat_project/.rat_env
export IMERG_BBOX="-77.0,1.2,-75.0,3.4"
export IMERG_NC_CACHE=/mnt/e/Documentos/Code/RAT/rat_cache/imerg_sub
REPO=/mnt/e/Documentos/Code/RAT/colombia-reservoir-watch
SUELO=~/crw/params/vic_soil_param_calibrado.nc
DOM=~/crw/data/magdalena/basins/alto_magdalena/vic/vic_basin_params/vic_domain.nc
log(){ echo "$(date '+%F %T') $*"; }
python - "$SUELO" "$DOM" <<'PY'
import sys, datetime
from pathlib import Path
from ruamel_yaml import YAML
y = YAML(); suelo, dom = sys.argv[1], sys.argv[2]
def hacer(origen, destino, pasos=None, fin=None):
    c = y.load(Path(origen).expanduser().read_text())
    if pasos: c["GLOBAL"]["steps"] = pasos
    if fin: c["BASIN"]["end"] = fin
    c["VIC"]["vic_global_data"] = False
    c["VIC"]["vic_soil_param_file"] = suelo
    c["VIC"]["vic_domain_file"] = dom
    y.dump(c, Path(destino).expanduser().open("w"))
fin = datetime.date(2026, 12, 26)
hacer("~/crw/config/alto_magdalena_hidro.yml", "~/crw/config/calib_hidro.yml", [5, 6, 7, 8], fin)
hacer("~/crw/config/alto_magdalena_post.yml", "~/crw/config/calib_post.yml", None, fin)
hacer("~/crw_hist/config/alto_magdalena_2016.yml", "~/crw_hist/config/calib_2016.yml", [5, 6, 7, 8, 12, 13, 14])
# Configuración operativa: solo cambia el archivo de suelo (fechas y estado intactos).
hacer("~/crw/config/alto_magdalena.yml", "~/crw/config/alto_magdalena.yml")
PY
[ $? -eq 0 ] || { log "ERROR creando configuraciones"; exit 1; }
correr(){ # $1 config, $2 etiqueta
  log "Inicio $2"
  rat run -p "$1" > ~/crw/logs/recalib_$2.log 2>&1
  R=$(ls -t $3/runs/logs/*.log | head -1)
  if grep -aqE "Error Executing Step|ERROR:run_rat" "$R"; then
    log "ERROR en $2 ($R):"; grep -aE "Error Executing Step|ERROR:run_rat" "$R"; exit 1
  fi
  log "Fin $2 sin errores ($R)"
}
correr ~/crw/config/calib_hidro.yml hidro ~/crw/data
correr ~/crw/config/calib_post.yml post ~/crw/data
correr ~/crw_hist/config/calib_2016.yml hist ~/crw_hist/data
log "Exportando"
python "$REPO/pipeline/rat_export.py" ~/crw_hist/data/magdalena/basins/alto_magdalena/final_outputs 2016-01-01 2021-12-31
python "$REPO/pipeline/rat_export.py" ~/crw/data/magdalena/basins/alto_magdalena/final_outputs 2022-01-01
log FIN
