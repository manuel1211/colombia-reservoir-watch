"""Descarga incremental de series diarias de XM para los embalses del proyecto.

Guarda un CSV largo por métrica en data/xm/<metrica>.csv con columnas
fecha, nombre, valor. Cada corrida vuelve a pedir los últimos días
(XM corrige datos recientes) y reemplaza lo que ya existía en ese tramo.

Uso:
    python pipeline/xm_update.py                 # incremental
    python pipeline/xm_update.py --desde 2000-01-01   # recarga histórica
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
import time
import warnings
from pathlib import Path

import pandas as pd

warnings.filterwarnings("ignore")
from pydataxm.pydataxm import ReadDB  # noqa: E402

RAIZ = Path(__file__).resolve().parents[1]
DATOS = RAIZ / "data" / "xm"
INICIO_HISTORICO = dt.date(2000, 1, 1)
DIAS_REVISION = 10
DIAS_POR_TRAMO = 366   # pydataxm divide cada tramo en peticiones paralelas; tramos cortos evitan que XM corte la conexión
REINTENTOS = 4

# métrica XM -> entidad
METRICAS = {
    "VoluUtilDiarMasa": "Embalse",   # m3
    "CapaUtilDiarMasa": "Embalse",   # m3
    "VolTurbMasa": "Embalse",        # m3/día
    "VertMasa": "Embalse",           # m3/día
    "DescMasa": "Embalse",           # m3/día
    "AporCaudal": "Rio",             # m3/s
    "AporCaudalMediHist": "Rio",     # m3/s
}


def nombres_de_interes() -> tuple[set[str], set[str]]:
    cfg = json.loads((RAIZ / "config" / "embalses.json").read_text(encoding="utf-8"))
    embalses = {e["embalse_xm"] for e in cfg["embalses"] if e["embalse_xm"]}
    rios = {e["rio_xm"] for e in cfg["embalses"] if e["rio_xm"]}
    return embalses, rios


def pedir(api: ReadDB, metrica: str, entidad: str, desde: dt.date, hasta: dt.date) -> pd.DataFrame:
    """Pide el rango por tramos de un año, en serie y con reintentos; falla si un tramo no llega."""
    partes = []
    inicio = desde
    while inicio <= hasta:
        fin = min(hasta, inicio + dt.timedelta(days=DIAS_POR_TRAMO - 1))
        for intento in range(1, REINTENTOS + 1):
            try:
                df = api.request_data(metrica, entidad, inicio, fin)
                break
            except Exception as e:  # noqa: BLE001 - errores de red de aiohttp/asyncio
                if intento == REINTENTOS:
                    raise RuntimeError(f"{metrica} {inicio}..{fin}: sin respuesta de XM tras {REINTENTOS} intentos") from e
                print(f"{metrica} {inicio}..{fin}: intento {intento} falló ({type(e).__name__}); reintento")
                time.sleep(10 * intento)
        if df is not None and not df.empty:
            partes.append(df)
        inicio = fin + dt.timedelta(days=1)
        time.sleep(1)
    return pd.concat(partes) if partes else pd.DataFrame()


def actualizar(metrica: str, entidad: str, nombres: set[str], desde: dt.date | None, hasta: dt.date, api: ReadDB) -> int:
    ruta = DATOS / f"{metrica}.csv"
    previo = pd.read_csv(ruta, parse_dates=["fecha"]) if ruta.exists() else pd.DataFrame(columns=["fecha", "nombre", "valor"])
    if desde is None:
        if previo.empty:
            desde = INICIO_HISTORICO
        else:
            desde = previo["fecha"].max().date() - dt.timedelta(days=DIAS_REVISION)
    if desde > hasta:
        return 0
    df = pedir(api, metrica, entidad, desde, hasta)
    if df.empty:
        print(f"{metrica}: sin datos entre {desde} y {hasta}")
        return 0
    df = df[df["Name"].isin(nombres)].rename(columns={"Date": "fecha", "Name": "nombre", "Value": "valor"})
    df["fecha"] = pd.to_datetime(df["fecha"])
    df = df[["fecha", "nombre", "valor"]]
    previo = previo[(previo["fecha"] < pd.Timestamp(desde)) | (previo["fecha"] > pd.Timestamp(hasta))]
    total = pd.concat([previo, df]).drop_duplicates(["fecha", "nombre"], keep="last").sort_values(["nombre", "fecha"])
    total["fecha"] = pd.to_datetime(total["fecha"]).dt.strftime("%Y-%m-%d")
    total.to_csv(ruta, index=False)
    print(f"{metrica}: {len(df)} filas nuevas entre {desde} y {hasta}; total {len(total)}")
    return len(df)


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--desde", type=dt.date.fromisoformat, default=None)
    p.add_argument("--hasta", type=dt.date.fromisoformat, default=dt.date.today() - dt.timedelta(days=1))
    a = p.parse_args()
    DATOS.mkdir(parents=True, exist_ok=True)
    embalses, rios = nombres_de_interes()
    api = ReadDB()
    for metrica, entidad in METRICAS.items():
        nombres = embalses if entidad == "Embalse" else rios
        actualizar(metrica, entidad, nombres, a.desde, a.hasta, api)
    return 0


if __name__ == "__main__":
    sys.exit(main())
