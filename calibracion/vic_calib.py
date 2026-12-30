"""Calibración de VIC para la subcuenca de El Quimbo (Alto Magdalena), fuera de RAT.

Reproduce lo que hace RAT en los pasos 5-8 (VIC en modo imagen + ruteo de Lohmann) con
los mismos archivos de entrada, pero solo para las celdas aguas arriba de El Quimbo y con
parámetros de suelo modificados. Corre en WSL con el entorno de RAT.

Uso:
  python vic_calib.py preparar            # crea ~/crw_calib a partir de la corrida histórica
  python vic_calib.py dds N [semilla]     # N evaluaciones de DDS (se puede reanudar)
  python vic_calib.py evaluar '{"b":0.2,...}' [etiqueta]   # una corrida con parámetros dados
  python vic_calib.py validar '{"b":...}' # corrida 2019-10-24..fin con forzantes operativas
  python vic_calib.py produccion parametros_calibrados.json destino.nc  # suelo de toda la cuenca

Parámetros calibrados (método y rangos en BITACORA.md, M11):
  b      infiltración (infilt), uniforme
  Ds     fracción de Dsmax donde empieza el flujo base no lineal, uniforme
  Dsmax  multiplicador del campo Dsmax original (escala logarítmica)
  Ws     fracción de la humedad máxima de la capa 3 donde empieza el flujo no lineal
  d2     espesor de la capa 2 (m), uniforme
  d3     espesor de la capa 3 (m), uniforme
"""
from __future__ import annotations

import json
import math
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
import xarray as xr

HOME = Path.home()
HIST = HOME / "crw_hist/data/magdalena/basins/alto_magdalena"
OPER = HOME / "crw/data/magdalena/basins/alto_magdalena"
PROY = HOME / "rat_eval/rat_project"
CAL = HOME / "crw_calib"
XM_CSV = CAL / "xm_el_quimbo.csv"            # fecha, aporte_m3s (copiado de docs/data)
ESTACION = "6929_El_Quimbo"
AREA_GRAND_KM2 = 6665.0                      # CATCH_SKM de GRanD v1.3 para El Quimbo (GRAND_ID 6929)
NP = 6                                       # procesos MPI de VIC

INICIO, FIN = "2013-10-23", "2021-12-31"     # corrida de calibración (forzantes históricas)
CAL_DESDE, CAL_HASTA = "2016-01-01", "2021-12-31"

RANGOS = {  # nombre: (mín, máx, escala)
    "b": (0.001, 0.5, "lin"),
    "Ds": (0.001, 1.0, "log"),
    "Dsmax": (0.05, 3.0, "log"),
    "Ws": (0.2, 1.0, "lin"),
    "d2": (0.1, 1.5, "lin"),
    "d3": (0.3, 4.0, "lin"),
}
ORIGINAL = {"b": 0.2, "Ds": 0.001, "Dsmax": 1.0, "Ws": 0.9, "d2": 0.2, "d3": 0.7}

# Direcciones de flujo del ruteo (convención de RAT tras replace_flow_directions):
# 1=N, 2=NE, 3=E, 4=SE, 5=S, 6=SO, 7=O, 8=NO  -> (dfila_desde_arriba, dcol)
DIRS = {1: (-1, 0), 2: (-1, 1), 3: (0, 1), 4: (1, 1), 5: (1, 0), 6: (1, -1), 7: (0, -1), 8: (-1, -1)}


def sh(cmd: str, log: Path | None = None) -> int:
    full = f'source ~/miniforge3/etc/profile.d/conda.sh && {cmd}'
    with open(log or os.devnull, "a") as f:
        return subprocess.run(["bash", "-c", full], stdout=f, stderr=subprocess.STDOUT).returncode


def leer_asc(path: Path):
    cab = {}
    with open(path) as f:
        for _ in range(6):
            k, v = f.readline().split()
            cab[k.lower()] = float(v)
    return cab, np.loadtxt(path, skiprows=6).astype(int)


