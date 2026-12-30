# Bitácora de Colombia Reservoir Watch

Registro cronológico de lo que se hizo, con qué datos, qué se decidió y por qué. Sirve para
reconstruir el sistema, como metadato de los productos publicados y como contexto antes de
cambiar algo. Cada entrada indica fecha, qué se hizo, por qué y el resultado. Las
credenciales nunca se escriben aquí.

Documentos relacionados:
- Evaluación técnica inicial (RAT, fuentes de datos, piloto, arquitectura, plan por fases):
  documento «Colombia Reservoir Watch: evaluación técnica de RAT» (Claude Docs).
- Operación diaria local: [`operacion/README.md`](operacion/README.md).

---

## Estado actual (resumen vivo)

| Componente | Estado | Dónde |
|---|---|---|
| Página pública | En línea, se publica a diario 08:00 COT | https://manuel1211.github.io/colombia-reservoir-watch/ |
| Datos XM (volumen, capacidad, aportes, salidas) | Diario, 6 embalses, desde 2000 | `data/xm/`, `pipeline/xm_update.py` |
| RAT, piloto Alto Magdalena (El Quimbo, Betania) | 2016–2026 publicado; operación diaria activa; volumen satelital de El Quimbo validado (NSE 0,86 en 2025–2026); Betania solo área | PC local (WSL), `operacion/`, ver `CONTEXTO.md` |
| Calibración hidrológica (VIC, El Quimbo) | En operación desde el 2026-12-29: suelo calibrado en toda la cuenca; KGE mensual de aportes 0,51 en validación 2022–2026 (antes −0,02 sin factor de área; 0,17 lo publicado) | `calibracion/`, M11 |
| Proyección de volumen a 90 días (El Quimbo) | En línea: análogos históricos ponderados por El Niño (ONI) desde la última fecha de radar; habilidad 0,07–0,23 frente a persistencia, banda P10–P90 con cobertura 79–80 % | `site/proyeccion.py`, M10 |
| Pronóstico (plugin forecast de RAT) | Desactivado: URL de CHIRPS-GEFS rota | — |

Decisiones vigentes:
1. Sitio estático en GitHub Pages, construido por GitHub Actions.
2. RAT corre en el PC del usuario (no en la nube) y sube solo series finales.
3. Piloto: cuenca del Alto Magdalena hasta Betania (contiene El Quimbo y Betania).

---

## Métodos y criterios

Cada criterio indica de dónde sale (código de RAT 3.0.19, código propio o decisión) y dónde
cambiarlo. Las rutas de RAT son relativas a `src/rat/` del clon local.

### M1. Datos oficiales (XM) y estado del embalse — código propio

- **Volumen útil (%)** = `VoluUtilDiarMasa / CapaUtilDiarMasa × 100`, ambos del mismo día.
  Se usa la capacidad útil de ese día porque XM la ha cambiado en el tiempo; con una
  capacidad fija, los porcentajes antiguos quedarían sesgados. (`site/build_site.py`)
- **Salidas (m³/s)** = (turbinado + vertimiento + descargas) [m³/día] / 86 400. XM no
  publica filas para días sin un componente, así que esos días cuentan como 0 desde la
  primera fecha en que el embalse reporta alguno (antes de esa fecha, sin dato). Supuesto:
  ausencia de fila = 0 m³; podría subestimar si XM omite datos por error.
- **Aportes (m³/s)**: `AporCaudal` del río asociado al embalse; la referencia es
  `AporCaudalMediHist` (media histórica que publica XM). Peñol no tiene río asignado aún.
- **Estado frente a lo normal**: para el día del año d se calculan los percentiles
  P10, P50 y P90 del volumen útil (%) de todos los años anteriores al año en curso, con un
  mínimo de 5 años (`MIN_ANIOS_CLIMATOLOGIA`); se descarta el 29-feb.
  Bajo: % ≤ P10; Alto: % ≥ P90; Normal: entre ambos.
  **Por qué P10/P90:** son umbrales no paramétricos (no suponen normalidad, que no se
  cumple en series acotadas 0–100 %) y corresponden a «1 de cada 10 años». Para un criterio
  más estricto usar P5/P95; con registros cortos (El Quimbo desde 2015) los percentiles
  son inestables.
- **Cambio en 7 días** (puntos porcentuales) = % hoy − % hace 7 días.
- **Aportes en 7 días (% de la media)** = media de `AporCaudal` en 7 días / media de
  `AporCaudalMediHist` en los mismos días × 100.
- **Actualización**: cada día se piden de nuevo los últimos 10 días (`DIAS_REVISION`)
  porque XM corrige datos recientes; el dato nuevo reemplaza al anterior en ese tramo.

### M2. Lluvia: IMERG — RAT + adaptación propia

- Producto: GPM IMERG Late Run, diario, V07 (V07B hasta 2026-03-02, V07C desde
  2026-03-03), malla 0,1°. RAT usa Early (latencia ~4 h) para los 2 días más recientes y
  Late (~14 h, mejor calibrado) para fechas más antiguas (`_determine_precip_version`).
- Conversión: el NetCDF de GES DISC trae mm/día con ejes (tiempo, lon, lat); se transpone
  a (lat, lon), se ordena de norte a sur y se multiplica por 10 para reproducir las
  décimas de mm del GeoTIFF de PPS, porque `process_precip` multiplica por 0,1 después.
  Verificado: el recorte OPeNDAP coincide exactamente con el archivo global.
- Remuestreo a la malla del modelo (0,0625°) con `gdalwarp` dentro del recuadro de la cuenca.
- Días faltantes: promedio del día anterior y el siguiente; si falta uno, se copia el otro.
- Ventana de descarga: lon −77,0 a −75,0, lat 1,2 a 3,4 (cubre la cuenca, de −76,63 a
  −75,34 y de 1,56 a 3,05, con margen de al menos una celda del modelo).

### M3. Temperatura y viento — RAT + adaptación propia

- Tmax/Tmin: NOAA CPC Global Temperature (0,5°, diario).
- Viento: NCEP/NCAR Reanalysis 1, componentes u y v a 10 m, 6-horario → media diaria.
- **Relleno climatológico** (propio, por el fin de R1 el 2026-03-17): para cada día sin
  dato, u(d) = media de u el mismo día del año en todos los años completos descargados
  (hoy 2019–2025; se excluyen años ya rellenados para no promediar relleno con relleno).
  Si el día 366 no tiene suficientes años bisiestos, se usa el último día disponible.
  **Efecto esperado:** pierde la variabilidad diaria del viento; afecta sobre todo la
  evaporación (término aerodinámico de Penman) y poco a los caudales. **Cambiar:** con
  una fuente real (ERA5 vía CDS, o análisis GFS) reemplazando `_complete_wind_year` en
  `data_processing/newdata.py`.

### M4. Modelo hidrológico: MetSim + VIC + ruteo — RAT

- MetSim desagrega la meteorología diaria a subdiaria (radiación, humedad, presión).
- VIC 5 (imagen) a 0,0625° (~6,9 km) con parámetros de suelo y vegetación globales de RAT
  para Sudamérica (`samerica_params.nc`), **sin calibrar**.
- *Spin-up*: RAT corre VIC 800 días antes de la fecha de inicio para que la humedad del
  suelo y el agua subterránea no dependan del estado inicial (`rat_basin.py`).
- Ruteo: modelo de Lohmann (VIC routing) con velocidad 1,5 m/s, difusión 800 m²/s e
  hidrograma unitario de RAT (`params/routing/`). Salida en pies³/s; RAT multiplica por
  0,028316847 para m³/s.
- **Criterio de ubicación de la presa en la red** (propio): RAT asigna la estación a la
  celda que contiene la coordenada de la presa. Se aceptó una ubicación si el área de
  drenaje de la celda difiere menos de ~5 % del área aguas arriba de HydroBASINS nivel 12
  en el mismo punto; si no, se mueve a la celda vecina (radio 2 celdas) cuya área mejor
  coincide. El Quimbo: 11 754 → 6 725 km² (referencia 6 666); Betania: 13 253 (ref. 13 314).
  Las áreas se calcularon acumulando celdas con la dirección de flujo D8 de RAT
  (`global_drt_flow_16th.tif`), con área de celda = (111,32 km × 0,0625)² × cos(lat).

### M5. Área inundada por satélite: TMS-OS — RAT

