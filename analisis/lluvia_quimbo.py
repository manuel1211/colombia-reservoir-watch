import os, json, ee, pandas as pd
ee.Initialize(ee.ServiceAccountCredentials(os.environ["CRW_EE_CUENTA"], os.environ["CRW_EE_CLAVE"]), project=os.environ["CRW_EE_PROYECTO"])
gj = json.load(open(os.path.expanduser("~/crw/basins/alto_magdalena.json")))
cuenca = ee.Geometry(gj["features"][0]["geometry"] if "features" in gj else gj)
hb = ee.FeatureCollection("WWF/HydroATLAS/v1/Basins/level12").filterBounds(cuenca)
info = hb.select(["HYBAS_ID", "NEXT_DOWN", "SUB_AREA", "UP_AREA"], retainGeometry=False).getInfo()["features"]
props = {int(f["properties"]["HYBAS_ID"]): f["properties"] for f in info}
presa = ee.Geometry.Point([-75.563237, 2.451059])
cerca = hb.filterBounds(presa.buffer(1500)).getInfo()["features"]
cand = sorted(cerca, key=lambda f: abs(f["properties"]["UP_AREA"] - 6700))
ini = int(cand[0]["properties"]["HYBAS_ID"])
arriba = {ini}; cambio = True
while cambio:
    cambio = False
    for k, p in props.items():
        if int(p["NEXT_DOWN"]) in arriba and k not in arriba:
            arriba.add(k); cambio = True
area = sum(props[k]["SUB_AREA"] for k in arriba)
print("subcuenca El Quimbo: celdas", len(arriba), "área km2", round(area), "UP_AREA", cand[0]["properties"]["UP_AREA"])
geom = hb.filter(ee.Filter.inList("HYBAS_ID", list(arriba))).geometry()
def mensual(ic, banda, factor, nombre, n=44):
    def f(m):
        ini = ee.Date("2022-01-01").advance(m, "month"); fin = ini.advance(1, "month")
        sel = ic.filterDate(ini, fin).select(banda)
        img = sel.mean().multiply(fin.difference(ini, "hour")) if nombre == "IMERG" else sel.sum().multiply(factor)
        return ee.Feature(None, {"mes": ini.format("YYYY-MM"), "mm": img.reduceRegion(ee.Reducer.mean(), geom, 5000, maxPixels=1e10).values().get(0)})
    fc = ee.FeatureCollection(ee.List.sequence(0, n - 1).map(f)).getInfo()
    return pd.Series({x["properties"]["mes"]: x["properties"]["mm"] for x in fc["features"]}, name=nombre)
out = pd.concat([mensual(ee.ImageCollection("UCSB-CHG/CHIRPS/DAILY"), "precipitation", 1, "CHIRPS"),
                 mensual(ee.ImageCollection("NASA/GPM_L3/IMERG_MONTHLY_V07"), "precipitation", 1, "IMERG"),
                 mensual(ee.ImageCollection("ECMWF/ERA5_LAND/DAILY_AGGR"), "total_precipitation_sum", 1000, "ERA5-Land")], axis=1)
out.index = pd.to_datetime(out.index)
out.to_csv(os.path.expanduser("~/crw/lluvia_mensual_quimbo.csv"))
print(out.groupby(out.index.month).mean().round(0).to_string())
print("anual medio", out.resample("YS").sum().mean().round(0).to_dict())