def celdas_aguas_arriba(estacion: str = ESTACION):
    """Celdas (lat, lon de centro) que drenan a la estación de ruteo dada."""
    cab, fl = leer_asc(HIST / "ro/pars/fl.asc")
    nr, nc = fl.shape
    x, y = open(HIST / f"ro/wkspc/{estacion}/sta_xy.txt").read().split()[2:4]
    col, fila_abajo = int(x) - 1, int(y) - 1          # 1-based, filas contadas desde abajo
    destino = (nr - 1 - fila_abajo, col)               # fila desde arriba
    arriba = set()
    for r in range(nr):
        for c in range(nc):
            rr, cc, pasos = r, c, 0
            while 0 <= rr < nr and 0 <= cc < nc and fl[rr, cc] in DIRS and pasos < nr * nc:
                if (rr, cc) == destino:
                    arriba.add((r, c)); break
                dr, dc = DIRS[fl[rr, cc]]; rr, cc = rr + dr, cc + dc; pasos += 1
            else:
                if (rr, cc) == destino:
                    arriba.add((r, c))
    cs = cab["cellsize"]
    lat = lambda r: cab["yllcorner"] + (nr - 1 - r + 0.5) * cs
    lon = lambda c: cab["xllcorner"] + (c + 0.5) * cs
    return [(round(lat(r), 5), round(lon(c), 5)) for r, c in sorted(arriba)]


def preparar():
    CAL.mkdir(exist_ok=True)
    for d in ("params", "out", "ro/in", "ro/ou", "logs", "estados"):
        (CAL / d).mkdir(parents=True, exist_ok=True)
    celdas = celdas_aguas_arriba()
    dom = xr.open_dataset(HIST / "vic/vic_basin_params/vic_domain.nc").load()
    par = xr.open_dataset(HIST / "vic/vic_basin_params/vic_soil_param.nc").load()
    mascara = np.zeros(dom.mask.shape, dtype=dom.mask.dtype)
    lats, lons = dom.lat.values, dom.lon.values
    for la, lo in celdas:
        i, j = np.argmin(abs(lats - la)), np.argmin(abs(lons - lo))
        assert abs(lats[i] - la) < 0.01 and abs(lons[j] - lo) < 0.01, (la, lo)
        mascara[i, j] = 1
    mascara = mascara * (dom.mask.values > 0)
    dom["mask"].values[:] = mascara
    par["run_cell"].values[:] = np.where(mascara > 0, 1, 0)
    dom.to_netcdf(CAL / "params/dominio_quimbo.nc")
    par.to_netcdf(CAL / "params/suelo_original.nc")
    area = float((dom.area.values * mascara).sum() / 1e6)
    print(f"Celdas aguas arriba de El Quimbo: {int(mascara.sum())} (área {area:,.0f} km²)")
    # Espacio de trabajo del ruteo (mismos archivos que RAT).
    w = CAL / "ro"
    for f in ("fl.asc",):
        shutil.copy(HIST / f"ro/pars/{f}", w / f)
    shutil.copy(HIST / f"ro/wkspc/{ESTACION}/sta_xy.txt", w / "sta_xy.txt")
    shutil.copy(PROY / "params/routing/uh.txt", w / "uh.txt")
    json.dump({"celdas": celdas, "area_km2": area}, open(CAL / "params/celdas.json", "w"))


def escribir_suelo(p: dict, destino: Path, origen: Path | None = None):
    par = xr.open_dataset(origen or CAL / "params/suelo_original.nc").load()
    par["infilt"].values[:] = np.where(np.isnan(par.infilt.values), np.nan, p["b"])
    par["Ds"].values[:] = np.where(np.isnan(par.Ds.values), np.nan, p["Ds"])
    par["Dsmax"].values[:] = par.Dsmax.values * p["Dsmax"]
    par["Ws"].values[:] = np.where(np.isnan(par.Ws.values), np.nan, p["Ws"])
    prof = par.depth.values.copy()
    viejo = prof.copy()
    prof[1] = np.where(np.isnan(prof[1]), np.nan, p["d2"])
    prof[2] = np.where(np.isnan(prof[2]), np.nan, p["d3"])
    par["depth"].values[:] = prof
    # Humedad inicial (mm) proporcional al nuevo espesor para no exceder la capacidad.
    par["init_moist"].values[:] = par.init_moist.values * np.where(viejo > 0, prof / viejo, 1)
    par.to_netcdf(destino)