- Ópticos (Landsat 5/7/8/9, Sentinel-2): dentro del polígono GRanD ampliado 500 m (`BUFFER_DIST`), se
  clasifica cada imagen con k-means en cascada (`ee.Clusterer.wekaCascadeKMeans`, 2 a 7
  grupos, entrenado con hasta 5 000 píxeles) sobre NDWI, MNDWI y SWIR2; el grupo de agua
  es el de mayor índice de agua medio. Si no hay suficientes píxeles para entrenar,
  umbral NDWI ≥ 0,3 (`NDWI_THRESHOLD`). Los píxeles bajo nube se corrigen con la
  ocurrencia de agua de JRC Global Surface Water (`JRC/GSW1_4`): se marcan como agua los
  píxeles enmascarados cuya ocurrencia supera un umbral derivado de la parte visible
  (método de Zhao y Gao, sufijo `zhao_gao` en los archivos; la clasificación sigue a
  Cordeiro et al., sufijo `cordeiro`).
- Se descartan escenas con nubes ≥ 90 % (`CLOUD_THRESHOLD`/`CLOUD_COVER_LIMIT`).
  **Por qué tan permisivo:** la corrección de nubes recupera parte del área; un umbral más
  estricto dejaría muy pocas fechas en los Andes (ver conteo de nubes 2024).
- Radar Sentinel-1 (VV): filtro focal de 30 m, ángulos de incidencia entre 31,66° y
  45,4°, agua = VV < −13 dB (y > −32 dB para excluir no-datos). Se eliminan valores con
  |z| > 3 y se interpola.
- **Fusión TMS-OS** (Trend-based Multi-Sensor Optical-SAR): la serie óptica se corrige con
  la tendencia del área SAR en ventanas de 14 días cuando se desvía más de 5 %
  (`AREA_DEVIATION_THRESHOLD_PCNT`); luego se suaviza con Savitzky–Golay (ventana 7,
  orden 3). Antes de que exista SAR, se usa media móvil ponderada por (101 − % nubes),
  ventana 3. Los vacíos se interpolan linealmente hasta 13 pasos.

### M6. Curva área-elevación (AEC) y cambio de almacenamiento — RAT

- AEC observada desde SRTM 1″ (`USGS/SRTMGL1_003`) en Earth Engine: para cada cota h, área
  = número de píxeles con elevación ≤ h dentro del polígono × 900 m².
- Bajo el agua el DEM no ve el fondo. RAT detecta el espejo de agua como el mayor salto de
  área entre cotas consecutivas (z-score) y extrapola hacia abajo: ajusta un polinomio de
  grado 2 (o 1 si falla) de cota en función de área, con derivada positiva y con el
  intercepto entre el fondo de la presa y +5 m. El fondo se toma del río GRWL aguas
  abajo o de un percentil del DEM MERIT cerca de la presa.
  *(Corrección: en la evaluación inicial se describió como «ley de potencia»; el código
  usa este polinomio restringido.)*
- El área de la curva incluye el margen de 500 m alrededor del polígono GRanD.
- RAT solo extrapola si la configuración trae la ubicación y la altura de la presa
  (`dam_lat`, `dam_lon`, `dam_height` en `GEE.reservoir_vector_file_columns_dict`); se
  usan las columnas de GRanD `LAT_DD`, `LONG_DD`, `DAM_HGT_M`. Sin ellas la curva se corta
  en el espejo de agua y no se extrapola (pasó en la primera corrida).
- **El Quimbo (decisión propia):** SRTM (2000) es anterior al llenado (2015), así que el DEM
  ve el fondo del vaso. Aun así, la prueba de espejo de agua de RAT dio un falso positivo
  (z = 3,8 > 3 en 716 m, donde la ladera simplemente se abre) y cortó la curva por debajo
  de 716 m (69,8 km², casi el embalse lleno), con lo que casi todas las áreas observadas
  quedaban por debajo de la curva y la cota salía constante. Se reemplazó por la curva
  SRTM completa (578–1100 m), calculada con las mismas funciones de RAT (diferencia 0,0
  km² en las cotas comunes), con la columna `Elevation_Observed`, que es la señal con la
  que RAT reconoce una curva ya procesada y no la recorta. Copia en `operacion/aec/`.
- **Betania:** SRTM ve el espejo de agua a 563 m; RAT extrapoló con polinomio de grado 2
  hasta un fondo de 502 m (método MERIT, sin archivo GRWL).
- Cota a partir del área: interpolación lineal en la AEC.
- **Volumen de la curva (propio):** V(h) = Σ (h_{i+1} − h_i)·(A_i + A_{i+1})/2 desde el
  fondo de la curva, en km²·m = millones de m³ (Mm³). Para áreas repetidas en la curva se
  usa la cota más baja, para que área → cota sea una función.
- **ΔS entre dos fechas satelitales** (regla del trapecio):
  ΔS = (h₁ − h₀) × (A₁ + A₀) / 2, con A en m² y h en m.
  Supuesto: las paredes del vaso varían linealmente entre las dos cotas.

### M7. Evaporación y salidas — RAT

- Evaporación del embalse con Penman (Dingman):
  E = Δ·Rn / (ρλ·(Δ+γ)) + K_E·γ·u·(e_s − e_a) / (Δ+γ), en mm/día, con
  e_s = 0,6108·exp(17,27·T/(237,3+T)), Δ = 4098·e_s/(237,3+T)²,
  γ = 1000·P/(0,622·2,45·10⁶), K_E = 1,26·A^−0,05 (A en km²), ρλ = 28,34 W·d/(mm·m³).
  Rn, T, u, e_a y P vienen de las salidas de VIC/MetSim sobre el embalse.
- **Salidas**: volumen de salida entre dos fechas satelitales =
  Σ aportes diarios − ΔS. **En RAT 3.0.19 la evaporación está comentada en esta fórmula**
  (`core/run_postprocessing.py`, `# - df['evap_vol']`), es decir, la salida incluye la
  evaporación. Caudal de salida = volumen / (días × 86 400); los negativos se ponen en 0.
  Consecuencia: errores de aportes o de ΔS pasan directo a las salidas.

### M8. Validación contra XM — código propio (`site/build_site.py`)

En fechas comunes, con o = observado (XM) y s = simulado (RAT), n ≥ 10:
- NSE = 1 − Σ(s−o)² / Σ(o−ō)². 1 es perfecto; 0 equivale a predecir la media observada;
  < 0, peor que la media.
- KGE (Gupta et al., 2009) = 1 − √((r−1)² + (α−1)² + (β−1)²), con r = correlación,
  α = σs/σo (variabilidad), β = μs/μo (sesgo). Se considera aceptable KGE > −0,41 (mejor
  que la media) y bueno > 0,5, como referencia habitual en la literatura.
- PBIAS = 100 × Σ(s−o) / Σo; positivo = sobrestima.
- RMSE = √(media de (s−o)²), en las unidades de la variable; r de Pearson.
- **Qué se compara:**
  - Almacenamiento: volumen útil satelital frente al volumen útil de XM, en fechas de
    radar (ver abajo). Como el volumen muerto es constante, Δ(volumen útil) = Δ(volumen
    total), y el desplazamiento c absorbe la diferencia de definición.
  - Aportes: diarios, m³/s, frente a `AporCaudal`. Para Betania, XM reporta la cuenca
    propia («BETANIA CP», sin lo que entrega El Quimbo), así que se compara con
    simulado Betania − simulado El Quimbo.
  - Aportes también en medias mensuales, porque el error de días puntuales castiga mucho
    un modelo sin calibrar y lo que interesa primero es la estacionalidad.
  - Salidas: valores de RAT (escalonados entre fechas TMS-OS) frente a turbinado +
    vertimiento + descargas diarios.
- **Volumen útil satelital (propio, solo El Quimbo):**
  V_sat(t) = V_curva(h(A_radar(t))) + c, con c = mediana de (V_xm − V_curva) en las fechas
  de radar hasta 2024-12-31 (`CALIBRACION_HASTA`). Las métricas que se publican como
  principales son las de 2025–2026 (validación), que no intervienen en c.
  **Por qué un desplazamiento y no una regresión:** la curva ya da la variación de
  volumen; lo único desconocido es el cero (volumen bajo el fondo de la curva frente al
  cero del volumen útil de XM). Se probó también V_xm = a + b·V_curva: en validación
  rindió peor (NSE 0,69 frente a 0,81 con ajuste 2022–2024), es decir, la pendiente
  ajustada no generaliza. La mediana resiste valores atípicos del radar. Con ajuste
  2016–2024: c = −438,8 Mm³ (2026-12-29). Antes del ajuste se descartan compuestos de
  radar con |z| > 3 (regla de RAT).
  **Cambiar:** fecha de corte o tipo de ajuste en `site/build_site.py`.
