"""Proyección estadística del volumen útil a partir de la última observación satelital.

Método (criterios y evaluación en BITACORA.md, sección M10):
- Mediana: análogos de cambio de volumen. Para cada año histórico y de operación
  (desde `anio0`), se toma la trayectoria de XM V_y(a + k) − V_y(a), con `a` el mismo
  día del año que el inicio t0, y se suma al volumen satelital de t0. Se recorta a
  [0, capacidad útil] y se toma la mediana entre años. Incluye implícitamente la
  operación histórica del embalse: no es un pronóstico hidrológico.
- Banda P10–P90: cuantiles 10 y 90 de los errores de la mediana en una evaluación
  retrospectiva (inicios en las fechas de radar, observación = volumen XM), por
  horizonte. Así la banda incluye el error del satélite y del método.
- Evaluación: cada inicio excluye su propio año como análogo; la cobertura de la
  banda se calcula dejando fuera el año del inicio al estimar los cuantiles.
"""
import numpy as np
import pandas as pd

HORIZONTE = 90
HORIZONTES_TABLA = (15, 30, 60, 90)
MIN_ANALOGOS = 5
MIN_INICIOS = 30


def _mismo_dia(t0: pd.Timestamp, anio: int) -> pd.Timestamp:
    try:
        return t0.replace(year=anio)
    except ValueError:  # 29 de febrero
        return (t0 - pd.Timedelta(days=1)).replace(year=anio)


def trayectorias(V: pd.Series, t0: pd.Timestamp, anio0: int, excluir: set) -> tuple[np.ndarray, list]:
    """Cambios de volumen V_y(a+k) − V_y(a), k = 0..HORIZONTE, uno por año análogo."""
    filas, anios = [], []
    for y in range(anio0, V.index.max().year + 1):
        if y in excluir:
            continue
        a = _mismo_dia(t0, y)
        idx = pd.date_range(a, periods=HORIZONTE + 1, freq="D")
        if idx[-1] > V.index.max():
            continue
        tr = V.reindex(idx)
        if pd.isna(tr.iloc[0]) or tr.isna().mean() > 0.1:
            continue
        tr = tr.interpolate(limit_direction="both").to_numpy()
        filas.append(tr - tr[0])
        anios.append(y)
    return np.array(filas), anios


def mediana(v0: float, tr: np.ndarray, cap: float) -> np.ndarray:
    return np.median(np.clip(v0 + tr, 0, cap), axis=0)


def evaluar(V: pd.Series, CAP: pd.Series, v_sat: pd.Series, anio0: int, hasta: pd.Timestamp):
    """Errores obs − mediana por inicio y horizonte, con persistencia como referencia."""
    filas = []
    for t0, v0 in v_sat.items():
        if t0.year <= anio0 or t0 + pd.Timedelta(days=HORIZONTE) > hasta:
            continue
        tr, _ = trayectorias(V, t0, anio0, {t0.year})
        if len(tr) < MIN_ANALOGOS:
            continue
        obs = V.reindex(pd.date_range(t0, periods=HORIZONTE + 1, freq="D")).to_numpy()
        if np.isnan(obs).mean() > 0.1:
            continue
        cap = CAP.asof(t0)
        filas.append({"t0": t0, "anio": t0.year, "res": obs - mediana(v0, tr, cap), "res_pers": obs - v0})
    return filas


def proyeccion(V: pd.Series, CAP: pd.Series, v_sat: pd.Series, anio0: int) -> dict | None:
    v_sat = v_sat.dropna().sort_index()
    if v_sat.empty:
        return None
    hasta = V.last_valid_index()
    ev = evaluar(V, CAP, v_sat, anio0, hasta)
    if len(ev) < MIN_INICIOS:
        return None
    R = np.array([e["res"] for e in ev])          # inicios × (HORIZONTE+1)
    P = np.array([e["res_pers"] for e in ev])
    anios = np.array([e["anio"] for e in ev])
    q10, q90 = np.nanquantile(R, 0.1, axis=0), np.nanquantile(R, 0.9, axis=0)

    # Evaluación por horizonte (RMSE, habilidad frente a persistencia, cobertura fuera de muestra).
    tabla = []
    for h in HORIZONTES_TABLA:
        r, p = R[:, h], P[:, h]
        ok = ~np.isnan(r)
        dentro = []
        for i in np.where(ok)[0]:
            otros = r[ok & (anios != anios[i])]
            lo, hi = np.quantile(otros, [0.1, 0.9])
            dentro.append(lo <= r[i] <= hi)
        rmse, rmse_p = float(np.sqrt(np.mean(r[ok] ** 2))), float(np.sqrt(np.mean(p[ok] ** 2)))
        tabla.append({"h": h, "n": int(ok.sum()), "rmse": round(rmse), "rmse_persistencia": round(rmse_p),
                      "habilidad": round(1 - rmse / rmse_p, 2), "cobertura": round(float(np.mean(dentro)), 2)})

    # Proyección operativa desde la última fecha de radar.
    t0, v0 = v_sat.index[-1], float(v_sat.iloc[-1])
    tr, anios_an = trayectorias(V, t0, anio0, set())
    if len(tr) < MIN_ANALOGOS:
        return None
    cap = float(CAP.dropna().iloc[-1])
    med = mediana(v0, tr, cap)
    fechas = pd.date_range(t0, periods=HORIZONTE + 1, freq="D")
    redondo = lambda x: [round(float(v), 1) for v in x]
    return {
        "inicio": t0.strftime("%Y-%m-%d"),
        "volumen_inicio_mm3": round(v0, 1),
        "capacidad_util_mm3": round(cap, 1),
        "fechas": list(fechas.strftime("%Y-%m-%d")),
        "p50_mm3": redondo(med),
        "p10_mm3": redondo(np.clip(med + q10, 0, cap)),
        "p90_mm3": redondo(np.clip(med + q90, 0, cap)),
        "n_analogos": int(len(tr)),
        "anios_analogos": anios_an,
        "n_inicios_evaluacion": len(ev),
        "evaluacion": tabla,
    }
