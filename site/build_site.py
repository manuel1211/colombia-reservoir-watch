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

from proyeccion import Oni, proyeccion

RAIZ = Path(__file__).resolve().parents[1]
XM = RAIZ / "data" / "xm"
RAT = RAIZ / "data" / "rat"
ONI_CSV = RAIZ / "data" / "indices" / "oni.csv"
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


# Volumen satelital: el volumen de la curva área-elevación se lleva al volumen útil de XM
# con un desplazamiento constante (la mediana de V_xm − V_curva) estimado solo hasta esta
# fecha; las métricas que se publican son las del periodo posterior (validación).
CALIBRACION_HASTA = pd.Timestamp("2024-12-31")
VIC_CALIBRADO_HASTA = pd.Timestamp("2021-12-31")  # fin del periodo de calibración de VIC (M11)


def leer_rat(id_: str) -> pd.DataFrame | None:
    ruta = RAT / f"{id_}.csv"
    if not ruta.exists():
        return None
    return pd.read_csv(ruta, parse_dates=["fecha"]).set_index("fecha").sort_index()


def fila(variable: str, periodo: str, unidad: str, m: dict | None) -> dict:
    return {"variable": variable, "periodo": periodo, "unidad": unidad, "m": m}


def bloque_satelital(e: dict, df: pd.DataFrame) -> dict | None:
    """Series satelitales y de modelación de RAT, y su comparación con XM."""
    rat = leer_rat(e["id"])
    if rat is None:
        return None
    filas = []
    out = {"inicio": rat.index.min().strftime("%Y-%m-%d"), "fin": rat.index.max().strftime("%Y-%m-%d")}

    # Área: radar Sentinel-1 solo y fusión TMS-OS de RAT.
    sar = rat.dropna(subset=["area_sar_km2"]) if "area_sar_km2" in rat else rat.iloc[0:0]
    tms = rat.dropna(subset=["area_km2"])
    out["fechas_sar"] = list(sar.index.strftime("%Y-%m-%d"))
    out["area_sar_km2"] = redondear(sar.get("area_sar_km2", pd.Series(dtype=float)), 2)
    out["fechas_tmsos"] = list(tms.index.strftime("%Y-%m-%d"))
    out["area_tmsos_km2"] = redondear(tms["area_km2"], 2)

    # Volumen útil estimado con el área de radar.
    out["vol_sat_mm3"] = None
    out["proyeccion"] = None
    if e.get("volumen_satelital") and len(sar):
        v_xm = df["volumen_util_mm3"].reindex(sar.index)
        dif = (v_xm - sar["vol_curva_mm3"]).dropna()
        cal = dif[dif.index <= CALIBRACION_HASTA]
        if len(cal) >= 10:
            desplazamiento = float(cal.median())
            v_sat = sar["vol_curva_mm3"] + desplazamiento
            out["vol_sat_mm3"] = redondear(v_sat, 1)
            out["desplazamiento_mm3"] = round(desplazamiento, 1)
            out["calibracion_hasta"] = CALIBRACION_HASTA.strftime("%Y-%m-%d")
            val = v_sat.index > CALIBRACION_HASTA
            filas.append(fila("Volumen útil satelital", f"validación (desde {CALIBRACION_HASTA.year + 1})", "Mm³", metricas(v_xm[val], v_sat[val])))
            filas.append(fila("Volumen útil satelital", f"ajuste (hasta {CALIBRACION_HASTA.year})", "Mm³", metricas(v_xm[~val], v_sat[~val])))
            if e.get("proyeccion_analogos_desde"):
                oni = Oni(pd.read_csv(ONI_CSV) if ONI_CSV.exists() else None)
                out["proyeccion"] = proyeccion(df["volumen_util_mm3"], df["capacidad_util_mm3"], v_sat, int(e["proyeccion_analogos_desde"]), oni)

    # Aportes simulados. Si XM reporta solo la cuenca propia, se resta el aporte simulado
    # del embalse de aguas arriba (p. ej., Betania CP = Betania − El Quimbo).
    aporte = rat["aporte_m3s"]
    if e.get("rat_restar_aporte_de"):
        arriba = leer_rat(e["rat_restar_aporte_de"])
        if arriba is not None:
            aporte = aporte - arriba["aporte_m3s"].reindex(aporte.index)
    diario = aporte.reindex(df.index)
    out["aporte_rat_m3s"] = redondear(diario, 1)
    out["aporte_cuenca_propia"] = bool(e.get("rat_restar_aporte_de"))
    # VIC se calibró con los aportes de El Quimbo 2016–2021 (BITACORA.md, M11): las métricas
    # se separan en ese periodo y en el de validación, que no intervino en la calibración.
    # En los embalses sin "vic_calibrado" (Betania) los parámetros son los de El Quimbo, regionalizados.
    vic = "VIC calibrado" if e.get("vic_calibrado") else "VIC, parámetros de El Quimbo"
    mensual_xm, mensual_rat = df["aporte_m3s"].resample("MS").mean(), diario.resample("MS").mean()
    a = VIC_CALIBRADO_HASTA.year
    nombres = (f"validación (desde {a + 1})", f"calibración (hasta {a})") if e.get("vic_calibrado") else (f"desde {a + 1}", f"hasta {a}")
    for periodo, desde, hasta in ((nombres[0], VIC_CALIBRADO_HASTA + pd.Timedelta(days=1), None),
                                  (nombres[1], None, VIC_CALIBRADO_HASTA)):
        filas.append(fila(f"Aportes ({vic}), diario", periodo, "m³/s", metricas(df["aporte_m3s"].loc[desde:hasta], diario.loc[desde:hasta])))
        filas.append(fila(f"Aportes ({vic}), mensual", periodo, "m³/s", metricas(mensual_xm.loc[desde:hasta], mensual_rat.loc[desde:hasta])))
    # Salidas de RAT (aportes simulados − ΔS de TMS-OS, entre fechas satelitales).
    filas.append(fila("Salidas (RAT)", "entre fechas satelitales", "m³/s", metricas(df["salida_m3s"], rat["salida_m3s"].reindex(df.index))))
    out["metricas"] = filas
    out["nota"] = e.get("nota_satelital", "")
    return out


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
            "satelite": bloque_satelital(e, df),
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
