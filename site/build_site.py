"""Genera los datos del sitio estático (docs/) a partir de data/xm/*.csv.

Salidas:
    docs/data/resumen.json      estado del último día por embalse
    docs/data/<id>.json         series diarias para las gráficas
    docs/data/<id>.csv          descarga de las mismas series
    docs/index.html             copia de site/index.html
"""
from __future__ import annotations

import json
import shutil
from pathlib import Path

import numpy as np
import pandas as pd

RAIZ = Path(__file__).resolve().parents[1]
XM = RAIZ / "data" / "xm"
RAT = RAIZ / "data" / "rat"
DOCS = RAIZ / "docs"
SALIDA = DOCS / "data"
MIN_ANIOS_CLIMATOLOGIA = 5


def leer(metrica: str) -> pd.DataFrame:
    ruta = XM / f"{metrica}.csv"
    if not ruta.exists():
        return pd.DataFrame(columns=["fecha", "nombre", "valor"])
    return pd.read_csv(ruta, parse_dates=["fecha"])


def serie(df: pd.DataFrame, nombre: str) -> pd.Series:
    s = df[df["nombre"] == nombre].set_index("fecha")["valor"].sort_index()
    return s[~s.index.duplicated(keep="last")]


def redondear(s: pd.Series, n: int) -> list:
    return [None if pd.isna(v) else round(float(v), n) for v in s]


def climatologia(pct: pd.Series, anio_actual: int) -> dict | None:
    """Percentiles 10/50/90 del % de volumen útil por día del año, sin el año en curso."""
    hist = pct[pct.index.year < anio_actual].dropna()
    anios = sorted(set(hist.index.year))
    if len(anios) < MIN_ANIOS_CLIMATOLOGIA:
        return None
    clave = hist.index.strftime("%m-%d")
    g = hist.groupby(clave)
    q = pd.DataFrame({"p10": g.quantile(0.10), "p50": g.quantile(0.50), "p90": g.quantile(0.90)})
    q = q.drop(index="02-29", errors="ignore")
    return {
        "mmdd": list(q.index),
        "p10": redondear(q["p10"], 1),
        "p50": redondear(q["p50"], 1),
        "p90": redondear(q["p90"], 1),
        "anios": [anios[0], anios[-1]],
    }


def metricas(obs: pd.Series, sim: pd.Series) -> dict | None:
    """NSE, KGE (2009), PBIAS, RMSE y r entre observado (XM) y simulado (RAT), en fechas comunes."""
    d = pd.concat([obs.rename("o"), sim.rename("s")], axis=1).dropna()
    if len(d) < 10 or d["o"].std() == 0 or d["s"].std() == 0:
        return None
    o, s_ = d["o"], d["s"]
    r = float(np.corrcoef(o, s_)[0, 1])
    alfa, beta = float(s_.std() / o.std()), float(s_.mean() / o.mean())
    return {
        "n": int(len(d)),
        "nse": round(float(1 - ((s_ - o) ** 2).sum() / ((o - o.mean()) ** 2).sum()), 2),
        "kge": round(float(1 - np.sqrt((r - 1) ** 2 + (alfa - 1) ** 2 + (beta - 1) ** 2)), 2),
        "pbias": round(float(100 * (s_ - o).sum() / o.sum()), 1),
        "rmse": round(float(np.sqrt(((s_ - o) ** 2).mean())), 2),
        "r": round(r, 2),
    }


def bloque_satelital(id_: str, df: pd.DataFrame) -> dict | None:
    """Series de RAT y su comparación con XM para un embalse, si hay salidas de RAT."""
    ruta = RAT / f"{id_}.csv"
    if not ruta.exists():
        return None
    rat = pd.read_csv(ruta, parse_dates=["fecha"]).set_index("fecha").sort_index()
    obs = rat.dropna(subset=["area_km2"])
    # Almacenamiento: cambio entre fechas satelitales consecutivas, RAT (dS) frente a XM (diferencia de volumen útil).
    v_xm = df["volumen_util_mm3"].reindex(obs.index)
    ds_xm = v_xm.diff()
    ds_rat = obs["dS_mm3"]
    base = v_xm.dropna().index.min() if v_xm.notna().any() else None
    acum_rat = ds_rat.fillna(0).cumsum()
    if base is not None:
        acum_rat = acum_rat - acum_rat.loc[base]
    acum_xm = v_xm - (v_xm.loc[base] if base is not None else np.nan)
    diario = rat.reindex(df.index)
    return {
        "fechas": list(obs.index.strftime("%Y-%m-%d")),
        "area_km2": redondear(obs["area_km2"], 2),
        "cota_m": redondear(obs["cota_m"], 1),
        "dS_acum_rat_mm3": redondear(acum_rat, 1),
        "dV_acum_xm_mm3": redondear(acum_xm, 1),
        "aporte_rat_m3s": redondear(diario["aporte_m3s"], 1),
        "salida_rat_m3s": redondear(diario["salida_m3s"], 1),
        "inicio": rat.index.min().strftime("%Y-%m-%d"),
        "fin": rat.index.max().strftime("%Y-%m-%d"),
        "metricas": {
            "almacenamiento": metricas(ds_xm, ds_rat),
            "aporte": metricas(df["aporte_m3s"], diario["aporte_m3s"]),
            "salida": metricas(df["salida_m3s"], diario["salida_m3s"]),
        },
    }