- **Por qué radar y no TMS-OS** (2026-12-29, El Quimbo 2022–2026, correlación de rangos
  de Spearman entre el área y el volumen útil de XM en las mismas fechas):
  radar solo 0,95 (0,74–0,98 según el año); TMS-OS 0,53; óptico sin suavizar 0,42 (13
  fechas útiles en 5 años); solo 10,9 % de las escenas ópticas con < 20 % de nubes.
  TMS-OS ancla la serie a escenas ópticas nubladas y degrada la señal del radar.
- **Betania sin volumen satelital:** radar 0,58 (0,33–0,86 según el año); su volumen útil
  varía en un rango pequeño (293–736 Mm³) y el área casi no cambia. Ninguna variante del
  ajuste supera NSE 0,3 en validación. Se publica solo el área, con la advertencia.
- **Aportes de Betania:** XM reporta la cuenca propia («BETANIA CP»), así que se compara
  con Betania simulado − El Quimbo simulado (`rat_restar_aporte_de` en
  `config/embalses.json`).

### M9. Criterios de diseño y de selección

- **Piloto**: se priorizó un embalse con datos XM completos, vaso visible en el DEM
  (llenado después de 2000), área suficiente para Landsat (70 km²) y un embalse aguas
  abajo para la cascada. El Quimbo cumple los cuatro.
- **Cuenca**: la mínima que contiene los embalses del piloto y su área aportante (hasta
  Betania), con HydroBASINS nivel 12 (la mayor resolución disponible en Earth Engine).
- **Periodo**: 2022–2026 para una primera corrida corta que incluye la sequía de El Niño
  2023–24; se ampliará a 2016 (primer año completo de El Quimbo lleno).
- **Latencia operativa**: 3 días (valor de la documentación de RAT): IMERG Late ya está
  publicado y no se usa pronóstico GFS. Se empezó con 4 y se cambió el 2026-12-29.
- **Paso 11 (altimetría) omitido**: requiere cuenta AVISO, que no se tiene. SWOT
  (Hydrocron, sin credenciales) es la alternativa a evaluar.

### M10. Proyección del volumen útil a 90 días — código propio (`site/proyeccion.py`)

**Qué es.** Una proyección estadística del volumen útil de El Quimbo que parte del último
volumen estimado con radar. No es un pronóstico hidrológico: no usa pronóstico del tiempo
ni el modelo VIC, y repite el comportamiento histórico conjunto de lluvias y operación.
Se eligió así porque VIC aún no está calibrado (KGE mensual 0,21, pico desfasado ~3 meses)
y el plugin de pronóstico de RAT está roto (CHIRPS-GEFS); un pronóstico basado en ellos
sería peor que este.

**Trayectorias análogas.** Con t0 la última fecha de radar y V0 su volumen satelital,
para cada año y de operación (desde `proyeccion_analogos_desde` = 2016, primer año
completo con El Quimbo lleno) se toma, de XM,

    ΔV_y(k) = V_y(a + k) − V_y(a),   a = mismo día del año que t0,  k = 0..90

y la trayectoria del año y es clip(V0 + ΔV_y(k), 0, capacidad útil actual). Se exige
≥ 5 años; un año se descarta si le falta el dato inicial o más del 10 % de los días (los
huecos menores se interpolan). 29 de febrero → 28 de febrero.

**Ponderación por El Niño – Oscilación del Sur (ENSO).** Cada año pesa

    w_y = exp(−(ONI_y − ONI_t0)² / (2σ²)),   σ = 1,0 °C  (`ENSO_SIGMA`)

con ONI el Índice Oceánico El Niño de NOAA CPC (anomalía de temperatura del mar en
Niño 3.4, media de 3 meses; `pipeline/oni_update.py` → `data/indices/oni.csv`). En cada
fecha se usa solo el ONI ya publicado: la temporada que termina el mes anterior a
(fecha − 10 días) (`DIAS_PUBLICACION`), lo mismo en la evaluación que en la operación,
para no usar información futura. La línea central es la mediana ponderada; la mediana
sin ponderar se muestra como referencia. n efectivo de años = 1/Σw̃², con w̃ los pesos
normalizados.

Por qué el ONI: en Colombia El Niño reduce la lluvia, sobre todo de diciembre a febrero.
En los datos, la correlación de Spearman entre el ONI en t0 y ΔV a 90 días (XM) es −0,32
para inicios en enero–marzo y −0,34 en octubre–diciembre (El Niño → más descenso), +0,29
en abril–junio y +0,08 en julio–septiembre.

Elección de σ (evaluación con 289 inicios; RMSE a 30 / 60 / 90 días, Mm³):

| Variante | Todos | \|ONI\| ≥ 1 (41 inicios) | El Niño (ONI ≥ 0,5) | La Niña (ONI ≤ −0,5) |
|---|---|---|---|---|
| Sin ponderar | 202 / 287 / 353 | 259 / 415 / 539 | 195 / 250 / 275 | 208 / 334 / 441 |
| σ = 0,3 | 225 / 321 / 405 | 271 / 421 / 555 | 218 / 294 / 335 | 256 / 409 / 566 |
| σ = 0,5 | 208 / 293 / 361 | 251 / 407 / 517 | 203 / 269 / 306 | 219 / 347 / 463 |
| σ = 0,8 | 203 / 281 / 343 | 233 / 369 / 486 | 182 / 230 / 268 | 221 / 338 / 446 |
| σ = 1,2 | 201 / 279 / 347 | 229 / 356 / 483 | 177 / 217 / 258 | 216 / 335 / 449 |
| 3 vecinos | 221 / 311 / 382 | 231 / 395 / 543 | 186 / 253 / 294 | 246 / 362 / 488 |
| 5 vecinos | 207 / 290 / 358 | 236 / 381 / 500 | 186 / 237 / 278 | 221 / 346 / 450 |

(tabla generada con una versión preliminar de la regla de publicación del ONI; script
`analisis/proyeccion_enso.py`). σ entre 0,8 y 1,2 mejora en todos los grupos salvo La
Niña, donde empata; los núcleos estrechos (σ ≤ 0,5, 3 vecinos) empeoran porque dejan muy
pocos años. Se tomó σ = 1,0, en medio del intervalo bueno, sin afinar más para no
sobreajustar con solo 10 años.

**Banda P10–P90 (calibrada con errores).** Con ~10 análogos (o ~2 efectivos con la
ponderación), los cuantiles entre años dan una banda demasiado estrecha: P10–P90 de los
análogos sin ponderar contuvo el valor real solo el 52–68 % de las veces. Por eso la banda
es mediana + cuantiles 10 y 90 de los errores (obs XM − mediana ponderada) de la
evaluación retrospectiva, por horizonte k. Como los inicios son fechas de radar, la banda
incluye el error del satélite (k = 0) y el del método.

Si |ONI_t0| ≥ 1 (`ENSO_FUERTE`), esos cuantiles se multiplican por
k(h) = RMSE(inicios fuertes) / RMSE(todos), con k ≥ 1. Los inicios fuertes son 39, de
solo 6 años: estimar sus propios cuantiles dio cobertura de 59–69 % (sobreconfiada);
escalar los de todos dio 74–85 %, la más cercana a 80 % entre las opciones probadas
(propios, todos, escalados, unión de ambos, P5–P95 de todos).

**Evaluación retrospectiva.** Inicios: todas las fechas de radar desde 2017 cuya ventana de
90 días tiene datos XM (289). Cada inicio excluye su propio año como análogo; sí usa años
posteriores, que en operación real no existirían: la evaluación es algo optimista.
Referencia: persistencia (V(t0+k) = V0 satelital). Habilidad = 1 − RMSE/RMSE_persistencia.
Cobertura: la banda se estima sin el año del inicio evaluado.

| Grupo | Horizonte | RMSE proyección | RMSE sin ENSO | RMSE persistencia | Habilidad | Cobertura |
|---|---|---|---|---|---|---|
| Todos (289) | 15 d | 157 | 155 | 169 | 0,07 | 79 % |
| | 30 d | 201 | 202 | 236 | 0,15 | 79 % |
| | 60 d | 279 | 287 | 358 | 0,22 | 80 % |
| | 90 d | 347 | 353 | 449 | 0,23 | 80 % |
| \|ONI\| ≥ 1 (39) | 15 d | 169 | 177 | 190 | 0,11 | 62 % |
| | 30 d | 231 | 260 | 281 | 0,18 | 74 % |
| | 60 d | 364 | 419 | 436 | 0,17 | 85 % |
| | 90 d | 485 | 540 | 588 | 0,17 | 77 % |

