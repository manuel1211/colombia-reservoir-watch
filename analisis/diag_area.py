import sys, glob, os, pandas as pd, numpy as np
A = sys.argv[1]; REPO = sys.argv[2]
for rid, nom in [("el-quimbo", "6929_El_Quimbo"), ("betania", "1982_Betania")]:
    xm = pd.read_csv(f"{REPO}/docs/data/{rid}.csv", parse_dates=["fecha"]).set_index("fecha")["volumen_util_mm3"]
    print(f"\n=== {rid}: volumen útil XM 2022–2026 min {xm['2022':].min():.0f} max {xm['2022':].max():.0f} Mm3")
    fus = pd.read_csv(f"{A}/gee_sarea_tmsos/{nom}.csv", parse_dates=["date"]).set_index("date")
    fus = fus[~fus.index.duplicated(keep="last")]
    def rep(etq, s):
        s = s.dropna(); j = pd.concat([s.rename("a"), xm.rename("v")], axis=1, join="inner").dropna()
        if len(j) < 5: print(f"{etq:28s} n={len(j)}"); return
        print(f"{etq:28s} n={len(j):4d} area {j.a.min():6.1f}-{j.a.max():6.1f} km2  Spearman(area, Vxm)={j.a.rank().corr(j.v.rank()):+.2f}  Pearson={j.a.corr(j.v):+.2f}")
    rep("TMS-OS fusionada (area)", fus["area"])
    rep("óptica sin suavizar", fus["non-smoothened optical area"])
    rep("óptica sin corregir nubes", fus["water_area_uncorrected"])
    for sat in ["s2", "l8", "l9", "l7"]:
        rep(f"  solo {sat} (nubes<20%)", fus.loc[(fus.sat == sat) & (fus.cloud_percent < 20), "non-smoothened optical area"])
    sar = pd.read_csv(glob.glob(f"{A}/gee_sarea_tmsos/sar/{nom}*.csv")[0])
    tcol = [c for c in sar.columns if "time" in c or "date" in c][0]
    sar[tcol] = pd.to_datetime(sar[tcol]).dt.normalize(); sar = sar.groupby(tcol).mean(numeric_only=True)
    rep("SAR Sentinel-1 (12 d)", sar["sarea"])
    print("  nubes: % escenas ópticas con <20 %:", round(100 * (fus.cloud_percent < 20).mean(), 1), "de", fus.cloud_percent.notna().sum())
    j = pd.concat([sar["sarea"].rename("sar"), xm.rename("v")], axis=1, join="inner").dropna()
    j["anio"] = j.index.year
    print("  SAR por año: ", {a: round(g.sar.rank().corr(g.v.rank()), 2) for a, g in j.groupby("anio") if len(g) > 5})
    print("  SAR área media por mes:", j.sar.groupby(j.index.month).mean().round(1).to_dict())
    print("  XM vol medio por mes:  ", j.v.groupby(j.index.month).mean().round(0).to_dict())
    print("  columnas SAR:", sar.columns.tolist(), "n", len(sar))