def main() -> None:
    cfg = json.loads((RAIZ / "config" / "embalses.json").read_text(encoding="utf-8"))
    vol, cap = leer("VoluUtilDiarMasa"), leer("CapaUtilDiarMasa")
    turb, vert, desc = leer("VolTurbMasa"), leer("VertMasa"), leer("DescMasa")
    apor, media = leer("AporCaudal"), leer("AporCaudalMediHist")
    SALIDA.mkdir(parents=True, exist_ok=True)

    resumen = []
    for e in cfg["embalses"]:
        item = {k: e[k] for k in ("id", "nombre", "lat", "lon", "piloto")}
        item["con_datos"] = bool(e["embalse_xm"])
        if not e["embalse_xm"]:
            resumen.append(item)
            continue

        v = serie(vol, e["embalse_xm"]) / 1e6
        c = serie(cap, e["embalse_xm"]) / 1e6
        c = c.reindex(v.index).ffill().bfill()
        pct = v / c * 100
        idx = pd.date_range(v.index.min(), v.index.max(), freq="D")
        df = pd.DataFrame(index=idx)
        df["volumen_util_mm3"] = v
        df["capacidad_util_mm3"] = c
        df["volumen_util_pct"] = pct

        # Salidas: turbinado + vertimiento + descargas (m3/día -> m3/s).
        # XM no publica filas para días sin el componente: se toman como cero
        # desde la primera fecha en que el embalse reporta alguno.
        comps = pd.concat([serie(turb, e["embalse_xm"]), serie(vert, e["embalse_xm"]), serie(desc, e["embalse_xm"])], axis=1, sort=True)
        if not comps.dropna(how="all").empty:
            inicio = comps.dropna(how="all").index.min()
            sal = comps.reindex(idx).fillna(0).sum(axis=1) / 86400
            df["salida_m3s"] = sal.where(df.index >= inicio)
        else:
            df["salida_m3s"] = np.nan

        if e["rio_xm"]:
            df["aporte_m3s"] = serie(apor, e["rio_xm"])
            df["aporte_media_hist_m3s"] = serie(media, e["rio_xm"])
        else:
            df["aporte_m3s"] = np.nan
            df["aporte_media_hist_m3s"] = np.nan

        ultimo = df["volumen_util_pct"].last_valid_index()
        anio = ultimo.year
        clim = climatologia(df["volumen_util_pct"], anio)

        estado = None
        if clim:
            mmdd = ultimo.strftime("%m-%d")
            if mmdd in clim["mmdd"]:
                i = clim["mmdd"].index(mmdd)
                p = df.at[ultimo, "volumen_util_pct"]
                estado = "bajo" if p <= clim["p10"][i] else "alto" if p >= clim["p90"][i] else "normal"
                item["p50_hoy"] = clim["p50"][i]

        hace7 = ultimo - pd.Timedelta(days=7)
        item.update({
            "fecha": ultimo.strftime("%Y-%m-%d"),
            "volumen_util_mm3": round(float(df.at[ultimo, "volumen_util_mm3"]), 1),
            "capacidad_util_mm3": round(float(df.at[ultimo, "capacidad_util_mm3"]), 1),
            "volumen_util_pct": round(float(df.at[ultimo, "volumen_util_pct"]), 1),
            "cambio_7d_pp": None if hace7 not in df.index or pd.isna(df.at[hace7, "volumen_util_pct"])
            else round(float(df.at[ultimo, "volumen_util_pct"] - df.at[hace7, "volumen_util_pct"]), 1),
            "estado": estado,
            "inicio_serie": df.index.min().strftime("%Y-%m-%d"),
        })
        a7 = df["aporte_m3s"].loc[hace7:ultimo].mean()
        m7 = df["aporte_media_hist_m3s"].loc[hace7:ultimo].mean()
        item["aporte_7d_pct_media"] = None if pd.isna(a7) or pd.isna(m7) or m7 == 0 else round(float(a7 / m7 * 100))
        resumen.append(item)

        out = {
            "id": e["id"],
            "nombre": e["nombre"],
            "fechas": list(df.index.strftime("%Y-%m-%d")),
            "volumen_util_pct": redondear(df["volumen_util_pct"], 1),
            "volumen_util_mm3": redondear(df["volumen_util_mm3"], 1),
            "aporte_m3s": redondear(df["aporte_m3s"], 1),
            "aporte_media_hist_m3s": redondear(df["aporte_media_hist_m3s"], 1),
            "salida_m3s": redondear(df["salida_m3s"], 1),
            "climatologia": clim,
            "satelite": bloque_satelital(e["id"], df),
        }
        item["con_satelite"] = out["satelite"] is not None
        (SALIDA / f"{e['id']}.json").write_text(json.dumps(out, separators=(",", ":")), encoding="utf-8")
        df.round(3).to_csv(SALIDA / f"{e['id']}.csv", index_label="fecha")

    fechas = [r["fecha"] for r in resumen if r.get("fecha")]
    (SALIDA / "resumen.json").write_text(json.dumps({
        "actualizado": max(fechas) if fechas else None,
        "generado_utc": pd.Timestamp.now("UTC").strftime("%Y-%m-%d %H:%M"),
        "embalses": resumen,
    }, ensure_ascii=False, indent=1), encoding="utf-8")
    shutil.copy(RAIZ / "site" / "index.html", DOCS / "index.html")
    (DOCS / ".nojekyll").touch()
    print(f"Sitio generado: {len(resumen)} embalses, último dato {max(fechas) if fechas else '-'}")


if __name__ == "__main__":
    main()