(Mm³; capacidad útil ≈ 2.288 Mm³.) La ponderación casi no cambia el promedio general, pero
reduce el error 10–13 % a 30–90 días en eventos fuertes, que es cuando más importa.

**Limitación importante (diciembre de 2026).** El ONI de SON 2026 es +2,73, más extremo
que cualquier año análogo (el mayor es 2023 con +1,74). La proyección queda dominada por
2023 (69 %), 2018 (18 %) y 2019 (10 %), ~2 años efectivos, y extrapola: un evento más
fuerte que 2023 puede bajar más. La página lo advierte automáticamente cuando |ONI_t0|
supera el de todos los análogos.

**Alternativa descartada: balance con aportes análogos y salida constante.**
V0 + Σ(I_y − Ō_30)·0,0864, con Ō_30 la salida media de los 30 días previos. Habilidad
negativa (−0,04 a −0,39): la salida real cambia con la operación y mantenerla constante
acumula error. El balance de XM sí cierra (r diario 0,94, mensual 0,96; sesgo
−0,8 Mm³/día, probablemente evaporación y pérdidas), así que el problema es el supuesto
de operación, no los datos. Script: `analisis/proyeccion_backtest.py`.

**Qué cambiar y dónde.**
- Años análogos: `proyeccion_analogos_desde` en `config/embalses.json`.
- `HORIZONTE`, `HORIZONTES_TABLA`, `ENSO_SIGMA`, `ENSO_FUERTE`, `DIAS_PUBLICACION` en
  `site/proyeccion.py`.
- Mejoras previstas: usar el pronóstico oficial de ENSO (IRI/CPC) en lugar del ONI
  observado; aportes de VIC calibrado con lluvia pronosticada para los primeros 15 días;
  escenarios de operación explícitos una vez se tenga la regla de operación.

### M11. Calibración de VIC para El Quimbo — código propio (`calibracion/vic_calib.py`)

**Por qué.** VIC con los parámetros globales de RAT acierta poco el régimen de aportes de
El Quimbo (2016–2021: KGE diario 0,17, mensual 0,28, sesgo −20 %); el pico llega en
marzo–abril en vez de junio–julio y el río casi se seca en verano. El diagnóstico de
estacionalidad (entrada del 2026-12-29) descartó la lluvia como causa: falta
almacenamiento lento (capa profunda y flujo base).

**Parámetros por defecto en la cuenca** (archivo continental de RAT, `samerica_params.nc`):
b (infilt) = 0,2; Ds = 0,001; Dsmax 3,5–226 mm/día (mediana 36); Ws = 0,9; c = 2;
espesores de capa 0,1 / 0,2 / 0,7 m. Con Ds = 0,001 el flujo base lineal es casi nulo
(Ds·Dsmax ≈ 0,04 mm/día con la capa llena) y solo aparece flujo base cuando la capa 3
supera el 90 % (Ws) de su capacidad, de golpe: por eso la respuesta es rápida y el estiaje
se vacía.

**Formulación de flujo base de VIC (ARNO).** Con W3 la humedad de la capa 3 y W3max su
capacidad:

    Qb = (Ds·Dsmax / (Ws·W3max)) · W3                                   si W3 ≤ Ws·W3max
    Qb = (Ds·Dsmax / (Ws·W3max)) · W3 + (Dsmax − Ds·Dsmax/Ws) · ((W3 − Ws·W3max)/(W3max − Ws·W3max))^c   si no

Más Ds y menos Ws → más flujo base lineal y lento; más espesor d3 → más almacenamiento y
respuesta más retardada; b controla qué fracción de la lluvia escurre de inmediato
(curva de infiltración variable).

**Parámetros calibrados y rangos** (rangos usuales en la literatura de VIC, p. ej.
Nijssen et al. 2001, Xie et al. 2007; b, Ds, Ws, d2 y d3 se fijan iguales en toda la
subcuenca; Dsmax conserva su patrón espacial y se multiplica):

| Parámetro | Original | Rango | Escala de búsqueda |
|---|---|---|---|
| b (infilt) | 0,2 | 0,001–0,5 | lineal |
| Ds | 0,001 | 0,001–1 | logarítmica |
| Dsmax (multiplicador) | 1 | 0,05–3 | logarítmica |
| Ws | 0,9 | 0,2–1,0 | lineal |
| d2, espesor capa 2 (m) | 0,2 | 0,1–1,5 | lineal |
| d3, espesor capa 3 (m) | 0,7 | 0,3–4,0 | lineal |

Al cambiar espesores, la humedad inicial (mm) se escala en la misma proporción para no
superar la capacidad. No se calibran el ruteo (velocidad 1,5 m/s y difusión 800 m²/s de
RAT: afectan el tiempo de tránsito en días, no el retardo de meses), ni c, ni la
vegetación.

**Montaje.** Se reproducen los pasos 5–8 de RAT fuera de RAT, con sus mismos archivos
(forzantes de MetSim de la corrida 2016–2021, parámetros de suelo de la cuenca, red de
flujo `fl.asc`, hidrograma unitario `uh.txt`, ejecutables `vic_image.exe` y `rout`), pero
solo con las 118 celdas de 1/16° que drenan a El Quimbo (máscara en el dominio y
`run_cell`), lo que reduce cada corrida a ~4 min. Verificación: con los parámetros
originales el caudal reproducido coincide con el publicado por RAT (diferencia máxima
0,005 m³/s en 2016–2021, correlación 1,0).

**Corrección por área de drenaje.** La red de ruteo de 1/16° solo lleva 5.732 km² a la
estación de El Quimbo; la cuenca real mide 6.665 km² (CATCH_SKM de GRanD v1.3). El caudal
simulado se multiplica por 6.665/5.732 = 1,163 antes de compararlo con XM (supuesto: el
área faltante rinde lo mismo por km²). Sin esta corrección la calibración compensaría el
área faltante distorsionando los parámetros de suelo. Un primer intento sin el factor se
detuvo tras 2 corridas y se guardó aparte (`~/crw_calib/dds_sin_factor_area.*`).

**Función objetivo.** J = 1 − (KGE diario + KGE mensual)/2 sobre 2016-01-01–2021-12-31
contra los aportes diarios de XM. KGE (Gupta et al. 2009) combina correlación, razón de
variabilidad y sesgo; el mensual premia acertar la estacionalidad (el defecto principal)
y amortigua el ruido diario de los aportes de XM, que se calculan por balance. Se
registran además NSE diario, NSE de log(Q) (flujos bajos), r y PBIAS.

**Calentamiento.** Cada corrida empieza el 2013-10-23 desde la humedad inicial del archivo
de parámetros; los 26 meses hasta 2016-01-01 no entran en la función objetivo.

**Algoritmo.** DDS (Dynamically Dimensioned Search, Tolson y Shoemaker 2007), pensado para
presupuestos de cientos de corridas: parte de los parámetros originales, perturba cada
vez un subconjunto que se reduce con las iteraciones (probabilidad 1 − ln i / ln N),
con paso 0,2 del rango normalizado, y acepta solo mejoras. Presupuesto: 150 corridas
(~10 h), semilla 1. El registro `~/crw_calib/dds.csv` permite reanudar.

**Validación.** Con los parámetros elegidos se corre 2019-10-24 (primer dato de las
forzantes de la corrida operativa) → 2026-12-26 y se evalúa 2022–2026, periodo no usado en
la calibración; se compara con los parámetros originales en el mismo periodo. Los 26 meses
previos a 2022 son calentamiento.

**Resultado (2026-12-29).** Mejor corrida: n.º 142 de 150 (J = 0,527; la original, 0,894).
Parámetros en `calibracion/parametros_calibrados.json`:

| Parámetro | Original | Calibrado | Lectura física |
|---|---|---|---|
| b (infilt) | 0,2 | 0,387 | más escorrentía directa en lluvias intensas |
| Ds | 0,001 | 0,00107 | sin cambio práctico: el flujo base lineal sigue casi nulo |
| Dsmax (multiplicador) | 1 | 0,427 | la capa profunda suelta el agua a menos de la mitad de velocidad |
| Ws | 0,9 | 0,592 | el flujo base no lineal empieza con la capa al 59 % y no al 90 % |
| d2 (m) | 0,2 | 0,97 | |
| d3 (m) | 0,7 | 2,38 | suelo total 0,1 + 0,97 + 2,38 = 3,45 m frente a 1,0 m: mucho más almacenamiento |

