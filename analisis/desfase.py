import sys, pandas as pd, numpy as np
A, REPO = sys.argv[1], sys.argv[2]
ll = pd.read_csv(f"{A}/lluvia_mensual_quimbo.csv", index_col=0, parse_dates=True)
xm = pd.read_csv(f"{REPO}/docs/data/el-quimbo.csv", parse_dates=["fecha"]).set_index("fecha")
rat = pd.read_csv(f"{REPO}/data/rat/el-quimbo.csv", parse_dates=["fecha"]).set_index("fecha")
q = xm["aporte_m3s"].resample("MS").mean(); qs = rat["aporte_m3s"].resample("MS").mean()
print("escorrentía observada mm/año:", round(xm.loc["2022":"2025", "aporte_m3s"].mean() * 86400 * 365 / 6.665e9 * 1000))
for col in ll.columns:
    r = {k: round(ll[col].shift(k).corr(q), 2) for k in range(0, 5)}
    print(f"corr(lluvia {col} adelantada k meses, aporte XM):", r)
print("corr(lluvia IMERG adelantada k, aporte VIC):", {k: round(ll['IMERG'].shift(k).corr(qs), 2) for k in range(0, 5)})
print("aporte XM por mes:", q["2022":"2025"].groupby(q["2022":"2025"].index.month).mean().round(0).astype(int).to_dict())
print("aporte VIC por mes:", qs["2022":"2025"].groupby(qs["2022":"2025"].index.month).mean().round(0).astype(int).to_dict())
