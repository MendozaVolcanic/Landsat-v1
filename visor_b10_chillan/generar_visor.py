"""Genera visor.html (un solo archivo, imagenes embebidas) con la temperatura de
superficie de la banda 10 Landsat (producto L2 ST) sobre Nevados de Chillan.

Temperatura: K = DN * TEMPERATURE_MULT_BAND_ST_B10 + TEMPERATURE_ADD_BAND_ST_B10,
coeficientes leidos del MTL de cada escena. Validado contra
NChillan_LST_Celsius_20261119.tif (coincidencia exacta en el area).

Nubes: bits de QA_PIXEL (1 nube dilatada, 2 cirro, 3 nube, 4 sombra, 5 nieve).
La banda 10 no ve a traves de la nube: sobre una nube mide el tope de la nube.

Uso: python -I generar_visor.py
"""
import base64
import io
import json
import re
from pathlib import Path

import geopandas as gpd
import matplotlib
import numpy as np
import rasterio
from rasterio.features import geometry_mask

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

AQUI = Path(__file__).parent
VMIN, VMAX = -20.0, 60.0  # misma escala para todas las fechas, comparables entre si
ZOOM_M = 1500


def coef(mtl: str, clave: str) -> float:
    return float(re.search(rf"{clave}\s*=\s*([-\d.]+)", mtl).group(1))


def png(arr, extent, geoms, titulo) -> str:
    fig, ax = plt.subplots(figsize=(5, 5), dpi=110)
    im = ax.imshow(arr, cmap="inferno", vmin=VMIN, vmax=VMAX, extent=extent,
                   interpolation="nearest")
    geoms.boundary.plot(ax=ax, color="cyan", linewidth=1.2)
    ax.set_title(titulo, fontsize=9)
    ax.set_xticks([]); ax.set_yticks([])
    fig.colorbar(im, ax=ax, fraction=0.046, label="°C")
    buf = io.BytesIO()
    fig.savefig(buf, format="png", bbox_inches="tight")
    plt.close(fig)
    return base64.b64encode(buf.getvalue()).decode()


def main() -> None:
    area = gpd.read_file(AQUI / "shape" / "area.shp")
    filas = []
    for d in sorted((AQUI / "datos").iterdir(), key=lambda p: p.name.split("_")[3]):
        esc = d.name
        mtl = (d / f"{esc}_MTL.txt").read_text()
        fecha = re.search(r"DATE_ACQUIRED = (\S+)", mtl).group(1)
        hora = re.search(r'SCENE_CENTER_TIME = "(\d\d:\d\d)', mtl).group(1)
        with rasterio.open(d / f"{esc}_ST_B10.TIF") as s:
            dn = s.read(1).astype(float)
            tr, crs = s.transform, s.crs
            b = s.bounds
        qa = rasterio.open(d / f"{esc}_QA_PIXEL.TIF").read(1)
        t = dn * coef(mtl, "TEMPERATURE_MULT_BAND_ST_B10") + coef(mtl, "TEMPERATURE_ADD_BAND_ST_B10") - 273.15
        t[dn == 0] = np.nan
        geoms = area.to_crs(crs)
        dentro = ~geometry_mask(geoms.geometry, t.shape, tr, all_touched=True)
        nube = (qa & 0b0011110) > 0  # bits 1-4
        nieve = (qa & 0b0100000) > 0
        v = t[dentro]
        c = geoms.geometry.union_all().centroid
        zona = (np.abs(np.arange(t.shape[1]) * tr.a + tr.c - c.x) <= ZOOM_M)
        zfila = (np.abs(np.arange(t.shape[0]) * tr.e + tr.f - c.y) <= ZOOM_M)
        zt = t[np.ix_(zfila, zona)]
        ext_z = [c.x - ZOOM_M, c.x + ZOOM_M, c.y - ZOOM_M, c.y + ZOOM_M]
        filas.append({
            "escena": esc, "fecha": fecha, "hora": hora + " UTC",
            "satelite": "Landsat " + esc[3],
            "tmax": round(float(np.nanmax(v)), 1), "tmed": round(float(np.nanmean(v)), 1),
            "tmin": round(float(np.nanmin(v)), 1),
            "nube_area": round(100 * float(nube[dentro].mean())),
            "nieve_area": round(100 * float(nieve[dentro].mean())),
            "nube_escena": coef(mtl, "CLOUD_COVER"),
            "img_ctx": png(t, [b.left, b.right, b.bottom, b.top], geoms, f"{fecha}  ventana 20 km"),
            "img_zoom": png(zt, ext_z, geoms, f"{fecha}  zoom 3 km"),
        })
        print(fecha, filas[-1]["tmax"], filas[-1]["nube_area"])
    html = (AQUI / "plantilla.html").read_text(encoding="utf-8")
    html = html.replace("/*DATOS*/[]", json.dumps(filas))
    html = html.replace("/*ESCALA*/", f"{VMIN:.0f} a {VMAX:.0f} °C")
    (AQUI / "visor.html").write_text(html, encoding="utf-8")


if __name__ == "__main__":
    main()