Métricas contra los aportes de XM (caudal simulado × factor de área 1,163):

| Métrica | Calibración 2016–2021, original | Calibración 2016–2021, calibrado | Validación 2022–2026, original | Validación 2022–2026, calibrado |
|---|---|---|---|---|
| KGE diario | 0,09 | 0,35 | −0,08 | 0,31 |
| KGE mensual | 0,13 | 0,59 | −0,02 | 0,51 |
| r diario | 0,25 | 0,39 | 0,20 | 0,36 |
| r mensual | 0,49 | 0,61 | 0,35 | 0,54 |
| NSE diario | −1,56 | −0,07 | −2,29 | −0,13 |
| NSE de log(Q) | −2,94 | −0,01 | −2,92 | 0,00 |
| PBIAS | −6,7 % | −9,2 % | +16,9 % | +16,5 % |

Caudal medio mensual 2022–2026 (m³/s):

| | Ene | Feb | Mar | Abr | May | Jun | Jul | Ago | Sep | Oct | Nov | Dic |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| XM | 159 | 188 | 249 | 220 | 285 | 413 | 385 | 274 | 201 | 213 | 194 | 168 |
| Calibrado | 208 | 229 | 380 | 394 | 374 | 391 | 329 | 243 | 199 | 230 | 258 | 203 |
| Original | 207 | 239 | 552 | 468 | 386 | 421 | 265 | 106 | 125 | 241 | 310 | 132 |

Lectura:
- Lo que se corrigió: el estiaje. El mínimo mensual 2022–2026 pasa de 20 m³/s (original)
  a 93 (XM: 88), y agosto–septiembre quedan cerca de lo observado. La mejora se sostiene
  en el periodo de validación, que no intervino en la calibración.
- Lo que sigue mal: el pico simulado empieza en marzo–mayo, uno a dos meses antes que el
  observado (junio–julio), y el NSE diario sigue por debajo de 0, así que el modelo no
  sirve para el caudal de un día concreto, sí para el régimen mensual. Los aportes diarios
  de XM se calculan por balance y son ruidosos, lo que también limita el NSE diario.
- Sesgo: −9 % en 2016–2021 y +16 % en 2022–2026 con ambos juegos de parámetros (por año:
  +9, +27, +23, +7 y +23 % en 2022–2026). Como no depende de los parámetros de suelo, viene
  de las forzantes o del área. Causa no determinada; candidatos: lluvia IMERG, viento
  climatológico desde marzo de 2026 (M5), factor de área.
- Equifinalidad: DDS con una semilla da un juego de parámetros posible, no el único. Las
  corridas 129, 139 y 142 difieren en Ws y Ds con J casi igual.

**Decisión: adoptarlo en la operación.** Mejora todas las métricas en el periodo
independiente salvo el sesgo, que no cambia. Criterio para revertir: si en la operación
diaria el KGE mensual móvil de 12 meses cae por debajo del original (≈ 0), volver al
archivo de suelo de RAT (`vic_global_data: true`).

**Paso a producción.**
- Archivo de suelo de toda la cuenca (271 celdas) con los mismos valores:
  `python calibracion/vic_calib.py produccion calibracion/parametros_calibrados.json
  ~/crw/params/vic_soil_param_calibrado.nc`. Regionalización: la parte de la cuenca de
  Betania que no drena a El Quimbo recibe los parámetros de El Quimbo (vecina, mismo clima
  y geología andina). No se calibró aparte porque sus aportes en XM dependen de la
  descarga regulada de El Quimbo.
- Configuración de RAT: `vic_global_data: false`, `vic_soil_param_file` apuntando a ese
  archivo y `vic_domain_file` al dominio de la cuenca que ya generó RAT.
- Hidrología re-corrida desde el 2019-10-24 (calentamiento de 800 días de RAT) hasta el
  2026-12-26 para regenerar el estado de VIC y del ruteo del que parte la corrida diaria;
  luego los pasos 12–14 y la corrida histórica 2016–2021 (pasos 5–8 y 12–14). Respaldo de
  todo lo anterior: `~/crw_respaldo_precalib_20261229` (estados, salidas y CSV exportados).
- Factor de área en la exportación (`factor_area_aporte` en `config/embalses.json`,
  aplicado en `pipeline/rat_export.py`):

| Estación | Área de ruteo (1/16°) | Área real (GRanD CATCH_SKM) | Factor |
|---|---|---|---|
| El Quimbo | 5.732 km² | 6.665 km² | 1,1628 |
| Betania | 11.996 km² | 13.154 km² | 1,0965 |

  La cuenca propia de Betania (Betania − El Quimbo), que es con la que se compara XM,
  queda en 13.154 − 6.665 = 6.489 km², igual a la real. La salida por balance de RAT se
  corrige sumándole (f − 1) veces el aporte medio entre las dos fechas con ΔS, la misma
  ventana que usa RAT (`calc_outflow`, que suma ambos extremos de la ventana).

---

## 2026-12-28 — Evaluación técnica

- Se clonó RAT (UW-SASWE/RAT, v3.0.19, commit b697f31) y se revisó código y documentación.
  Licencia GPL-3.0 (el `pyproject.toml` dice MIT, inconsistente con LICENSE y setup.py).
- Se instaló RAT en WSL2 Ubuntu con miniforge (`rat init`). Solo corre en Linux/WSL.
- Se verificó acceso real a fuentes: API XM sin clave (24 embalses, desde 2000); datos
  abiertos IDEAM en datos.gov.co (catálogo, nivel, precipitación; caudales medios diarios no
  tabulares); Hydrocron/SWOT sin credenciales; catálogos STAC de Sentinel/Landsat; IMERG
  requiere login; CHIRPS-GEFS en la ruta que usa RAT devuelve 404.
- Nubosidad 2024 (escenas Sentinel-2 con ≤20 % nubes): Peñol 12, Guavio 8, Betania 7,
  El Quimbo 4, Chuza 3, San Rafael 3, Urrá 0. **Por qué importa:** la serie de área
  dependerá mucho de Sentinel-1 (radar).
- Piloto elegido: **El Quimbo** (llenado en 2015, posterior a los DEM públicos, por lo que
  el DEM ve el vaso vacío; Betania aguas abajo permite estudiar la cascada).
- Hallazgo: la prueba oficial `rat test` reporta «Test Passed» aunque no genere archivos.

## 2026-12-28 — Sitio diario con datos de XM

- `pipeline/xm_update.py` (pydataxm 0.3.19): métricas VoluUtilDiarMasa, CapaUtilDiarMasa,
  VolTurbMasa, VertMasa, DescMasa (Embalse) y AporCaudal, AporCaudalMediHist (Río).
  Mapeo de nombres XM en `config/embalses.json`. San Rafael no reporta a XM (acueducto).
- `site/build_site.py`: % de volumen útil = volumen útil / capacidad útil del mismo día;
  salidas = turbinado + vertimiento + descargas (días sin reporte = 0 desde la primera
  fecha con reporte); estado frente a percentiles 10/90 del mismo día del año (sin el año en
  curso, mínimo 5 años).
- `site/index.html`: mapa Leaflet, tarjetas, gráficas Plotly, tabla y CSV.
- Repositorio público `manuel1211/colombia-reservoir-watch`; commits con el correo privado
  de GitHub por decisión del usuario.
- **Problema:** desde los servidores de GitHub la API de XM cortaba la conexión al pedir
  2000–hoy (pydataxm lanza cientos de peticiones paralelas). Se probó con `curl` desde
  GitHub: cada petición individual responde en <1 s. **Decisión:** guardar el histórico en
  `data/xm/` dentro del repositorio y pedir a diario solo los últimos 10 días (XM corrige
  datos recientes). Además, descarga por tramos anuales con reintentos para recargas.

## 2026-12-28 — Credenciales y cuentas

- Earth Engine: cuenta de servicio `crw-rat` en el proyecto del usuario (ya registrado en
  Earth Engine), roles Earth Engine Resource Admin y Service Usage Consumer. La clave se
  guarda fuera de los repositorios.
- NASA: el usuario tiene cuenta Earthdata (no NASA PPS, que es la que espera RAT).
- GitHub: `gh` autenticado con la cuenta del usuario.

## 2026-12-28 — Adaptaciones a RAT (rama local `crw-earthdata-imerg`)

Cambios hechos en el clon local; la GPL exige conservar y documentar las modificaciones.
Copia de cada cambio en [`operacion/rat_parches/`](operacion/rat_parches/) (aplicar con
`git am` sobre RAT v3.0.19, commit b697f31).

