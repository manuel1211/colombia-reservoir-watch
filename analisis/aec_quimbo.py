import os, numpy as np, pandas as pd, geopandas as gpd
import ee
ee.Initialize(ee.ServiceAccountCredentials(os.environ["CRW_EE_CUENTA"], os.environ["CRW_EE_CLAVE"]), project=os.environ["CRW_EE_PROYECTO"])
from rat.ee_utils.ee_aec_file_creator import get_obs_aec_srtm, get_obs_aec_above_water_surface
base = os.path.expanduser("~/crw/data/magdalena/basins/alto_magdalena")
shp = [os.path.join(r, f) for r, _, fs in os.walk(os.path.join(base, "gee")) for f in fs if f.endswith(".shp")]
print("shp", shp)
res = gpd.read_file(shp[0]); print(res.columns.tolist()); print(res[["GRAND_ID", "DAM_NAME"]].to_string())
row = res[res.GRAND_ID == 6929].iloc[0]
out = "/tmp/aec_q"; os.makedirs(out, exist_ok=True)
p = os.path.join(out, "6929_El_Quimbo.csv")
if os.path.exists(p): os.remove(p)
aec, ws = get_obs_aec_srtm(out, 30, row, "6929_El_Quimbo", clip_to_water_surf=False)
aec.to_csv(os.path.expanduser("~/crw/aec_quimbo_srtm_completa.csv"), index=False)
rat = pd.read_csv(os.path.join(base, "post_processing/post_processing_gee_aec/6929_El_Quimbo.csv"))
m = aec.merge(rat, on="Elevation", suffixes=("_mia", "_rat"))
print("filas comunes", len(m), "dif max km2", (m.CumArea_mia - m.CumArea_rat).abs().max())
d = aec.copy(); d["diff"] = d.CumArea.diff(); d["z"] = (d["diff"] - d["diff"].mean()) / d["diff"].std()
print(d.sort_values("z", ascending=False).head(5).to_string())
print(aec[aec.Elevation.isin([585, 600, 620, 640, 660, 680, 700, 710, 715, 716, 720, 730])].to_string())
