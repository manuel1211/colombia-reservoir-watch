# Colombia Reservoir Watch

**Ver la página: https://manuel1211.github.io/colombia-reservoir-watch/**

Página estática que muestra cada día el estado de embalses colombianos: volumen útil, comparación con lo normal para la fecha, aportes y salidas, con datos oficiales de XM. Para El Quimbo agrega estimaciones satelitales con el [Reservoir Assessment Tool (RAT)](https://github.com/UW-SASWE/RAT): área por radar Sentinel-1, volumen útil estimado y aportes del modelo VIC calibrado con los aportes de XM 2016–2021, comparados con XM. Métodos y decisiones: [BITACORA.md](BITACORA.md).

## Cómo funciona

1. `pipeline/xm_update.py` descarga de la API de XM (`pydataxm`) las series diarias a `data/xm/`. El histórico desde 2000 está guardado en el repositorio; cada día se piden solo los últimos 10 días y el flujo de GitHub Actions guarda los cambios con un commit.
2. `site/build_site.py` calcula porcentajes, salidas y percentiles por día del año y escribe `docs/`.
3. `.github/workflows/diario.yml` repite ambos pasos todos los días a las 08:00 de Colombia y publica `docs/` en GitHub Pages. No se guardan datos en el repositorio.

## Ejecutar en local

```bash
python -m venv .venv && .venv/Scripts/pip install -r requirements.txt   # en Linux: .venv/bin/pip
python pipeline/xm_update.py --desde 2000-01-01
python site/build_site.py
python -m http.server -d docs 8000
```

## Embalses

La lista y las equivalencias con los nombres de XM están en `config/embalses.json`. San Rafael no reporta a XM; la serie de aportes de Peñol-Guatapé está por confirmar.
