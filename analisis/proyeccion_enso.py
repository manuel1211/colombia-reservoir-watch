"""¿Mejora la proyección de volumen si los años análogos se ponderan por la fase ENSO?

Uso: python analisis/proyeccion_enso.py <oni.ascii.txt de NOAA CPC> [id_embalse]

ONI disponible en t0: la temporada de 3 meses que termina el mes anterior a t0 (NOAA la
publica a comienzos del mes siguiente). Peso de cada año análogo:
  gauss:  w = exp(−(ONI_y − ONI_t0)² / (2σ²))
  knn:    los k años con ONI más cercano, igual peso
Mediana ponderada de las trayectorias. Banda: cuantiles de errores (como en M10).
Evaluación: inicios = fechas de radar desde 2017, excluyendo el año del inicio.
"""
import json
import sys
from pathlib import Path
import numpy as np
import pandas as pd

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "site"))
from proyeccion import trayectorias, HORIZONTE  # noqa: E402

oni_txt, id_ = sys.argv[1], (sys.argv[2] if len(sys.argv) > 2 else "el-quimbo")
TEMP = ["DJF", "JFM", "FMA", "MAM", "AMJ", "MJJ", "JJA", "JAS", "ASO", "SON", "OND", "NDJ"]
o = pd.read_csv(oni_txt, sep=r"\s+")
# Mes final de la temporada: DJF de YR termina en febrero de YR; NDJ de YR termina en enero de YR+1.
fin = [(y + (1 if s == "NDJ" else 0), (TEMP.index(s) + 2) % 12 or 12) for s, y in zip(o.SEAS, o.YR)]
ONI = pd.Series(o.ANOM.values, index=pd.MultiIndex.from_tuples(fin))

def oni_en(t):
    m = t.month - 1 or 12
    y = t.year - (1 if t.month == 1 else 0)
    return ONI.get((y, m), np.nan)

df = pd.read_csv(RAIZ / "docs" / "data" / f"{id_}.csv", parse_dates=["fecha"]).set_index("fecha")
V, CAP = df["volumen_util_mm3"], df["capacidad_util_mm3"]
j = json.loads((RAIZ / "docs" / "data" / f"{id_}.json").read_text(encoding="utf-8"))["satelite"]
sat = pd.Series(j["vol_sat_mm3"], index=pd.to_datetime(j["fechas_sar"])).dropna()
ANIO0 = 2016

def mediana_ponderada(x, w):
    o = np.argsort(x); x, w = x[o], w[o]
    c = np.cumsum(w) / w.sum()
    return x[np.searchsorted(c, 0.5)]

def proyectar(v0, tr, anios, t0, cap, modo, par):
    P = np.clip(v0 + tr, 0, cap)
    if modo == "sin":
        return np.median(P, axis=0)
    o0 = oni_en(t0)
    oy = np.array([oni_en(t0.replace(year=y) if not (t0.month == 2 and t0.day == 29) else t0.replace(day=28, year=y)) for y in anios])
    d = np.abs(oy - o0)
    if modo == "gauss":
        w = np.exp(-d ** 2 / (2 * par ** 2)) + 1e-9
    else:
        w = (d <= np.sort(d)[min(par, len(d)) - 1]).astype(float)
    return np.array([mediana_ponderada(P[:, k], w) for k in range(P.shape[1])])

variantes = [("sin", None), ("gauss", 0.3), ("gauss", 0.5), ("gauss", 0.8), ("gauss", 1.2), ("knn", 3), ("knn", 5)]
res = {v: [] for v in variantes}
info = []
hasta = V.last_valid_index()
for t0, v0 in sat.items():
    if t0.year <= ANIO0 or t0 + pd.Timedelta(days=HORIZONTE) > hasta:
        continue
    tr, anios = trayectorias(V, t0, ANIO0, {t0.year})
    if len(tr) < 5:
        continue
    obs = V.reindex(pd.date_range(t0, periods=HORIZONTE + 1, freq="D")).to_numpy()
    cap = CAP.asof(t0)
    for v in variantes:
        res[v].append(obs - proyectar(v0, tr, anios, t0, cap, *v))
    info.append((t0, oni_en(t0), v0, obs))

oni0 = np.array([i[1] for i in info])
print(f"Inicios: {len(info)}; ONI en t0: min {oni0.min():.2f}, max {oni0.max():.2f}; |ONI|≥1: {(np.abs(oni0)>=1).sum()}")
for etiqueta, mask in [("todos", np.ones(len(info), bool)), ("|ONI| ≥ 1", np.abs(oni0) >= 1), ("ONI ≥ 0,5 (Niño)", oni0 >= 0.5), ("ONI ≤ −0,5 (Niña)", oni0 <= -0.5)]:
    print(f"\n{etiqueta} (n={mask.sum()})   RMSE Mm³ a 30 / 60 / 90 días")
    for v in variantes:
        R = np.array(res[v])[mask]
        print(f"  {v[0]:>5} {str(v[1]):>4}: " + " / ".join(f"{np.sqrt(np.nanmean(R[:, h]**2)):5.0f}" for h in (30, 60, 90)))

# Relación directa: ΔV a 90 días vs ONI en t0, por trimestre del inicio.
d = pd.DataFrame({"t0": [i[0] for i in info], "oni": oni0, "dv90": [i[3][90] - i[3][0] for i in info]})
d["trim"] = (d.t0.dt.month - 1) // 3 + 1
print("\nCorrelación de Spearman ΔV(90 d, XM) vs ONI en t0, por trimestre de inicio:")
for t, g in d.groupby("trim"):
    print(f"  T{t}: n={len(g):3d}  rho={g.oni.rank().corr(g.dv90.rank()):+.2f}")
print(f"\nONI disponible hoy ({pd.Timestamp.today():%Y-%m-%d}): {oni_en(pd.Timestamp.today().normalize()):.2f}")
