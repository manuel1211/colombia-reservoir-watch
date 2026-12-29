# Contexto para retomar el trabajo

Estado al **2026-12-29, ~00:30 (hora de Colombia)**. Este archivo dice dónde está todo, qué
estaba corriendo y cómo retomarlo si el equipo se apaga. La historia completa, los métodos
y la justificación de cada decisión están en [`BITACORA.md`](BITACORA.md); la operación
diaria en [`operacion/README.md`](operacion/README.md).

## 1. Objetivo

Página pública que se actualiza a diario con el estado de 7 embalses colombianos (datos
oficiales de XM) y, empezando por El Quimbo y Betania, estimaciones satelitales y de
modelación hidrológica con RAT (Reservoir Assessment Tool, Universidad de Washington).

- Página: https://manuel1211.github.io/colombia-reservoir-watch/
- Repositorio: https://github.com/manuel1211/colombia-reservoir-watch (público)
- Evaluación técnica inicial: documento «Colombia Reservoir Watch: evaluación técnica de
  RAT» (Claude Docs), https://claude.ai/artifact/Tnjq5mSeiRKwxc8ERgGnLv

## 2. Dónde está cada cosa

| Qué | Dónde |
|---|---|
| Este repositorio (sitio, datos XM y RAT exportados, scripts) | `E:\Documentos\Code\RAT\colombia-reservoir-watch` |
| Clon de RAT con los cambios propios | `E:\Documentos\Code\RAT\rat-upstream`, rama `crw-earthdata-imerg` (6 commits sobre v3.0.19 `b697f31`); copia en `operacion/rat_parches/` |
| Entorno de RAT | WSL Ubuntu: `~/rat_eval/rat_project/.rat_env` (conda); el comando `rat` ejecuta el código del clon de `E:` (archivo `rat-dev.pth`) |
| Modelos y parámetros de RAT | `~/rat_eval/rat_project/{models,params}` |
| Datos globales (solo Sudamérica en VIC) | `~/rat_eval/rat_project/global_data` (~15 GB) |
| Configuración de la cuenca | `~/crw/config/alto_magdalena.yml` (completa), `_hidro.yml` (pasos 1–8), `_ruteo.yml` (pasos 7–8) |
| Polígono de la cuenca | `~/crw/basins/alto_magdalena.json` (HydroBASINS nivel 12 hasta Betania) |
| Datos y salidas de RAT | `~/crw/data/magdalena/basins/alto_magdalena/` (`final_outputs/` = series finales) |
| Estación de ruteo corregida de El Quimbo | `~/crw/data/magdalena/basins/alto_magdalena/ro/pars/basin_station_latlon.csv` |
| Registros de RAT | `~/crw/data/runs/logs/` y `~/crw/data/magdalena/logs/alto_magdalena/` |
| Caché de lluvia IMERG (recortes) | `E:\Documentos\Code\RAT\rat_cache\imerg_sub` |
| Credenciales (Earth Engine, NASA Earthdata) | Fuera de los repositorios; `secrets.ini` lo indica la clave `CONFIDENTIAL.secrets` de la configuración. Nunca copiarlas aquí. |

Cuentas: Earth Engine (cuenta de servicio `crw-rat` en el proyecto de Earth Engine del
usuario), NASA Earthdata (archivo `_netrc` del usuario), GitHub (`gh`, cuenta
`manuel1211`, commits con correo privado de GitHub).

## 3. Qué estaba corriendo y cómo retomarlo

| Proceso | Cómo saber si terminó | Si se interrumpió |
|---|---|---|
| Corrida histórica de RAT 2022-01-01 a 2026-12-25 (iba en el paso 10: área satelital de El Quimbo; Betania ya completo) | Existe `~/crw/run_done.txt` y `final_outputs/sarea_tmsos/` tiene `El_Quimbo` y `Betania` | En WSL: `~/crw/run_quimbo.sh` (repite todo; la hidrología tarda ~30 min y el área ~3–4 h). Para repetir solo el área y lo posterior, copiar la configuración con `steps: [9, 10, 12, 13, 14]` y correr `rat run -p <archivo>` con las variables `IMERG_BBOX` e `IMERG_NC_CACHE` del script |
| Descarga IMERG 2013-07-20 a 2019-07-19 (para ampliar a 2016) | La caché tiene ~4 900 archivos | Repetir: `python -I operacion\bajar_imerg_sub.py 2013-07-20 2019-07-19 "-77.0,1.2,-75.0,3.4" E:\Documentos\Code\RAT\rat_cache\imerg_sub` (salta lo ya descargado) |
| Proceso que mantiene despierto el PC (10 h) | — | No hace falta retomarlo |

Ojo: la hidrología (pasos 1–8) ya se corrió aparte con el relleno de viento y la estación
corregida; la corrida histórica principal usa esos resultados en los pasos 13–14. Si se
repite `run_quimbo.sh` completo, el archivo de estación corregido se conserva (RAT solo
lo crea si no existe).

## 4. Pasos siguientes (en orden)

1. Al terminar la corrida histórica: en WSL,
   `python /mnt/e/Documentos/Code/RAT/colombia-reservoir-watch/pipeline/rat_export.py ~/crw/data/magdalena/basins/alto_magdalena/final_outputs`
   → `data/rat/el-quimbo.csv` y `data/rat/betania.csv`. Luego `python site/build_site.py`,
   revisar la página en local y hacer push (GitHub Actions publica).
2. Probar `operacion/diario.ps1` a mano y registrar la tarea programada de Windows
   (diaria 06:00, «ejecutar en cuanto sea posible» si el equipo estaba apagado).
3. Diagnóstico de estacionalidad: comparar lluvia mensual de la cuenca IMERG frente a
   CHIRPS (Earth Engine) y frente a los aportes de XM.
4. Ampliar la serie a 2016–2026 (nueva corrida con inicio 2016-01-01).
5. Calibrar VIC; reemplazar el viento climatológico (ERA5 requiere cuenta Copernicus del
   usuario); corregir la ruta de CHIRPS-GEFS para el pronóstico; ampliar a otros embalses.

## 5. Hallazgos que condicionan todo

- NOAA terminó NCEP/NCAR Reanalysis 1 (viento de RAT) el 2026-03-17: sin el parche
  `4fdd113` RAT no corre después de esa fecha.
- GES DISC publica IMERG diario como V07C desde 2026-03-03 (parche `c81beef`).
- GES DISC rechaza IPv4 desde WSL tras ráfagas de descargas; por eso la lluvia se baja
  desde Windows por IPv6, de a un archivo.
- La API de XM falla desde GitHub Actions con descargas masivas; el histórico vive en
  `data/xm/` y a diario solo se piden 10 días.
- El disco virtual de WSL está en C:; no descomprimir parámetros VIC de otros continentes.
- VIC sin calibrar: volumen anual de aportes correcto en El Quimbo (+0,6 %), estacionalidad
  equivocada (pico simulado mar–abr; observado jun–jul).
