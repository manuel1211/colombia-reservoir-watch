# Contexto para retomar el trabajo

Estado al **2026-12-29, ~05:30 (hora de Colombia)**. Este archivo dice dónde está todo, qué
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

| Proceso | Estado | Si se interrumpió |
|---|---|---|
| Corrida histórica de RAT 2022-01-01 a 2026-12-25 | **Terminada** y publicada (pasos 12–14 repetidos con curvas corregidas) | Repetirla exige `spin_up: true` y fechas fijas en una copia de la configuración (no en la operativa): ver `operacion/config/` |
| Descarga IMERG 2013-07-20 a 2019-07-19 | Terminada, sin faltantes | Repetir: `python -I operacion\bajar_imerg_sub.py 2013-07-20 2019-07-19 "-77.0,1.2,-75.0,3.4" E:\Documentos\Code\RAT\rat_cache\imerg_sub` (salta lo ya descargado) |
| Proceso que mantiene despierto el PC (10 h desde ~00:30) | Termina ~10:30 | No hace falta retomarlo |
| Calibración de VIC (DDS, 150 corridas, ~4 min c/u), `~/crw_calib` | **En curso** desde 2026-12-29 ~11:15; registro `~/crw_calib/dds.csv`, bitácora `dds.log` | Reanudar (continúa donde quedó): en PowerShell `Start-Process wsl.exe -ArgumentList '-d','Ubuntu','--','bash','-c','"cd ~/crw_calib && bash /mnt/e/Documentos/Code/RAT/rat_cache/calib.sh dds N 1 >> ~/crw_calib/dds.log 2>&1"' -WindowStyle Hidden` con N = 150 − corridas hechas. Preparación desde cero: `calib.sh preparar`. Método: M11 de la bitácora |
| Corrida 2016–2021 (`~/crw_hist`, aparte de la operativa) | Terminada y exportada | `~/crw_hist/run_hist.sh`; exportar con `rat_export.py <final_outputs> 2016-01-01 2021-12-31` |

Archivos que la corrida necesita y que no crea RAT (copias en el repositorio):
- `operacion/aec/6929_El_Quimbo.csv` → `~/crw/data/magdalena/basins/alto_magdalena/post_processing/post_processing_gee_aec/`
- `operacion/config/basin_station_latlon.csv` → `~/crw/data/magdalena/basins/alto_magdalena/ro/pars/`
- `operacion/config/alto_magdalena.yml` → `~/crw/config/` (poner la ruta real de `secrets.ini`)

Después de cada corrida: en WSL, con el entorno de RAT,
`python pipeline/rat_export.py ~/crw/data/magdalena/basins/alto_magdalena/final_outputs 2022-01-01`
y luego `python site/build_site.py` (o dejar que GitHub Actions lo haga al hacer push).

## 4. Operación diaria (activa desde 2026-12-29)

- Tarea programada de Windows «Colombia Reservoir Watch - RAT diario», 06:00, con el usuario
  conectado; si el PC estaba apagado, corre al encender. Ejecuta `operacion/diario.ps1`.
- Registro: `E:\Documentos\Code\RAT\rat_cache\logs\diario_AAAAMMDD.log` (Windows) y
  `~/crw/logs/diario_AAAAMMDD.log` y `~/crw/data/runs/logs/` (WSL).
- La configuración operativa de WSL tiene `spin_up: false`; RAT la reescribe en cada corrida.
- Ver estado: `Get-ScheduledTask -TaskName 'Colombia Reservoir Watch - RAT diario' | Get-ScheduledTaskInfo`.

## 5. Pasos siguientes (en orden)

1. Verificar las corridas automáticas de los próximos días (commits «Datos RAT al …»).
   La proyección a 90 días (M10 de la bitácora, `site/proyeccion.py`) se recalcula sola
   en cada publicación; no requiere pasos manuales.
2. Calibrar VIC (flujo base y capa profunda; ver diagnóstico de estacionalidad en la
   bitácora) y comparar lluvia satelital con pluviómetros del IDEAM.
3. Salidas con ΔS mensual del radar; viento real (ERA5, requiere cuenta Copernicus del
   usuario); ruta de CHIRPS-GEFS para pronóstico; otros embalses.

## 6. Hallazgos que condicionan todo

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
- La fusión TMS-OS de RAT no sirve en el Alto Magdalena por nubosidad; el radar Sentinel-1
  solo sí (volumen útil de El Quimbo, validación 2025–2026: NSE 0,81). Betania no es
  observable por área. Detalle en `BITACORA.md`, M6 y M8.
- La curva área-elevación de El Quimbo debe ser la completa de `operacion/aec/`; si RAT la
  regenera, la recorta mal.
