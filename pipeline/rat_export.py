"""Copia las salidas finales de RAT al repositorio en un formato simple por embalse.

Lee <final_outputs>/<variable>/<Embalse>.csv de una corrida de RAT y escribe
data/rat/<id>.csv con columnas:
    fecha, area_km2, cota_m, dS_mm3, aporte_m3s, salida_m3s, evaporacion_mm

- area_km2: área inundada TMS-OS (Landsat, Sentinel-2 y Sentinel-1 en Earth Engine)
- cota_m: nivel inferido de la curva área-elevación de RAT (SRTM)
- dS_mm3: cambio de almacenamiento entre dos fechas con área (millones de m3)
- aporte_m3s: caudal de entrada simulado con MetSim + VIC + ruteo (sin regulación aguas arriba)
- salida_m3s: salida por balance (aporte - evaporación - dS)

Uso:
    python pipeline/rat_export.py <carpeta final_outputs>
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import pandas as pd

RAIZ = Path(__file__).resolve().parents[1]
SALIDA = RAIZ / "data" / "rat"

VARIABLES = {
    "sarea_tmsos": ("area (km2)", "area_km2", 1.0),
    "elevation": ("wse (m)", "cota_m", 1.0),
    "dels": ("dS (m3)", "dS_mm3", 1e-6),
    "inflow": ("inflow (m3/d)", "aporte_m3s", 1 / 86400),
    "outflow": ("outflow (m3/d)", "salida_m3s", 1 / 86400),
    "evaporation": ("evaporation (mm)", "evaporacion_mm", 1.0),
}


def clave(texto: str) -> str:
    return re.sub(r"[^a-z0-9]", "", texto.lower())


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    final = Path(sys.argv[1])
    cfg = json.loads((RAIZ / "config" / "embalses.json").read_text(encoding="utf-8"))
    SALIDA.mkdir(parents=True, exist_ok=True)
    for e in cfg["embalses"]:
        nombre_rat = e.get("rat_nombre")
        if not nombre_rat:
            continue
        columnas = []
        for carpeta, (col, nueva, factor) in VARIABLES.items():
            candidatos = [p for p in (final / carpeta).glob("*.csv") if clave(p.stem).endswith(clave(nombre_rat))]
            if not candidatos:
                print(f"{e['id']}: falta {carpeta}")
                continue
            df = pd.read_csv(candidatos[0], parse_dates=["date"]).set_index("date")
            columnas.append((df[col] * factor).rename(nueva))
        if not columnas:
            continue
        tabla = pd.concat(columnas, axis=1, sort=True)
        tabla.index.name = "fecha"
        tabla = tabla.round({"area_km2": 3, "cota_m": 2, "dS_mm3": 3, "aporte_m3s": 2, "salida_m3s": 2, "evaporacion_mm": 3})
        tabla.to_csv(SALIDA / f"{e['id']}.csv", date_format="%Y-%m-%d")
        print(f"{e['id']}: {len(tabla)} fechas, {tabla.index.min():%Y-%m-%d} a {tabla.index.max():%Y-%m-%d}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
