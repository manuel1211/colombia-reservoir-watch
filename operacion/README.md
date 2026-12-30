# Operación diaria de RAT en el equipo local

La parte satelital y de modelación no corre en GitHub Actions: RAT necesita el modelo VIC,
unos 15 GB de datos globales y conservar el estado del modelo entre corridas. Corre en un
PC con Windows + WSL2 (Ubuntu) y sube a `data/rat/` solo las series finales; el flujo de
GitHub Actions publica la página al recibir el push.

## Cadena diaria (`diario.ps1`, tarea programada de Windows)

1. `bajar_imerg_sub.py`: descarga desde NASA GES DISC (cuenta Earthdata en `~/_netrc`) los
   recortes diarios de IMERG Late de los últimos 20 días sobre el Alto Magdalena.
2. `diario_rat.sh` (en WSL): `rat run -o 4` con la configuración de la cuenca, a partir del
   estado del modelo de la corrida anterior, y `pipeline/rat_export.py` a `data/rat/`.
3. Commit y push de `data/rat/`.

## Entorno

- RAT 3.0.19 con los cambios de la rama `crw-earthdata-imerg` del clon local
  (`E:\Documentos\Code\RAT\rat-upstream`): IMERG desde GES DISC con recorte OPeNDAP,
  versiones V07B/V07C, compatibilidad con pandas 3 y viento climatológico tras el fin de
  NCEP/NCAR Reanalysis 1 (17-mar-2026).
- Cuenca: Alto Magdalena hasta la presa de Betania (HydroBASINS nivel 12, 13 254 km²),
  con El Quimbo (GRanD 6929) y Betania (GRanD 1982). La estación de ruteo de El Quimbo se
  movió una celda aguas arriba (-75,59375; 2,40625) para que su área de drenaje coincida
  con HydroBASINS (6 725 frente a 6 666 km²); en la celda original incluía el río Páez.
- Earth Engine: cuenta de servicio del proyecto del usuario; la clave y `secrets.ini`
  están fuera del repositorio.

## Archivos de la corrida que no genera RAT

- `~/crw/params/vic_soil_param_calibrado.nc`: suelo de VIC calibrado (BITACORA.md, M11).
  Se regenera con `python calibracion/vic_calib.py produccion
  calibracion/parametros_calibrados.json ~/crw/params/vic_soil_param_calibrado.nc` (en WSL,
  entorno de RAT).
- `aec/6929_El_Quimbo.csv`: curva área-elevación SRTM completa de El Quimbo. RAT la recorta
  por un falso espejo de agua si la genera él mismo (ver `BITACORA.md`, M6).
- `config/basin_station_latlon.csv`: estación de ruteo de El Quimbo movida a la celda cuyo
  área de drenaje coincide con HydroBASINS.
- `config/alto_magdalena.yml`: configuración de RAT (la ruta de `secrets.ini` se omite).

## Corrida histórica frente a corrida diaria

- Histórica (primera vez): `spin_up: true`, fechas fijas, sin `-o`.
- Diaria: `spin_up: false` y `rat run -p ... -o 3`. RAT toma el estado guardado al final de la
  corrida anterior y reescribe `start`, `end` y `vic_init_state` en la configuración.
  Con `spin_up: true` reiniciaría el modelo 800 días atrás en cada corrida.
