# Análisis de diagnóstico

Scripts usados para las decisiones registradas en `BITACORA.md` (2026-12-29).

| Script | Qué hace | Dónde corre |
|---|---|---|
| `aec_quimbo.py` | Curva área-elevación SRTM completa de El Quimbo con las funciones de RAT, sin el recorte por espejo de agua | WSL, entorno de RAT, Earth Engine |
| `diag_area.py` | Correlación de rangos entre el área de cada sensor (radar, óptico, TMS-OS) y el volumen útil de XM | Python con pandas |
| `diag_vol.py` | Volumen desde área de radar + curva; ajuste 2022–2024 y validación 2025–2026 | Python con pandas |
| `lluvia_quimbo.py` | Lluvia mensual CHIRPS, IMERG y ERA5-Land sobre la subcuenca de El Quimbo | WSL, Earth Engine |
| `desfase.py` | Correlación de la lluvia adelantada k meses con los aportes de XM y de VIC | Python con pandas |
| `proyeccion_backtest.py` | Compara persistencia, análogos de ΔV y balance con salida constante para proyectar el volumen útil (M10 de la bitácora) | Python con pandas; lee `docs/data/` |
| `proyeccion_enso.py` | Compara variantes de ponderación de los años análogos por el ONI (M10 de la bitácora) | Python con pandas; recibe `oni.ascii.txt` de NOAA CPC |

Earth Engine: definir `CRW_EE_CUENTA` (cuenta de servicio), `CRW_EE_CLAVE` (ruta de la
clave JSON, fuera del repositorio) y `CRW_EE_PROYECTO`. Los datos de entrada (salidas de
RAT copiadas de WSL y `docs/data/`) se pasan como argumentos.
