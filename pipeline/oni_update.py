"""Descarga el Índice Oceánico El Niño (ONI) de NOAA CPC a data/indices/oni.csv.

ONI: anomalía de la temperatura superficial del mar en la región Niño 3.4, media móvil de
3 meses (ERSSTv5). ≥ +0,5 El Niño, ≤ −0,5 La Niña. Público, sin credenciales.
Si la descarga falla se conserva el archivo anterior (el sitio sigue funcionando).
"""
import io
import sys
from pathlib import Path

import urllib.request

import pandas as pd

URL = "https://www.cpc.ncep.noaa.gov/data/indices/oni.ascii.txt"
DESTINO = Path(__file__).resolve().parents[1] / "data" / "indices" / "oni.csv"
TEMPORADAS = ["DJF", "JFM", "FMA", "MAM", "AMJ", "MJJ", "JJA", "JAS", "ASO", "SON", "OND", "NDJ"]


def main() -> int:
    try:
        with urllib.request.urlopen(URL, timeout=60) as r:
            texto = r.read().decode("ascii")
        o = pd.read_csv(io.StringIO(texto), sep=r"\s+")
        assert list(o.columns) == ["SEAS", "YR", "TOTAL", "ANOM"] and len(o) > 800
    except Exception as exc:  # noqa: BLE001
        print(f"ONI no actualizado ({exc}); se conserva {DESTINO.name}")
        return 0
    # Mes final de cada temporada: DJF de YR termina en febrero de YR; NDJ de YR en enero de YR+1.
    idx = o.SEAS.map(TEMPORADAS.index)
    out = pd.DataFrame({
        "temporada": o.SEAS,
        "anio": o.YR,
        "anio_fin": o.YR + (o.SEAS == "NDJ").astype(int),
        "mes_fin": (idx + 2) % 12 + ((idx + 2) % 12 == 0) * 12,
        "oni": o.ANOM,
    })
    DESTINO.parent.mkdir(parents=True, exist_ok=True)
    out.to_csv(DESTINO, index=False)
    u = out.iloc[-1]
    print(f"ONI: {len(out)} temporadas, última {u.temporada} {u.anio} = {u.oni:+.2f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