def escribir_global(suelo: Path, inicio: str, fin: str, forzantes: Path, salida: Path, estado_ini: Path | None,
                    guardar_estado: str | None, dominio: Path) -> Path:
    i, f = pd.Timestamp(inicio), pd.Timestamp(fin)
    txt = f"""MODEL_STEPS_PER_DAY 4
SNOW_STEPS_PER_DAY 4
RUNOFF_STEPS_PER_DAY 4
STARTYEAR {i.year}
STARTMONTH {i.month}
STARTDAY {i.day}
ENDYEAR {f.year}
ENDMONTH {f.month}
ENDDAY {f.day}
CALENDAR PROLEPTIC_GREGORIAN
FULL_ENERGY FALSE
QUICK_FLUX TRUE
FROZEN_SOIL FALSE
DOMAIN {dominio}
DOMAIN_TYPE LAT lat
DOMAIN_TYPE LON lon
DOMAIN_TYPE MASK mask
DOMAIN_TYPE AREA area
DOMAIN_TYPE FRAC frac
DOMAIN_TYPE YDIM lat
DOMAIN_TYPE XDIM lon
"""
    if estado_ini:
        txt += f"INIT_STATE {estado_ini}\n"
    if guardar_estado:
        g = pd.Timestamp(guardar_estado)
        txt += f"STATENAME {CAL}/estados/state_\nSTATEYEAR {g.year}\nSTATEMONTH {g.month}\nSTATEDAY {g.day}\nSTATESEC 0\nSTATE_FORMAT NETCDF4\n"
    txt += f"""FORCING1 {forzantes}/forcing_
FORCE_TYPE AIR_TEMP temp
FORCE_TYPE PREC prec
FORCE_TYPE PRESSURE air_pressure
FORCE_TYPE SWDOWN shortwave
FORCE_TYPE LWDOWN longwave
FORCE_TYPE VP vapor_pressure
FORCE_TYPE WIND wind
WIND_H 10.0
PARAMETERS {suelo}
LAI_SRC FROM_VEGPARAM
FCAN_SRC FROM_VEGPARAM
ALB_SRC FROM_VEGPARAM
NODES 3
SNOW_BAND FALSE
RESULT_DIR {salida}/
OUTFILE nc_fluxes
COMPRESS FALSE
OUT_FORMAT NETCDF4
AGGFREQ NDAYS 1
LOG_DIR {CAL}/logs/
OUTVAR OUT_PREC
OUTVAR OUT_EVAP
OUTVAR OUT_RUNOFF
OUTVAR OUT_BASEFLOW
OUTVAR OUT_SOIL_MOIST
"""
    g = CAL / "params/global.txt"
    g.write_text(txt)
    return g


def rutear(salida: Path, inicio: str, fin: str) -> pd.Series:
    """Escribe los archivos de flujo como RAT (disagg_results) y corre el ruteo."""
    f = next(salida.glob("nc_fluxes*.nc"))
    ds = xr.open_dataset(f)[["OUT_PREC", "OUT_EVAP", "OUT_RUNOFF", "OUT_BASEFLOW"]].load()
    ent = CAL / "ro/in"
    for g in ent.glob("fluxes_*"):
        g.unlink()
    t = pd.to_datetime(ds.time.values)
    fechas = np.column_stack([t.year, t.month, t.day])
    trunc = lambda v: math.floor(abs(v) * 100) / 100 * (1 if v >= 0 else -1)
    for i, la in enumerate(ds.lat.values):
        for j, lo in enumerate(ds.lon.values):
            col = ds.OUT_PREC.values[:, i, j]
            if np.isnan(col[0]):
                continue
            datos = np.column_stack([ds[v].values[:, i, j] for v in ("OUT_PREC", "OUT_EVAP", "OUT_RUNOFF", "OUT_BASEFLOW")])
            with open(ent / f"fluxes_{trunc(la):.2f}_{trunc(lo):.2f}", "w") as h:
                for k in range(len(t)):
                    h.write(f"{fechas[k,0]} {fechas[k,1]} {fechas[k,2]} {datos[k,0]:.5f} {datos[k,1]:.5f} {datos[k,2]:.5f} {datos[k,3]:.5f} {lo:.5f} {la:.5f}\n")
    i, fn = pd.Timestamp(inicio), pd.Timestamp(fin)
    (CAL / "ro/route_param.txt").write_text(
        "# ROUTE PARAMETER FILE (calibración CRW)\n# FLOW DIRECTION FILE\nfl.asc\n# VELOCITY FILE\n.false.\n1.5\n# DIFFUSION FILE\n.false.\n800\n"
        "# XMASK FILE\n.false.\n5000\n# FRACTION FILE\n.false.\n1\n# STATION FILE\nsta_xy.txt\n"
        f"# INPUTS and PRECISION\nin/fluxes_\n2\n# OUTPUT FILES\nou/\n# START and END\n{i:%Y %m %d}\n{fn:%Y %m %d}\n# UH\nuh.txt\n")
    for g in (CAL / "ro").glob("*.uh_s"):
        g.unlink()
    for g in (CAL / "ro/ou").glob("*"):
        g.unlink()
    r = subprocess.run([str(PROY / "models/routing/rout"), "route_param.txt"], cwd=CAL / "ro", capture_output=True)
    salida_dia = next((CAL / "ro/ou").glob("*.day"), None)
    if salida_dia is None:
        raise RuntimeError(f"El ruteo no produjo salida: {r.stdout[-500:]!r} {r.stderr[-500:]!r}")
    d = pd.read_csv(salida_dia, sep=r"\s+", header=None, names=["y", "m", "d", "q"])
    return pd.Series(d.q.values * 0.028316847, index=pd.to_datetime(dict(year=d.y, month=d.m, day=d.d)))


