source ~/miniforge3/etc/profile.d/conda.sh
conda activate ~/rat_eval/rat_project/.rat_env
mkdir -p ~/crw_calib
cp /mnt/e/Documentos/Code/RAT/rat_cache/xm_el_quimbo.csv ~/crw_calib/
cd ~/crw_calib
python -W ignore /mnt/e/Documentos/Code/RAT/colombia-reservoir-watch/calibracion/vic_calib.py "$@"
