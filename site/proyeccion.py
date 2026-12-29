"""Proyección estadística del volumen útil a partir de la última observación satelital.

Método (criterios y evaluación en BITACORA.md, sección M10):
- Análogos de cambio de volumen. Para cada año histórico y de operación (desde `anio0`)
  se toma la trayectoria de XM V_y(a + k) − V_y(a), con `a` el mismo día del año que el
  inicio t0, y se suma al volumen satelital de t0, recortando a [0, capacidad útil].
  Incluye implícitamente la operación histórica: no es un pronóstico hidrológico.
- Ponderación por ENSO: cada año pesa w = exp(−(ONI_y − ONI_t0)² / (2σ²)), con el ONI
  disponible en cada fecha. La línea central es la mediana ponderada. También se
  calcula la mediana sin ponderar como referencia.
- Banda P10–P90: mediana ponderada + cuantiles 10 y 90 de sus errores en una evaluación
  retrospectiva (inicios en fechas de radar, observación = XM). Si el ONI actual es
  fuerte (|ONI| ≥ 1), esos cuantiles se multiplican por k(h) = RMSE de los inicios
  fuertes / RMSE de todos (k ≥ 1): los inicios fuertes son pocos (6 años) para estimar
  sus propios cuantiles, pero sí su escala.
- Evaluación: cada inicio excluye su propio año como análogo; la cobertura de la banda se
  calcula dejando fuera el año del inicio al estimar los cuantiles.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

HORIZONTE = 90
HORIZONTES_TABLA = (15, 30, 60, 90)
MIN_ANALOGOS = 5
MIN_INICIOS = 30
ENSO_SIGMA = 1.0      # ancho del núcleo gaussiano en unidades de ONI (°C)
ENSO_FUERTE = 1.0     # |ONI| desde el que se usa la banda de eventos fuertes
DIAS_PUBLICACION = 10  # NOAA publica el ONI de la temporada que termina en el mes m hacia el día 10 de m+1


class Oni:
    """ONI disponible en una fecha: la temporada más reciente ya publicada."""

    def __init__(self, tabla: pd.DataFrame | None):
        self.s = None
        if tabla is not None and len(tabla):
            fin = pd.to_datetime(dict(year=tabla.anio_fin, month=tabla.mes_fin, day=1))
            self.s = pd.Series(tabla.oni.values, index=fin).sort_index()
            self.etiqueta = pd.Series((tabla.temporada + " " + tabla.anio.astype(str)).values, index=fin).sort_index()

    def en(self, t: pd.Timestamp) -> float:
        if self.s is None:
            return np.nan
        ref = t - pd.Timedelta(days=DIAS_PUBLICACION)
        limite = pd.Timestamp(ref.year, ref.month, 1) - pd.DateOffset(months=1)
        s = self.s[self.s.index <= limite]
        return float(s.iloc[-1]) if len(s) else np.nan

    def temporada_en(self, t: pd.Timestamp) -> str | None:
        if self.s is None:
            return None
        ref = t - pd.Timedelta(days=DIAS_PUBLICACION)
        limite = pd.Timestamp(ref.year, ref.month, 1) - pd.DateOffset(months=1)
        e = self.etiqueta[self.etiqueta.index <= limite]
        return str(e.iloc[-1]) if len(e) else None


def _r2(x: float) -> float | None:
    return None if np.isnan(x) else round(float(x), 2)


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


def pesos(oni: Oni, t0: pd.Timestamp, anios: list) -> np.ndarray:
    o0 = oni.en(t0)
    oy = np.array([oni.en(_mismo_dia(t0, y)) for y in anios])
    if np.isnan(o0) or np.isnan(oy).any():
        return np.ones(len(anios))
    return np.exp(-((oy - o0) ** 2) / (2 * ENSO_SIGMA ** 2)) + 1e-9


def mediana_ponderada(P: np.ndarray, w: np.ndarray) -> np.ndarray:
    """Mediana ponderada por columna de P (años × días)."""
    orden = np.argsort(P, axis=0)
    Ps = np.take_along_axis(P, orden, axis=0)
    c = np.cumsum(w[orden], axis=0) / w.sum()
    i = (c < 0.5).sum(axis=0)
    return Ps[i, np.arange(P.shape[1])]


def evaluar(V, CAP, v_sat, anio0, oni, hasta):
    filas = []
    for t0, v0 in v_sat.items():
        if t0.year <= anio0 or t0 + pd.Timedelta(days=HORIZONTE) > hasta:
            continue
        tr, anios = trayectorias(V, t0, anio0, {t0.year})
        if len(tr) < MIN_ANALOGOS:
            continue
        obs = V.reindex(pd.date_range(t0, periods=HORIZONTE + 1, freq="D")).to_numpy()
        if np.isnan(obs).mean() > 0.1:
            continue
        P = np.clip(v0 + tr, 0, CAP.asof(t0))
        filas.append({"anio": t0.year, "oni": oni.en(t0),
                      "res": obs - mediana_ponderada(P, pesos(oni, t0, anios)),
                      "res_sin": obs - np.median(P, axis=0), "res_pers": obs - v0})
    return filas


def banda(R: np.ndarray, fuerte: np.ndarray, usar_fuerte: bool):
    """Cuantiles 10 y 90 de los errores (por horizonte), escalados si el evento es fuerte."""
    q10, q90 = np.nanquantile(R, 0.1, axis=0), np.nanquantile(R, 0.9, axis=0)
    if usar_fuerte:
        rmse = lambda x: np.sqrt(np.nanmean(x ** 2, axis=0))
        k = np.maximum(1.0, rmse(R[fuerte]) / rmse(R))
        q10, q90 = q10 * k, q90 * k
    return q10, q90


def _tabla(R, Rs, Pp, anios, fuerte, grupo):
    """Errores por horizonte. La cobertura usa la misma banda que la proyección, estimada sin el año evaluado."""
    filas = []
    sel = fuerte if grupo == "fuerte" else np.ones(len(R), bool)
    for h in HORIZONTES_TABLA:
        r = R[:, h]
        ok = ~np.isnan(r) & sel
        dentro = []
        for i in np.where(ok)[0]:
            otros = ~np.isnan(r) & (anios != anios[i])
            lo, hi = banda(R[otros][:, [h]], fuerte[otros], grupo == "fuerte")
            dentro.append(lo[0] <= r[i] <= hi[0])
        rm = lambda x: float(np.sqrt(np.nanmean(x[ok] ** 2)))
        filas.append({"grupo": grupo, "h": h, "n": int(ok.sum()), "rmse": round(rm(r)), "rmse_sin_enso": round(rm(Rs[:, h])),
                      "rmse_persistencia": round(rm(Pp[:, h])), "habilidad": round(1 - rm(r) / rm(Pp[:, h]), 2),
                      "cobertura": round(float(np.mean(dentro)), 2)})
    return filas


def proyeccion(V: pd.Series, CAP: pd.Series, v_sat: pd.Series, anio0: int, oni: Oni) -> dict | None:
    v_sat = v_sat.dropna().sort_index()
    if v_sat.empty:
        return None
    ev = evaluar(V, CAP, v_sat, anio0, oni, V.last_valid_index())
    if len(ev) < MIN_INICIOS:
        return None
    R = np.array([e["res"] for e in ev])
    Rs = np.array([e["res_sin"] for e in ev])
    Pp = np.array([e["res_pers"] for e in ev])
    anios = np.array([e["anio"] for e in ev])
    fuerte = np.abs(np.array([e["oni"] for e in ev])) >= ENSO_FUERTE

    t0, v0 = v_sat.index[-1], float(v_sat.iloc[-1])
    tr, anios_an = trayectorias(V, t0, anio0, set())
    if len(tr) < MIN_ANALOGOS:
        return None
    cap = float(CAP.dropna().iloc[-1])
    P = np.clip(v0 + tr, 0, cap)
    w = pesos(oni, t0, anios_an)
    med = mediana_ponderada(P, w)
    oni0 = oni.en(t0)

    banda_fuerte = bool(not np.isnan(oni0) and abs(oni0) >= ENSO_FUERTE and fuerte.sum() >= MIN_INICIOS)
    q10, q90 = banda(R, fuerte, banda_fuerte)

    tabla = _tabla(R, Rs, Pp, anios, fuerte, "todos")
    if fuerte.sum() >= MIN_INICIOS:
        tabla += _tabla(R, Rs, Pp, anios, fuerte, "fuerte")

    fechas = pd.date_range(t0, periods=HORIZONTE + 1, freq="D")
    redondo = lambda x: [round(float(v), 1) for v in x]
    peso_rel = w / w.sum()
    return {
        "inicio": t0.strftime("%Y-%m-%d"),
        "volumen_inicio_mm3": round(v0, 1),
        "capacidad_util_mm3": round(cap, 1),
        "fechas": list(fechas.strftime("%Y-%m-%d")),
        "p50_mm3": redondo(med),
        "p10_mm3": redondo(np.clip(med + q10, 0, cap)),
        "p90_mm3": redondo(np.clip(med + q90, 0, cap)),
        "p50_sin_enso_mm3": redondo(np.median(P, axis=0)),
        "oni_inicio": _r2(oni0),
        "oni_temporada": oni.temporada_en(t0),
        "banda_eventos_fuertes": bool(banda_fuerte),
        "analogos": sorted([{"anio": int(y), "oni": _r2(oni.en(_mismo_dia(t0, y))), "peso": round(float(p), 3)}
                            for y, p in zip(anios_an, peso_rel)], key=lambda d: -d["peso"]),
        "n_analogos_efectivo": round(float(1 / np.sum(peso_rel ** 2)), 1),
        "n_inicios_evaluacion": len(ev),
        "evaluacion": tabla,
    }