def kge(o, s):
    o, s = o.align(s, join="inner")
    m = o.notna() & s.notna()
    o, s = o[m], s[m]
    r = np.corrcoef(o, s)[0, 1]
    return 1 - math.sqrt((r - 1) ** 2 + (s.std() / o.std() - 1) ** 2 + (s.mean() / o.mean() - 1) ** 2), r


def factor_area() -> float:
    """La red de ruteo de 1/16° solo drena 5.732 km² a la estación; la cuenca real (GRanD)
    mide 6.665 km². Se escala el caudal por la razón de áreas (supuesto: el área faltante
    produce la misma escorrentía por km² que la simulada)."""
    return AREA_GRAND_KM2 / json.load(open(CAL / "params/celdas.json"))["area_km2"]


def metricas(q: pd.Series, desde=CAL_DESDE, hasta=CAL_HASTA) -> dict:
    xm = pd.read_csv(XM_CSV, parse_dates=["fecha"]).set_index("fecha")["aporte_m3s"]
    o, s = xm.loc[desde:hasta], q.loc[desde:hasta] * factor_area()
    kd, rd = kge(o, s)
    km, rm = kge(o.resample("MS").mean(), s.resample("MS").mean())
    oo, ss = o.align(s, join="inner")
    nse = 1 - ((ss - oo) ** 2).sum() / ((oo - oo.mean()) ** 2).sum()
    lo = np.log(oo.clip(lower=1)); ls = np.log(ss.clip(lower=1))
    nse_log = 1 - ((ls - lo) ** 2).sum() / ((lo - lo.mean()) ** 2).sum()
    return {"kge_diario": kd, "kge_mensual": km, "r_diario": rd, "r_mensual": rm, "nse_diario": nse,
            "nse_log": nse_log, "pbias": (ss.sum() / oo.sum() - 1) * 100,
            "objetivo": 1 - 0.5 * (kd + km)}


def correr(p: dict, inicio=INICIO, fin=FIN, forzantes=HIST / "vic/vic_inputs", guardar_estado=None) -> pd.Series:
    suelo = CAL / "params/suelo_prueba.nc"
    escribir_suelo(p, suelo)
    salida = CAL / "out"
    for g in salida.glob("*"):
        g.unlink()
    for g in (CAL / "logs").glob("*"):
        g.unlink()
    glob = escribir_global(suelo, inicio, fin, forzantes, salida, None, guardar_estado, CAL / "params/dominio_quimbo.nc")
    rc = sh(f"conda activate {PROY}/models/vic && mpiexec -n {NP} {PROY}/models/vic/vic_image.exe -g {glob}", CAL / "logs/vic_stdout.txt")
    if rc != 0:
        raise RuntimeError(f"VIC terminó con código {rc}")
    return rutear(salida, inicio, fin)


def area_ruteo_km2(estacion: str) -> float:
    """Área (km²) de las celdas de VIC que la red de ruteo de RAT lleva a la estación."""
    dom = xr.open_dataset(HIST / "vic/vic_basin_params/vic_domain.nc").load()
    lats, lons = dom.lat.values, dom.lon.values
    total = 0.0
    for la, lo in celdas_aguas_arriba(estacion):
        i, j = np.argmin(abs(lats - la)), np.argmin(abs(lons - lo))
        if dom.mask.values[i, j] > 0:
            total += float(dom.area.values[i, j])
    return total / 1e6


def produccion(p: dict, destino: Path):
    """Archivo de suelo de toda la cuenca (271 celdas) con los parámetros calibrados.

    Regionalización: los parámetros de El Quimbo se aplican también a la parte de la cuenca
    de Betania que no drena a El Quimbo (vecina, mismo clima y geología andina); no hay datos
    independientes para calibrarla porque los aportes a Betania están regulados por El Quimbo.
    """
    escribir_suelo(p, destino, HIST / "vic/vic_basin_params/vic_soil_param.nc")
    for est in sorted(d.name for d in (HIST / "ro/wkspc").iterdir() if d.is_dir()):
        print(f"{est}: área de ruteo {area_ruteo_km2(est):,.0f} km²")
    print(f"Suelo calibrado de toda la cuenca: {destino}")


