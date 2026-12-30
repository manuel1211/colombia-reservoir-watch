"""Copia las salidas finales de RAT al repositorio en un formato simple por embalse.

Lee <final_outputs>/<variable>/<Embalse>.csv de una corrida de RAT y escribe
data/rat/<id>.csv con columnas:
    fecha, area_km2, cota_m, dS_mm3, aporte_m3s, salida_m3s, evaporacion_mm

- area_km2: área inundada TMS-OS (Landsat, Sentinel-2 y Sentinel-1 en Earth Engine)
- cota_m: nivel inferido de la curva área-elevación de RAT (SRTM)
- dS_mm3: cambio de almacenamiento entre dos fechas con área (millones de m3)
- area_sar_km2: área de agua solo con radar Sentinel-1 (compuestos de 12 días, RAT)
- cota_sar_m, vol_curva_mm3: cota y volumen sobre el fondo de la curva área-elevación,
  calculados con el área de radar (volumen = integral de la curva por trapecios)
- aporte_m3s: caudal de entrada simulado con MetSim + VIC + ruteo (sin regulación aguas arriba),
  multiplicado por factor_area_aporte de config/embalses.json (área real / área de ruteo)
- salida_m3s: salida por balance de RAT (aporte - dS; RAT 3.0.19 no resta la evaporación)

Uso:
    python pipeline/rat_export.py <carpeta final_outputs> [desde AAAA-MM-DD] [hasta AAAA-MM-DD]
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import numpy as np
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


def serie_radar(final: Path, nombre_rat: str) -> list[pd.Series]:
    """Área Sentinel-1 de RAT, su cota en la curva área-elevación y el volumen de la curva.

    La fusión TMS-OS de RAT depende de imágenes ópticas, casi siempre nubladas en el Alto
    Magdalena; el radar solo sigue mucho mejor el volumen reportado a XM (ver BITACORA.md).
    """
    carpeta = final.parent / "gee" / "gee_sarea_tmsos" / "sar"
    sar_p = [p for p in carpeta.glob("*_12d_sar.csv") if clave(p.stem.removesuffix("_12d_sar")).endswith(clave(nombre_rat))]
    aec_p = [p for p in (final / "aec").glob("*.csv") if clave(p.stem).endswith(clave(nombre_rat))]
    if not sar_p or not aec_p:
        return []
    sar = pd.read_csv(sar_p[0], parse_dates=["time"])
    sar["time"] = sar["time"].dt.normalize()
    area = sar.groupby("time")["sarea"].mean()  # compuestos que caen el mismo día
    # Valores atípicos: la misma regla que RAT aplica al radar antes de fusionarlo
    # (core/sarea/TMS.py, SAR_ZSCORE_LIM = 3): se descartan áreas con |z| > 3.
    z = (area - area.mean()) / area.std()
    descartadas = int((z.abs() > 3).sum())
    if descartadas:
        print(f"{nombre_rat}: {descartadas} compuestos de radar descartados por |z| > 3")
    area = area[z.abs() <= 3]
    aec = pd.read_csv(aec_p[0], comment="#")
    # Curva estrictamente creciente en área: para áreas repetidas, la cota más baja.
    aec = aec.groupby("area", as_index=False)["elevation"].min().sort_values("area")
    h, a = aec["elevation"].to_numpy(float), aec["area"].to_numpy(float)
    vol = np.concatenate([[0.0], np.cumsum(np.diff(h) * (a[1:] + a[:-1]) / 2)])  # km2 x m = Mm3
    cota = np.interp(area.to_numpy(float), a, h)
    return [
        area.rename("area_sar_km2"),
        pd.Series(cota, area.index, name="cota_sar_m"),
        pd.Series(np.interp(cota, h, vol), area.index, name="vol_curva_mm3"),
    ]


def corregir_area(tabla: pd.DataFrame, f: float) -> pd.DataFrame:
    """Corrige el aporte por el área de drenaje que falta en la red de ruteo de RAT.

    La red de 1/16° lleva a cada estación menos área que la cuenca real (GRanD CATCH_SKM);
    f = área real / área de ruteo (BITACORA.md, M11). Supuesto: el área faltante rinde lo
    mismo por km². La salida de RAT es Σaporte[t0..t]/Δt − ΔS/Δt entre dos fechas con ΔS
    (core/run_postprocessing.py, calc_outflow, que suma ambos extremos); se le suma la
    misma parte (f − 1) del aporte. Si la fecha anterior con ΔS no está en la tabla, se usa
    el aporte del día.
    """
    if f == 1.0 or "aporte_m3s" not in tabla:
        return tabla
    tabla = tabla.copy()
    q = tabla["aporte_m3s"].copy()
    if "salida_m3s" in tabla and "dS_mm3" in tabla:
        fechas_ds = tabla.index[tabla["dS_mm3"].notna()]
        for t in tabla.index[tabla["salida_m3s"].notna()]:
            previas = fechas_ds[fechas_ds < t]
            if len(previas):
                t0 = previas[-1]
                extra = q.loc[t0:t].sum() / (t - t0).days
            else:
                extra = q.get(t, np.nan)
            tabla.loc[t, "salida_m3s"] += (f - 1) * extra
    tabla["aporte_m3s"] = q * f
    return tabla


def main() -> int:
    if len(sys.argv) not in (2, 3, 4):
        print(__doc__)
        return 2
    final = Path(sys.argv[1])
    # Las fechas anteriores al inicio del análisis son el calentamiento (spin-up) de VIC: el
    # suelo arranca seco y los caudales no son fiables. No se exportan.
    desde = pd.Timestamp(sys.argv[2]) if len(sys.argv) >= 3 else None
    # Fin opcional: para empalmar una corrida histórica sin pisar la corrida siguiente (RAT
    # extrapola el área TMS-OS unos días después de la fecha final).
    hasta = pd.Timestamp(sys.argv[3]) if len(sys.argv) == 4 else None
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
            df = pd.read_csv(candidatos[0], parse_dates=["date"]).set_index("date").sort_index()
            # RAT a veces repite una fecha cuando dos sensores coinciden; se conserva el último
            # registro, igual que hace TMS-OS al fusionar (keep="last").
            repetidas = int(df.index.duplicated().sum())
            if repetidas:
                print(f"{e['id']}: {carpeta} tenía {repetidas} fechas repetidas; se conserva la última")
                df = df[~df.index.duplicated(keep="last")]
            columnas.append((df[col] * factor).rename(nueva))
        columnas += serie_radar(final, nombre_rat)
        if not columnas:
            continue
        tabla = pd.concat(columnas, axis=1, sort=True)
        tabla = corregir_area(tabla, float(e.get("factor_area_aporte", 1.0)))
        tabla = tabla.loc[desde:hasta]
        tabla.index.name = "fecha"
        tabla = tabla.round({"area_km2": 3, "cota_m": 2, "dS_mm3": 3, "aporte_m3s": 2, "salida_m3s": 2, "evaporacion_mm": 3,
                             "area_sar_km2": 3, "cota_sar_m": 2, "vol_curva_mm3": 1})
        # RAT reescribe sus salidas finales en cada corrida; en modo operativo solo cubren los
        # últimos días. Se combinan con lo ya exportado: el dato nuevo manda en las fechas
        # repetidas y el histórico se conserva.
        destino = SALIDA / f"{e['id']}.csv"
        if destino.exists():
            previo = pd.read_csv(destino, parse_dates=["fecha"]).set_index("fecha")
            tabla = tabla.combine_first(previo)[list(dict.fromkeys(list(tabla.columns) + list(previo.columns)))]
        tabla.to_csv(destino, date_format="%Y-%m-%d")
        print(f"{e['id']}: {len(tabla)} fechas, {tabla.index.min():%Y-%m-%d} a {tabla.index.max():%Y-%m-%d}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