| Commit | Cambio | Por qué |
|---|---|---|
| fc2f130 | IMERG desde NASA GES DISC con cuenta Earthdata (`source = earthdata` en `[imerg]`), convertido al mismo GeoTIFF global 0,1° en décimas de mm que usa PPS | El usuario no tiene cuenta PPS; evitar otra cuenta |
| b1eaee5 | Una sola sesión Earthdata, reintentos y caché local (`IMERG_NC_CACHE`) | No saturar el servidor ni repetir descargas |
| f8578be | `quotechar='"'` en `run_vic.py` | pandas 3 rechaza `quotechar=""`; sin esto falla la entrada del ruteo |
| 230e660 | Recorte OPeNDAP por `IMERG_BBOX` (36 KB/día en vez de 28 MB) | Hace viable reconstruir años de historia; valores idénticos verificados |
| c81beef | Probar versiones V07B, V07C y V07D | GES DISC publica V07C desde el 2026-03-03 |
| 4fdd113 | Viento: días faltantes con la media por día del año de los años completos | NOAA terminó NCEP/NCAR Reanalysis 1 el 2026-03-17 (aviso PSL); RAT fallaba en el paso 1 |

- Ejemplo oficial (Gunnison) tras los cambios: genera todas las salidas; aportes coinciden
  100 % con la referencia; área, evaporación y salidas difieren (p. ej. 3 frente a 9 fechas
  de área en Blue Mesa), atribuido a cambios en las imágenes disponibles (no verificado).
- **Incidente:** al descomprimir los datos globales de RAT (parámetros VIC de todos los
  continentes; Eurasia sola 57 GB) el disco virtual de WSL, que está en C:, llenó la unidad
  y WSL se detuvo. Se conservó solo Sudamérica (`samerica_params.nc`, 11,5 GB). El archivo
  `.vhdx` quedó en 86,5 GB aunque use ~30 GB; se puede compactar si hace falta espacio.
- **Problema de red:** GES DISC rechazó conexiones IPv4 desde WSL tras ráfagas de
  descargas paralelas (dos veces, menos de una hora cada vez). Por IPv6 desde Windows sí
  responde. **Decisión:** la lluvia se descarga desde Windows, secuencialmente, a una caché
  en `E:\Documentos\Code\RAT\rat_cache\imerg_sub`, que RAT lee.

## 2026-12-28 — Configuración del piloto Alto Magdalena

- Cuenca: unión de subcuencas HydroBASINS nivel 12 aguas arriba de la presa de Betania
  (punto GRanD 2,704357 N, −75,432429), 13 254 km² (UP_AREA HydroBASINS 13 314 km²).
  **Por qué:** la cuenca del Magdalena de RAT (260 000 km²) es innecesariamente grande; la
  cuenca hasta Betania contiene los dos embalses y permite estudiar la cascada.
- Embalses en GRanD v1.3: El Quimbo (ID 6929, 2015) y Betania (ID 1982, 1984), con polígono.
- Periodo de la primera corrida: 2022-01-01 a 2026-12-25, con *spin-up* de VIC de 800 días
  (desde 2019-10) y 90 días adicionales de meteorología. **Por qué:** cubre la sequía de
  El Niño 2023–24 en horas en vez de días; se ampliará luego a 2016.
- Pasos de RAT: 1–10, 12–14. Se omite el 11 (altimetría Jason-3; no hay cuenta AVISO).
- Pronóstico desactivado (ruta de CHIRPS-GEFS rota).

## 2026-12-28 — Primera revisión de la hidrología (VIC sin calibrar)

- **Error de ubicación encontrado:** RAT ubica cada presa en la celda (1/16°) que contiene su
  coordenada, sin ajustar al río. La celda de El Quimbo drenaba 11 754 km² (incluía el río
  Páez); HydroBASINS da 6 666 km². Se movió la estación una celda aguas arriba
  (−75,59375; 2,40625), que drena 6 725 km² (+1 %). Betania estaba bien (13 253 frente a
  13 314 km²). Archivo: `ro/pars/basin_station_latlon.csv` de la cuenca.
- Aportes 2022–2026 frente a XM (después de la corrección):

  | Serie | Media sim. | Media XM | PBIAS | r mensual | NSE mensual |
  |---|---|---|---|---|---|
  | El Quimbo | 247 m³/s | 246 m³/s | +0,6 % | 0,35 | −1,25 |
  | Betania intermedia (sim. Betania − sim. Quimbo vs. XM «BETANIA CP») | 200 | 175 | +14 % | 0,34 | −1,94 |

- **Hallazgo:** el volumen anual es correcto, pero la estacionalidad no: el pico observado
  es junio–julio (El Quimbo 413 y 385 m³/s) y el simulado marzo–abril, casi sin agua en
  agosto–septiembre. Causas probables: IMERG subestima la lluvia orográfica que alimenta el
  pico de mitad de año del Alto Magdalena, y los parámetros VIC globales sin calibrar tienen
  poco almacenamiento subterráneo. **Decisión:** publicar con la advertencia explícita;
  la calibración es la siguiente fase.
- Nota: «BETANIA CP» de XM es el aporte de la cuenca propia (sin El Quimbo); por eso se
  compara con la diferencia de las dos simulaciones, no con el total en Betania.

## 2026-12-28 — Decisión de operación diaria

- RAT completo no cabe en GitHub Actions (VIC, ~15 GB de datos, estado entre corridas).
  **Decisión del usuario:** correrlo en su PC con una tarea programada; GitHub Actions solo
  publica. Un servidor en la nube queda para después de validar el piloto.
- Cadena: `operacion/diario.ps1` → lluvia (Windows, IPv6) → `operacion/diario_rat.sh`
  (`rat run -o 4`, desde el estado de la corrida anterior) → `pipeline/rat_export.py` →
  commit y push de `data/rat/` → GitHub Actions publica.
- Latencia de 4 días: IMERG Late ya está disponible y RAT no necesita pronósticos GFS.

## 2026-12-29 — Documentación, correcciones y trabajo nocturno

- A pedido del usuario: bitácora con métodos y criterios (sección «Métodos y criterios»,
  verificada contra el código de RAT) y `CONTEXTO.md` para retomar si el equipo se apaga.
- **Correcciones a la evaluación inicial** (también hechas en el documento de evaluación):
  1. La AEC se extrapola con un polinomio restringido de grado 2 o 1, no con una ley de
     potencia.
  2. En RAT 3.0.19 la salida es O = I − ΔS: la evaporación está comentada en el código, así
     que la salida estimada incluye la evaporación.
- Los cambios a RAT se exportaron como parches a `operacion/rat_parches/` y se firmaron con
  el correo privado de GitHub (por eso cambiaron sus identificadores).
- Sección satelital de la página preparada (`site/index.html`, `site/build_site.py`,
  `pipeline/rat_export.py`); se muestra solo cuando existe `data/rat/<id>.csv`.
- Trabajo nocturno lanzado: término de la corrida histórica (área de El Quimbo), descarga
  de IMERG 2013-07 a 2019-07 para ampliar a 2016, y un proceso que evita que el PC se
  suspenda durante 10 horas (sin cambiar la configuración de energía).

## 2026-12-29 — Corrida histórica completa, corrección de curvas y publicación

- La corrida 2022-01-01 a 2026-12-25 terminó (3 h 47 min, la mayor parte en Earth Engine).
  Pasos 10, 12, 13 y 14 sin errores.
- **Error encontrado en las curvas área-elevación** (ver M6): El Quimbo recortada por un
  falso espejo de agua y Betania sin extrapolar por faltar la ubicación de presa en la
  configuración. Se corrigieron (curva SRTM completa para El Quimbo; columnas de GRanD
  para la presa) y se repitieron los pasos 12–14 (4 min). Respaldo de las curvas
  originales en WSL `~/crw/respaldo_aec_20261229/`.
- **Diagnóstico de la serie de área** (ver M8): el radar Sentinel-1 solo sigue el volumen
  de XM mucho mejor que la fusión TMS-OS. Resultado de RAT tal cual (TMS-OS) frente a XM,
  El Quimbo: ΔS entre fechas r = 0,00, NSE −10,8; salidas NSE −20, KGE −2,4. Con radar +
  curva + desplazamiento: volumen útil en validación 2025–2026 NSE 0,81, KGE 0,77,
  r 0,95, RMSE 165 Mm³ (≈ 7 % de la capacidad útil), PBIAS −5,7 %; en ajuste 2022–2024
  NSE 0,55, KGE 0,78.
