"""Evaluación retrospectiva (hindcast) de métodos de proyección de volumen útil.

Uso: python analisis/proyeccion_backtest.py [id_embalse]

Para cada fecha de inicio (días 1 y 15 de cada mes, 2017-2025) proyecta el volumen
útil a 15/30/60/90 días con:
  P  persistencia: V(t0+h) = V(t0)
  A  análogos de ΔV: V0 + [V_y(t0+h) − V_y(t0)] de cada año histórico y ≠ año(t0)
  B  balance con aportes análogos y salida igual a la media de los 30 días previos:
     V0 + Σ (I_y − Ō_30) · 86400/1e6
Ambos A y B se recortan a [0, capacidad útil]. Se excluye el año del inicio y el
siguiente (si la ventana cruza el año) para no usar el propio futuro como análogo.
Inicio con volumen XM (error del método) y con volumen satelital (error total).
"""
import sys
from pathlib import Path
import numpy as np
import pandas as pd

RAIZ = Path(__file__).resolve().parents[1]
id_ = sys.argv[1] if len(sys.argv) > 1 else "el-quimbo"
df = pd.read_csv(RAIZ / "docs" / "data" / f"{id_}.csv", parse_dates=["fecha"]).set_index("fecha")
V, CAP, I, O = df["volumen_util_mm3"], df["capacidad_util_mm3"], df["aporte_m3s"], df["salida_m3s"]
H = [15, 30, 60, 90]
ANIO0 = 2016  # primer año completo de operación

# Cierre del balance de XM: ΔV diario frente a (I − O)·86400/1e6
dv = V.diff()
bal = (I - O) * 0.0864
m = pd.concat([dv, bal], axis=1).dropna()
m = m[m.index.year >= ANIO0]
print(f"Cierre de balance XM (diario, n={len(m)}): r={m.corr().iloc[0,1]:.3f}  "
      f"sesgo medio ΔV−(I−O) = {(m.iloc[:,0]-m.iloc[:,1]).mean():.2f} Mm³/día")
mm = m.resample("MS").sum()
print(f"  mensual: r={mm.corr().iloc[0,1]:.3f}  sesgo = {(mm.iloc[:,0]-mm.iloc[:,1]).mean():.1f} Mm³/mes")

def analogos(t0, h, excluir):
    """Pares (año, fechas) del mismo día del año en años de operación distintos."""
    for y in range(ANIO0, V.index.max().year + 1):
        if y in excluir:
            continue
        try:
            a = t0.replace(year=y)
        except ValueError:  # 29 de febrero
            a = (t0 - pd.Timedelta(days=1)).replace(year=y)
        b = a + pd.Timedelta(days=h)
        if b > V.index.max():
            continue
        yield y, a, b

def proyectar(t0, v0, h, excluir, o_rec):
    cap = CAP.get(t0, CAP.dropna().iloc[-1])
    A, B = [], []
    for y, a, b in analogos(t0, h, excluir):
        if pd.notna(V.get(a)) and pd.notna(V.get(b)):
            A.append(v0 + V[b] - V[a])
        ii = I.loc[a + pd.Timedelta(days=1):b]
        if ii.notna().sum() >= 0.9 * h and pd.notna(o_rec):
            B.append(v0 + ((ii.fillna(ii.mean()) - o_rec) * 0.0864).sum())
    clip = lambda x: np.clip(np.array(x), 0, cap)
    return clip(A), clip(B)

sat = None
rat = RAIZ / "data" / "rat" / f"{id_}.csv"
import json
j = json.loads((RAIZ / "docs" / "data" / f"{id_}.json").read_text(encoding="utf-8"))
if j.get("satelite") and j["satelite"].get("vol_sat_mm3"):
    sat = pd.Series(j["satelite"]["vol_sat_mm3"], index=pd.to_datetime(j["satelite"]["fechas_sar"])).dropna()

filas = []
inicios = [d for d in pd.date_range("2017-01-01", "2025-12-31", freq="D") if d.day in (1, 15)]
for t0 in inicios:
    if pd.isna(V.get(t0)):
        continue
    o_rec = O.loc[t0 - pd.Timedelta(days=29):t0].mean()
    for h in H:
        t1 = t0 + pd.Timedelta(days=h)
        if pd.isna(V.get(t1)):
            continue
        excl = {t0.year, t1.year}
        A, B = proyectar(t0, V[t0], h, excl, o_rec)
        if len(A) < 5 or len(B) < 5:
            continue
        filas.append(dict(t0=t0, h=h, obs=V[t1], P=V[t0],
                          A50=np.median(A), A10=np.quantile(A, .1), A90=np.quantile(A, .9),
                          B50=np.median(B), B10=np.quantile(B, .1), B90=np.quantile(B, .9), nA=len(A)))
r = pd.DataFrame(filas)

def resumen(r, etiqueta):
    print(f"\n{etiqueta}  (n inicios por horizonte ≈ {len(r)//len(H)})")
    print(f"{'h':>4} {'RMSE P':>8} {'RMSE A':>8} {'RMSE B':>8} {'skill A':>8} {'skill B':>8} {'cob A':>6} {'cob B':>6} {'anchoA':>7}")
    for h, g in r.groupby("h"):
        rm = lambda c: np.sqrt(((g[c] - g["obs"]) ** 2).mean())
        cA = ((g.obs >= g.A10) & (g.obs <= g.A90)).mean()
        cB = ((g.obs >= g.B10) & (g.obs <= g.B90)).mean()
        print(f"{h:>4} {rm('P'):8.0f} {rm('A50'):8.0f} {rm('B50'):8.0f} {1-rm('A50')/rm('P'):8.2f} {1-rm('B50')/rm('P'):8.2f} {cA:6.0%} {cB:6.0%} {(g.A90-g.A10).mean():7.0f}")

resumen(r, "Inicio con volumen XM (Mm³)")

# Inicio con volumen satelital: fechas de radar 2017-2025, mismo procedimiento.
if sat is not None:
    filas = []
    for t0, v0 in sat.items():
        if not (pd.Timestamp("2017-01-01") <= t0 <= pd.Timestamp("2025-12-31")):
            continue
        o_rec = O.loc[t0 - pd.Timedelta(days=29):t0].mean()
        for h in H:
            t1 = t0 + pd.Timedelta(days=h)
            if pd.isna(V.get(t1)):
                continue
            A, B = proyectar(t0, v0, h, {t0.year, t1.year}, o_rec)
            if len(A) < 5 or len(B) < 5:
                continue
            filas.append(dict(t0=t0, h=h, obs=V[t1], P=v0, A50=np.median(A), A10=np.quantile(A, .1), A90=np.quantile(A, .9),
                              B50=np.median(B), B10=np.quantile(B, .1), B90=np.quantile(B, .9)))
    resumen(pd.DataFrame(filas), "Inicio con volumen satelital (radar) (Mm³)")
