# Contexto para retomar el trabajo

Estado al **2026-12-29, ~22:15 (hora de Colombia), pausa acordada con el usuario**. Este archivo dice dónde está todo, qué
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
| Procesos que mantienen despierto el PC | El de la noche terminó; el de la calibración (`despierto_calib.ps1`) se apaga solo ~11 h después de las 11:15 | No hace falta retomarlos |
| Calibración de VIC (DDS, 150 corridas), `~/crw_calib` | **Terminada** 2026-12-29 ~21:15; validada 2022–2026; parámetros en `calibracion/parametros_calibrados.json` | Resultados y decisión: M11 de la bitácora |
| Paso a producción del suelo calibrado (`calibracion/recalib_produccion.sh`, copia en `rat_cache/`): re-corrida 2019-10-24 → 2026-12-26, pasos 12–14, histórica 2016–2021 y exportación | **Terminado** 2026-12-29 21:42 sin errores; registro `~/crw/logs/recalib.log` | Si se interrumpe: volver a lanzarla igual (en PowerShell `Start-Process wsl.exe -ArgumentList '-d','Ubuntu','--','bash','-c','"bash /mnt/e/Documentos/Code/RAT/rat_cache/recalib_produccion.sh > ~/crw/logs/recalib.log 2>&1"' -WindowStyle Hidden`). Respaldo previo: `~/crw_respaldo_precalib_20261229` |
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

## 5. Punto de pausa (2026-12-29 noche)

No queda ningún proceso propio corriendo. Todo está en GitHub (último commit de trabajo
`72ed636`, más este cierre). Lo último que se informó al usuario: resultados de la
calibración de VIC (M11), paso a producción y el hallazgo de las salidas infladas de RAT.

**Lo primero al retomar:**
1. Revisar la corrida de 2026-12-30 06:00, la primera con el suelo calibrado:
   `E:\Documentos\Code\RAT\rat_cache\logs\diario_20261230.log` y un commit
   «Datos RAT al …» en GitHub. Si falló, el respaldo previo está en
   `~/crw_respaldo_precalib_20261229`.
2. Criterio de reversión del suelo calibrado (M11): si el KGE mensual de los aportes en
   operación cae a 0 o menos, volver a `vic_global_data: true` y re-correr.
3. Preguntar al usuario cuál de los pasos siguientes prefiere (abajo, punto 2 en adelante).

## 6. Pasos siguientes (en orden)

1. Verificar las corridas automáticas de los próximos días (commits «Datos RAT al …»).
   La proyección a 90 días (M10 de la bitácora, `site/proyeccion.py`) se recalcula sola
   en cada publicación; no requiere pasos manuales.
2. VIC ya calibrado (M11). Pendiente: explicar el sesgo +16 % de 2022–2026 y el pico
   adelantado; comparar lluvia satelital con pluviómetros del IDEAM.
3. Salidas de RAT infladas (PBIAS +96 % frente a XM): `calc_outflow` suma n+1 días de
   aporte sobre n días (~30 %) y pone en cero los negativos. Corregir el parche o
   calcular salidas con ΔS mensual del radar.
4. Pronóstico oficial de ENSO (IRI/CPC) en la proyección; viento real (ERA5, requiere cuenta Copernicus del
   usuario); ruta de CHIRPS-GEFS para pronóstico; otros embalses.

## 7. Hallazgos que condicionan todo

- NOAA terminó NCEP/NCAR Reanalysis 1 (viento de RAT) el 2026-03-17: sin el parche
  `4fdd113` RAT no corre después de esa fecha.
- GES DISC publica IMERG diario como V07C desde 2026-03-03 (parche `c81beef`).
- GES DISC rechaza IPv4 desde WSL tras ráfagas de descargas; por eso la lluvia se baja
  desde Windows por IPv6, de a un archivo.
- La API de XM falla desde GitHub Actions con descargas masivas; el histórico vive en
  `data/xm/` y a diario solo se piden 10 días.
- El disco virtual de WSL está en C:; no descomprimir parámetros VIC de otros continentes.
- VIC con suelo calibrado desde el 2026-12-29 (`~/crw/params/vic_soil_param_calibrado.nc`,
  `vic_global_data: false`): KGE mensual 0,51 en validación 2022–2026 (original −0,02);
  el pico sigue adelantado 1–2 meses. La red de ruteo de 1/16° pierde área: el aporte se
  multiplica por 1,163 (El Quimbo) y 1,097 (Betania) al exportar.
- La fusión TMS-OS de RAT no sirve en el Alto Magdalena por nubosidad; el radar Sentinel-1
  solo sí (volumen útil de El Quimbo, validación 2025–2026: NSE 0,81). Betania no es
  observable por área. Detalle en `BITACORA.md`, M6 y M8.
- La curva área-elevación de El Quimbo debe ser la completa de `operacion/aec/`; si RAT la
  regenera, la recorta mal.
