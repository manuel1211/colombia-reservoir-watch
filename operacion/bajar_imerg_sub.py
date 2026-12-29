"""Descarga secuencial (IPv6) de recortes diarios de IMERG Late V07B desde GES DISC.

Los nombres coinciden con los que usa el parche de RAT (_gesdisc_subset_query),
para que RAT los lea desde IMERG_NC_CACHE sin volver a pedirlos.
Se corre en Windows porque GES DISC ha rechazado conexiones IPv4 desde WSL tras muchas peticiones; por IPv6 responde.
Uso: python bajar_imerg_sub.py AAAA-MM-DD AAAA-MM-DD lonmin,latmin,lonmax,latmax carpeta
"""
import datetime as dt, os, subprocess, sys, time

ini, fin, bbox, dest = dt.date.fromisoformat(sys.argv[1]), dt.date.fromisoformat(sys.argv[2]), sys.argv[3], sys.argv[4]
lonmin, latmin, lonmax, latmax = [float(v) for v in bbox.split(",")]
i0 = max(0, int((lonmin + 180) // 0.1)); i1 = min(3599, int((lonmax + 180) // 0.1))
j0 = max(0, int((latmin + 90) // 0.1)); j1 = min(1799, int((latmax + 90) // 0.1))
q = f"precipitation%5B0:0%5D%5B{i0}:{i1}%5D%5B{j0}:{j1}%5D,lat%5B{j0}:{j1}%5D,lon%5B{i0}:{i1}%5D,time"
tag = f".sub{i0}-{i1}_{j0}-{j1}"
netrc = os.path.expanduser("~/_netrc"); cj = os.path.join(dest, "..", "cookies.txt")
ok = falt = 0; d = ini
while d <= fin:
    # El nombre en caché usa siempre V07B (como el parche de RAT); en el servidor la versión cambia (V07C desde 2026-03-03).
    base = f"3B-DAY-L.MS.MRG.3IMERG.{d:%Y%m%d}-S000000-E235959.V07B.nc4"
    out = os.path.join(dest, base + tag)
    if not os.path.exists(out):
        for intento in range(3):
            for menor in "BCD":
                url = f"https://gpm1.gesdisc.eosdis.nasa.gov/opendap/GPM_L3/GPM_3IMERGDL.07/{d:%Y}/{d:%m}/{base.replace('V07B', 'V07' + menor)}.nc4?{q}"
                r = subprocess.run(["curl", "-6", "-s", "-f", "-L", "--max-time", "120", "--netrc-file", netrc,
                                    "-c", cj, "-b", cj, "-o", out + ".part", url])
                if r.returncode != 22:   # 22 = HTTP 4xx/5xx: probar la siguiente versión
                    break
            if r.returncode == 0:
                os.replace(out + ".part", out); ok += 1; break
            if r.returncode == 22:
                break   # no existe en ninguna versión: no reintentar
            time.sleep(20 * (intento + 1))
        else:
            falt += 1; print("falta", d, "curl", r.returncode, flush=True)
            if os.path.exists(out + ".part"): os.remove(out + ".part")
        time.sleep(0.5)
    d += dt.timedelta(days=1)
print(f"nuevos={ok} faltantes={falt} archivos={len([f for f in os.listdir(dest) if f.endswith(tag)])}", flush=True)