- Exportación (`pipeline/rat_export.py`): se quitan fechas anteriores a 2022-01-01 (spin-up
  de VIC: el primer día daba 0,27 m³/s) y fechas repetidas (RAT repitió 2022-03-14 en el
  área; se conserva la última, igual que TMS-OS).
- Página: sección satelital con área (radar y TMS-OS), volumen útil satelital frente a
  XM con el periodo de ajuste sombreado, aportes VIC frente a XM y tabla de métricas.
- Se guardaron en el repositorio la configuración de RAT (sin la ruta de credenciales),
  la curva de El Quimbo y la estación de ruteo corregida (`operacion/config/`,
  `operacion/aec/`).

## 2026-12-29 — Diagnóstico de la estacionalidad de los aportes

Pregunta: ¿el pico simulado en marzo–abril (observado en junio–julio) viene de la lluvia o
del modelo? Lluvia mensual media 2022-01 a 2025-08 sobre la subcuenca de El Quimbo
(HydroBASINS nivel 12 aguas arriba de la presa, 55 unidades, 6 665 km²), en Earth Engine:

| Mes | CHIRPS | IMERG (Final, mensual) | ERA5-Land | Aporte XM (m³/s) | Aporte VIC (m³/s) |
|---|---|---|---|---|---|
| Ene | 103 | 134 | 155 | 144 | 176 |
| Feb | 129 | 180 | 218 | 174 | 121 |
| Mar | 205 | 255 | 372 | 262 | 529 |
| Abr | 172 | 246 | 329 | 225 | 391 |
| May | 152 | 237 | 299 | 279 | 325 |
| Jun | 171 | 228 | 278 | 438 | 350 |
| Jul | 139 | 183 | 239 | 389 | 229 |
| Ago | 100 | 143 | 168 | 260 | 98 |
| Sep | 84 | 126 | 152 | 191 | 95 |
| Oct | 199 | 181 | 227 | 213 | 206 |
| Nov | 175 | 184 | 262 | 199 | 306 |
| Dic | 130 | 160 | 204 | 164 | 115 |
| Año (mm) | 1 613 | 2 095 | 2 692 | 1 161 mm de escorrentía | |

- Las tres fuentes de lluvia ponen el máximo en marzo–mayo; ninguna reproduce un pico en
  junio–julio. **Cambiar de fuente de lluvia no corrige la estacionalidad.**
- Correlación de la lluvia IMERG mensual adelantada k meses con el aporte:
  VIC 0,80 (k=0), 0,35 (1), 0,04 (2), −0,04 (3): responde en el mismo mes, sin
  almacenamiento lento. XM 0,49 (0), 0,34 (1), 0,44 (2), 0,48 (3): además de la respuesta
  rápida hay una componente lenta de unos 3 meses (ERA5-Land, 0,53 a 3 meses).
- La escorrentía observada (1 161 mm/año) es 55 % de la lluvia IMERG; VIC acierta ese
  volumen (PBIAS +0,6 %).
- **Conclusión y criterio para la calibración:** el error es de dinámica, no de volumen.
  Calibrar primero los parámetros de flujo base y de la capa profunda de VIC (Ds, Dsmax,
  Ws, profundidad de la tercera capa) y el exponente de infiltración b, con una función
  objetivo que premie la estacionalidad (KGE mensual) además del volumen. Hipótesis
  alternativa por verificar con pluviómetros del IDEAM: las fuentes satelitales
  subestiman la lluvia orográfica de junio–julio en la vertiente oriental (influencia
  amazónica).
- Scripts en `analisis/` (`lluvia_quimbo.py`, `desfase.py`); datos de lluvia en WSL `~/crw/lluvia_mensual_quimbo.csv`.

## 2026-12-29 — Primera corrida operativa y su corrección

- Prueba manual de `operacion/diario.ps1`, igual que la tarea programada:
  1. Primer intento: RAT no corrió porque no había días nuevos (fin anterior 2026-12-25 =
     hoy − 4). El script lo reportaba como éxito. Se corrigió: ahora distingue «sin días
     nuevos» (salida 0, mensaje) de un error de RAT (`ERROR:run_rat` o «Error Executing
     Step», salida 1).
  2. **Latencia de 4 a 3 días**, la de la documentación de RAT: con 3 días IMERG Late
     ya está publicado y RAT no usa pronóstico GFS (`gfs_days = 0`).
  3. Segunda corrida: pasos 1–14 sin errores en 5 min 30 s, commit y push automáticos.
     **Pero** la configuración tenía `spin_up: true` (de la corrida histórica), así que
     RAT reinició VIC y el ruteo 800 días antes (2024-10-16), en frío, y la exportación
     reemplazó 192 días de aportes (2024-10-16 a 2024-12-31; desde 2025 los valores
     coincidían). Se revirtió ese commit.
- **Correcciones permanentes:**
  - `spin_up: false` en la configuración operativa: RAT continúa desde los estados de VIC
    y del ruteo guardados al final de la corrida anterior
    (`vic/vic_init_states/state_.AAAAMMDD_00000.nc`, `ro/rout_state_file/`). La copia
    en `operacion/config/` conserva `spin_up: true` porque es la de la corrida histórica.
  - La exportación diaria solo escribe fechas desde el inicio de la corrida (el `start` que
    RAT reescribe en la configuración), y combina con el histórico guardado.
- RAT conserva el histórico del radar: cada corrida agrega los compuestos nuevos de 12 días
  al archivo `_12d_sar.csv`.

## 2026-12-29 — Ampliación del periodo a 2016

- Lluvia IMERG Late diaria 2013-07-20 a 2019-07-19 descargada desde Windows por IPv6 (2 191
  días, sin faltantes). La caché cubre 2013-07-20 a 2026-12-27 sin huecos.
- Corrida histórica 2016-01-01 a 2021-12-31 en una carpeta aparte (`~/crw_hist`), para no
  tocar los estados ni la configuración de la operación diaria. Con spin-up (VIC desde
  2013-10). Misma configuración, misma estación corregida y misma curva de El Quimbo.
- **Criterio de empalme:** termina el 2021-12-31, el día antes de que empiece la corrida
  2022–2026, para no tener fechas duplicadas; la exportación solo agrega 2016–2021.
  Sentinel-1 existe desde octubre de 2014; en esta corrida el primer compuesto útil es
  del 2016-06-11.
- Resultado: 4 h 6 min (40 min hidrología, 3 h 25 min Earth Engine), pasos 1–14 sin
  errores. El Quimbo usó la curva completa (sin recorte); Betania se extrapoló con fondo en
  497 m (502 m en la corrida 2022–2026: el percentil de MERIT varía un poco entre
  ejecuciones de Earth Engine).
- Empalme: `rat_export.py` ahora acepta una fecha final; RAT extrapola el área TMS-OS hasta
  2022-01-13 y sin el límite esas fechas habrían reemplazado las de la corrida 2022–2026.
  Verificado: el diff solo agregó filas 2016–2021.
- **Filtro de atípicos del radar** (nuevo, en `rat_export.py`): se descartan compuestos con
  |z| > 3 sobre la serie de área, la misma regla que RAT aplica al radar antes de fusionarlo
  (`SAR_ZSCORE_LIM` en `core/sarea/TMS.py`). Quitó 3 compuestos absurdos de El Quimbo
  (2023-04-14: 11,6 km²; 2024-03-27: 2,7 km²; 2024-07-25: 9,2 km², con un embalse que
  nunca bajó de ~40 km²) y 4 de Betania. Se probó también una mediana móvil de 5 compuestos
  con tolerancia de 20 %: mismo resultado, se prefirió la regla de RAT por no introducir un
  umbral nuevo.
- Métricas de El Quimbo 2016–2026 (frente a XM):

  | Variable | Periodo | n | NSE | KGE | PBIAS | r | RMSE |
  |---|---|---|---|---|---|---|---|
  | Volumen útil satelital | validación 2025–2026 | 61 | 0,86 | 0,78 | −2,7 % | 0,95 | 140 Mm³ |
  | Volumen útil satelital | ajuste 2016–2024 | 249 | 0,92 | 0,79 | −0,9 % | 0,98 | 112 Mm³ |
  | Aportes VIC | diario | 4 006 | −1,37 | 0,12 | −10,5 % | 0,22 | 242 m³/s |
  | Aportes VIC | mensual | 132 | −1,13 | 0,21 | −10,4 % | 0,41 | 150 m³/s |
  | Salidas RAT | entre fechas TMS-OS | 1 068 | −17,8 | −2,25 | +82 % | 0,01 | 574 m³/s |

  Desplazamiento c = −438,8 Mm³ (antes −490,7 con 2022–2024). RMSE de validación ≈ 6 %
  de la capacidad útil (2 288–2 360 Mm³).