# ---------- DDS (Tolson y Shoemaker, 2007) ----------
def a_unidad(p):
    u = {}
    for k, (lo, hi, esc) in RANGOS.items():
        u[k] = (math.log(p[k]) - math.log(lo)) / (math.log(hi) - math.log(lo)) if esc == "log" else (p[k] - lo) / (hi - lo)
    return u


def de_unidad(u):
    p = {}
    for k, (lo, hi, esc) in RANGOS.items():
        p[k] = math.exp(math.log(lo) + u[k] * (math.log(hi) - math.log(lo))) if esc == "log" else lo + u[k] * (hi - lo)
    return p


def dds(n: int, semilla: int = 1):
    registro = CAL / "dds.csv"
    rng = np.random.default_rng(semilla)
    hechos = pd.read_csv(registro) if registro.exists() else pd.DataFrame()
    if len(hechos):
        mejor = hechos.loc[hechos.objetivo.idxmin()]
        mejor_u = a_unidad({k: mejor[k] for k in RANGOS}); mejor_j = mejor.objetivo
        rng = np.random.default_rng(semilla + len(hechos))
    else:
        mejor_u, mejor_j = a_unidad(ORIGINAL), None
    total = len(hechos) + n
    for i in range(len(hechos), total):
        if mejor_j is None:          # primera evaluación: parámetros originales de RAT
            u = dict(mejor_u)
        else:
            prob = 1 - math.log(i) / math.log(total)
            sel = [k for k in RANGOS if rng.random() < prob] or [list(RANGOS)[rng.integers(len(RANGOS))]]
            u = dict(mejor_u)
            for k in sel:
                x = u[k] + 0.2 * rng.standard_normal()
                if x < 0: x = -x
                if x > 1: x = 2 - x
                u[k] = min(max(x, 0.0), 1.0)
        p = de_unidad(u)
        t0 = time.time()
        try:
            m = metricas(correr(p))
        except Exception as exc:  # noqa: BLE001
            print(f"[{i}] falló: {exc}", flush=True)
            m = {"objetivo": 9.0}
        fila = {"iter": i, **p, **m, "segundos": round(time.time() - t0)}
        pd.DataFrame([fila]).to_csv(registro, mode="a", header=not registro.exists(), index=False)
        if mejor_j is None or m["objetivo"] < mejor_j:
            mejor_u, mejor_j = u, m["objetivo"]
        print(f"[{i}] J={m['objetivo']:.3f} KGEd={m.get('kge_diario', float('nan')):.3f} KGEm={m.get('kge_mensual', float('nan')):.3f} "
              f"mejor={mejor_j:.3f} ({fila['segundos']} s) " + " ".join(f"{k}={v:.3g}" for k, v in p.items()), flush=True)


if __name__ == "__main__":
    accion = sys.argv[1]
    if accion == "preparar":
        preparar()
    elif accion == "dds":
        dds(int(sys.argv[2]), int(sys.argv[3]) if len(sys.argv) > 3 else 1)
    elif accion == "evaluar":
        p = {**ORIGINAL, **json.loads(sys.argv[2])}
        t0 = time.time(); q = correr(p); m = metricas(q)
        q.to_csv(CAL / f"q_{sys.argv[3] if len(sys.argv) > 3 else 'prueba'}.csv", header=["q_m3s"], index_label="fecha")
        print(json.dumps({k: round(v, 3) for k, v in m.items()}), f"{time.time()-t0:.0f} s")
    elif accion == "produccion":
        a = sys.argv[2]
        pp = json.load(open(a))["parametros"] if a.endswith(".json") else json.loads(a)
        produccion({**ORIGINAL, **pp}, Path(sys.argv[3]).expanduser())
    elif accion == "validar":
        # Periodo independiente: forzantes de la corrida operativa (2019-10-24 en adelante; primer dato del forzante),
        # métricas desde 2022. Se corre con los parámetros dados y con los originales.
        fin = str(pd.to_datetime(xr.open_dataset(OPER / "vic/vic_inputs/forcing_2026.nc").time.values[-1]).date())
        p = {**ORIGINAL, **json.loads(sys.argv[2])}
        for nombre, pp in (("calibrado", p), ("original", ORIGINAL)):
            q = correr(pp, "2019-10-24", fin, OPER / "vic/vic_inputs")
            q.to_csv(CAL / f"q_val_{nombre}.csv", header=["q_m3s"], index_label="fecha")
            m = metricas(q, "2022-01-01", fin)
            print(nombre, json.dumps({k: round(v, 3) for k, v in m.items()}), flush=True)
