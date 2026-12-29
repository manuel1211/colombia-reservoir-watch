import sys, glob, pandas as pd, numpy as np
A, REPO = sys.argv[1], sys.argv[2]
def met(o, s):
    o, s = np.asarray(o, float), np.asarray(s, float)
    r = np.corrcoef(o, s)[0, 1]; a = s.std() / o.std(); b = s.mean() / o.mean() if o.mean() else np.nan
    return dict(n=len(o), r=round(r, 2), nse=round(1 - ((s - o) ** 2).sum() / ((o - o.mean()) ** 2).sum(), 2),
                kge=round(1 - np.sqrt((r - 1) ** 2 + (a - 1) ** 2 + (b - 1) ** 2), 2), rmse=round(np.sqrt(((s - o) ** 2).mean()), 1))
for rid, nom in [("el-quimbo", "6929_El_Quimbo"), ("betania", "1982_Betania")]:
    xm = pd.read_csv(f"{REPO}/docs/data/{rid}.csv", parse_dates=["fecha"]).set_index("fecha")["volumen_util_mm3"]
    aec = pd.read_csv(f"{A}/{nom}.csv", comment="#").sort_values("elevation").drop_duplicates("elevation")
    aec = aec.groupby("area", as_index=False)["elevation"].min().sort_values("area")  # área estrictamente creciente
    h, ar = aec.elevation.values, aec.area.values
    vol = np.concatenate([[0], np.cumsum(np.diff(h) * (ar[1:] + ar[:-1]) / 2)])  # km2·m = Mm3
    sar = pd.read_csv(glob.glob(f"{A}/gee_sarea_tmsos/sar/{nom}*.csv")[0])
    sar["time"] = pd.to_datetime(sar["time"]).dt.normalize(); sar = sar.groupby("time")["sarea"].mean()
    fus = pd.read_csv(f"{A}/gee_sarea_tmsos/{nom}.csv", parse_dates=["date"]).set_index("date")["area"]
    fus = fus[~fus.index.duplicated(keep="last")].dropna()
    print(f"\n=== {rid}")
    for etq, s in [("SAR", sar), ("TMS-OS", fus)]:
        cota = pd.Series(np.interp(s.values, ar, h), s.index); v = pd.Series(np.interp(cota.values, h, vol), s.index)
        j = pd.concat([v.rename("vs"), xm.rename("vx")], axis=1, join="inner").dropna()
        b, a = np.polyfit(j.vs, j.vx, 1)
        print(f"{etq:7s} V_xm = {a:7.0f} + {b:.2f}·V_sat  (cota {cota.min():.1f}–{cota.max():.1f} m)  absoluto con pendiente 1:",
              met(j.vx, j.vs + (j.vx - j.vs).median()))
        d = j.diff().dropna()
        print(f"        ΔV entre fechas consecutivas:", met(d.vx, d.vs), f"  Δt mediano {pd.Series(j.index).diff().dt.days.median():.0f} d")
        m = j.resample("MS").mean().dropna().diff().dropna()
        print(f"        ΔV mensual (medias):        ", met(m.vx, m.vs))
print("\n=== Calibración 2022–2024, validación 2025–2026 (SAR)")
for rid, nom in [("el-quimbo", "6929_El_Quimbo"), ("betania", "1982_Betania")]:
    xm = pd.read_csv(f"{REPO}/docs/data/{rid}.csv", parse_dates=["fecha"]).set_index("fecha")["volumen_util_mm3"]
    aec = pd.read_csv(f"{A}/{nom}.csv", comment="#").sort_values("elevation").drop_duplicates("elevation")
    aec = aec.groupby("area", as_index=False)["elevation"].min().sort_values("area")
    h, ar = aec.elevation.values, aec.area.values
    vol = np.concatenate([[0], np.cumsum(np.diff(h) * (ar[1:] + ar[:-1]) / 2)])
    sar = pd.read_csv(glob.glob(f"{A}/gee_sarea_tmsos/sar/{nom}*.csv")[0])
    sar["time"] = pd.to_datetime(sar["time"]).dt.normalize(); sar = sar.groupby("time")["sarea"].mean()
    v = pd.Series(np.interp(np.interp(sar.values, ar, h), h, vol), sar.index)
    j = pd.concat([v.rename("vs"), xm.rename("vx")], axis=1, join="inner").dropna()
    cal, val = j[:"2024-12-31"], j["2025-01-01":]
    b, a = np.polyfit(cal.vs, cal.vx, 1)
    for etq, p in [("cal", cal), ("val", val)]:
        print(rid, etq, f"a={a:.0f} b={b:.2f}", met(p.vx, a + b * p.vs), "PBIAS %.1f" % (100 * ((a + b * p.vs) - p.vx).sum() / p.vx.sum()))
    sol = a - j.vx.median() + j.vs.median()
    o = j["2025-01-01":]; print(rid, "val solo desplazamiento", met(o.vx, o.vs + (cal.vx - cal.vs).median()))