- VIC subestima el volumen de 2016–2021 (2016: 139 frente a 229 m³/s; 2018: 137 frente a
  227) y cae casi a cero en estiaje (enero de 2016, El Niño fuerte: 7 frente a 63 m³/s):
  mismo defecto de falta de flujo base del diagnóstico de estacionalidad.

---

## 2026-12-29 — Proyección de volumen a 90 días (El Quimbo)

**Motivo.** El usuario señaló que la página no proyectaba el agua a partir de lo observado
por satélite, que es parte del objetivo.

**Hecho.**
- Verificada la primera corrida programada (06:00): terminó sin errores con «Sin días
  nuevos», lo esperado.
- README y recuadro «About» del repositorio con el enlace a la página.
- Evaluación de tres métodos (persistencia, análogos de ΔV, balance con salida constante);
  se eligió análogos de ΔV con banda calibrada por errores. Detalle, fórmulas y tabla de
  evaluación en M10.
- Nueva gráfica en la página: XM, volumen de radar, mediana proyectada y banda P10–P90
  hasta 90 días después de la última fecha de radar, con la tabla de evaluación.
- Primera proyección (inicio 2026-12-17, 1.843 Mm³): mediana 1.356 Mm³ al 2027-03-17
  (59 % de la capacidad útil), banda 916–1.773 Mm³. El descenso refleja la temporada
  seca de enero–marzo en los años 2016–2025.
- Se actualiza sola: se recalcula en cada publicación diaria con la última fecha de radar.

## 2026-12-29 — Ajuste de la proyección por El Niño / La Niña

**Motivo.** Pedido del usuario, siguiente mejora propuesta para la proyección.

**Hecho.**
- `pipeline/oni_update.py` descarga el ONI de NOAA CPC (público, sin credenciales) a
  `data/indices/oni.csv`; GitHub Actions lo actualiza a diario y lo guarda con los datos
  de XM. Si NOAA no responde, se usa la copia guardada.
- Evaluadas 7 variantes de ponderación (tabla en M10); elegido núcleo gaussiano σ = 1,0.
- Banda ensanchada para eventos fuertes (escala por razón de RMSE; criterios en M10).
- Página: línea de la mediana sin ajuste, ONI vigente, años que más pesan, n efectivo,
  advertencia de extrapolación y tabla separada para eventos fuertes.

**Resultado (inicio 2026-12-17, 1.843 Mm³ por radar).** ONI SON 2026 = +2,73, El Niño
muy fuerte. Mediana al 2027-03-17: 1.021 Mm³ (45 % de la capacidad útil), banda
431–1.630 Mm³; sin ponderar sería 1.356 Mm³ (59 %). La diferencia viene sobre todo del
descenso de 2023-24, el El Niño más parecido del registro.

**Observación.** El volumen de radar del 17 de diciembre (1.843 Mm³) quedó ~90 Mm³ por
encima de XM; por eso la mediana arranca alta frente a lo que XM reporta después. Está
dentro del error del satélite (RMSE de validación 140 Mm³) y la banda lo incluye.

## 2026-12-29 — Calibración de VIC y paso a producción

**Motivo.** Pedido del usuario: calibrar el modelo hidrológico, que es la mayor debilidad
(aportes con KGE diario 0,17 en 2016–2021).

**Hecho.**
- `calibracion/vic_calib.py` reproduce VIC + ruteo de RAT solo para la subcuenca de El
  Quimbo; verificado contra la salida de RAT (diferencia máxima 0,005 m³/s).
- Hallazgo: la red de ruteo de RAT drena 5.732 km² a El Quimbo frente a 6.665 km² reales
  (−14 %); explica parte del sesgo −20 % de los aportes. Se corrige con la razón de áreas.
- Calibración DDS de 6 parámetros de suelo (M11) lanzada como proceso independiente de
  Windows (`wsl.exe` oculto) para que no dependa de la sesión; el PC se mantiene despierto
  mientras corre (`rat_cache/despierto_calib.ps1`).
- DDS terminó a las ~21:15 (150 corridas). Mejor: corrida 142, J 0,894 → 0,527.
- Validación 2022–2026 (no usada en la calibración): KGE mensual −0,02 → 0,51, diario
  −0,08 → 0,31; estiaje corregido (mínimo mensual 93 m³/s frente a 88 de XM; original 20).
  El pico sigue 1–2 meses adelantado y el sesgo (+16 %) no cambia. Detalle en M11.
- La validación falló una vez porque las forzantes operativas empiezan el 2019-10-24 y no
  el 23 (VIC: «Index exceeds dimension bound»); se corrigió la fecha.
- Paso a producción (M11): suelo calibrado en las 271 celdas, `vic_global_data: false`,
  re-corrida 2019-10-24 → 2026-12-26 (pasos 5–8), pasos 12–14, histórica 2016–2021 y
  exportación con factor de área (El Quimbo 1,1628; Betania 1,0965), con
  `calibracion/recalib_produccion.sh`, ~11 min en total, sin errores. Respaldo previo en
  `~/crw_respaldo_precalib_20261229`.
- Verificación: el aporte exportado de El Quimbo 2022–2026 coincide con la corrida de
  validación × 1,1628 (diferencia máxima 0,00 m³/s); se regeneraron
  `state_.20261226_00000.nc` y `ro_init_state_file_2026-12-26.nc`, de los que parte la
  corrida diaria del 2026-12-30.
- Prueba independiente en Betania (cuenca propia = Betania − El Quimbo, nunca usada en la
  calibración): KGE mensual −0,29 → 0,46 (2016–2021) y −0,01 → 0,45 (2022–2026). Respalda
  la regionalización.
- Página: métricas de aportes separadas en calibración (≤ 2021) y validación (≥ 2022);
  en Betania se rotulan «parámetros de El Quimbo» y los periodos sin «calibración».
- Hallazgo sobre las salidas de RAT (no corregido): `calc_outflow` suma el aporte de
  ambos extremos de la ventana entre fechas con ΔS (n + 1 días) y lo divide por n días.
  Con ventanas de 1–5 días (mediana 3) eso infla la salida ~30 % en El Quimbo; además los
  negativos se ponen en 0. Salida media 2022–2026: 510 m³/s frente a 287 de aporte
  simulado (PBIAS +96 % contra XM). Queda en pendientes.

## Pendientes

- Verificar la primera corrida automática con un día nuevo (2026-12-30).
- Proyección: usar el pronóstico oficial de ENSO (IRI/CPC); probar inicio con XM para los demás embalses.
- VIC: explicar el sesgo de aportes (−9 % en 2016–2021, +16 % en 2022–2026) y el pico
  adelantado; comparar lluvia satelital con pluviómetros del IDEAM; vigilar el KGE mensual
  móvil (criterio de reversión en M11).
- Salidas de RAT: corregir la ventana n + 1 de `calc_outflow` (proponerlo a RAT) o
  calcular las salidas con el ΔS del radar; hoy están infladas (PBIAS +96 %).
- Reemplazar el viento climatológico por una fuente real (ERA5 o GFS).
- Corregir la ruta de CHIRPS-GEFS para el pronóstico.
- Ampliar el piloto a los demás embalses.
- Curvas área-elevación-volumen oficiales (pedir a Enel) para validar la AEC del DEM y
  reemplazar el desplazamiento empírico c.
- Calcular salidas con el ΔS del radar (mensual) en lugar del de TMS-OS.
- Proponer a RAT (upstream): corrección del falso espejo de agua y uso de la serie de
  radar cuando la óptica es escasa.

## 2026-12-29 (noche) — Pausa

- **Qué:** el usuario pidió guardar todo el contexto y seguir después.
- **Estado:** VIC calibrado en producción (M11) y publicado; proyección a 90 días con
  ponderación ENSO (M10) publicada; operación diaria activa (06:00 en el PC, 08:00 en
  GitHub Actions). Ningún proceso propio queda corriendo.
- **Pendiente inmediato:** verificar la corrida del 2026-12-30 06:00, primera con suelo
  calibrado, y aplicar el criterio de reversión de M11 si hiciera falta.
- **Dónde retomar:** `CONTEXTO.md`, secciones 5 (punto de pausa) y 6 (pasos siguientes).
