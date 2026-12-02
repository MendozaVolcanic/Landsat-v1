"""Genera visor_interactivo.html: mapa Leaflet sobre Nevados de Chillan con, por
fecha, temperatura de superficie (banda 10), color natural, falso color SWIR e
indice de puntos calientes tipo NHI.

Fisica, en corto:
- Banda 10 (10,9 um): emision termica de la superficie; da temperatura, pero a
  100 m nativos un foco pequeno se mezcla con el entorno frio.
- SWIR 1,6 y 2,2 um (bandas 6 y 7, 30 m): a temperatura ambiente solo reflejan
  sol; un cuerpo a cientos de grados emite tanto en SWIR que domina la senal.
  Por eso el falso color 7-6-5 hace brillar en rojo/amarillo lo muy caliente.
- Se probo un indice automatico de puntos calientes tipo NHI (Marchese et al.
  2019) con reflectancia de superficie: nubes, hielo y suelo desnudo daban
  falsos positivos masivos (146 mil pixeles el 7-sep, sin actividad). El NHI
  necesita radiancia a tope de atmosfera (nivel 1); queda fuera de este visor.

Datos: datos_pc/ (descargar_pc.py). La fecha 2026-11-10 no esta en Planetary
Computer; para ella solo hay banda 10 desde datos/ (extraer.py).
Uso: python -I generar_interactivo.py
"""
import base64
import io
import json
import re
from pathlib import Path

import geopandas as gpd
import numpy as np
import rasterio
from PIL import Image
from rasterio.features import geometry_mask
from rasterio.warp import Resampling, calculate_default_transform, reproject, transform_bounds

AQUI = Path(__file__).parent
MEDIA_M = 6_000
DST = "EPSG:3857"


def coef(mtl, clave):
    return float(re.search(rf"{clave}\s*=\s*([-+\d.eE]+)", mtl).group(1))


def leer_ventana(ruta, centro):
    with rasterio.open(ruta) as s:
        w = rasterio.windows.from_bounds(centro.x - MEDIA_M, centro.y - MEDIA_M,
                                         centro.x + MEDIA_M, centro.y + MEDIA_M,
                                         s.transform).round_offsets().round_lengths()
        return s.read(1, window=w), s.window_transform(w), s.crs


class Grilla:
    """Reproyecta todas las capas de una fecha a una misma grilla Web Mercator."""

    def __init__(self, crs, tr, shape):
        self.src_crs, self.src_tr = crs, tr
        b = rasterio.transform.array_bounds(shape[0], shape[1], tr)
        self.tr, self.w, self.h = calculate_default_transform(crs, DST, shape[1], shape[0], *b)
        self.bounds_ll = transform_bounds(crs, "EPSG:4326", *b)

    def a(self, arr, nearest=True):
        out = np.full((self.h, self.w), np.nan, "float32")
        reproject(arr.astype("float32"), out, src_transform=self.src_tr, src_crs=self.src_crs,
                  dst_transform=self.tr, dst_crs=DST, src_nodata=np.nan, dst_nodata=np.nan,
                  resampling=Resampling.nearest if nearest else Resampling.bilinear)
        return out


def png_rgb(r, g, b, lo, hi, gamma=1.0):
    def est(x, a, z):
        return np.clip((x - a) / (z - a), 0, 1) ** gamma
    rgb = np.dstack([est(r, lo[0], hi[0]), est(g, lo[1], hi[1]), est(b, lo[2], hi[2])])
    alfa = ~np.isnan(r)
    img = np.dstack([np.nan_to_num(rgb) * 255, alfa * 255]).astype("uint8")
    buf = io.BytesIO()
    Image.fromarray(img, "RGBA").save(buf, "PNG", optimize=True)
    return base64.b64encode(buf.getvalue()).decode()


def png_mask(m, color):
    img = np.zeros(m.shape + (4,), "uint8")
    img[m] = color
    buf = io.BytesIO()
    Image.fromarray(img, "RGBA").save(buf, "PNG", optimize=True)
    return base64.b64encode(buf.getvalue()).decode()


def procesar(fecha, sat, mtl, rutas, area):
    with rasterio.open(rutas["lwir11"]) as s:
        crs = s.crs
    centro = area.to_crs(crs).geometry.union_all().centroid
    dn, tr, _ = leer_ventana(rutas["lwir11"], centro)
    g = Grilla(crs, tr, dn.shape)
    t = dn * coef(mtl, "TEMPERATURE_MULT_BAND_ST_B10") + coef(mtl, "TEMPERATURE_ADD_BAND_ST_B10") - 273.15
    t[dn == 0] = np.nan
    qa = leer_ventana(rutas["qa_pixel"], centro)[0]
    dentro = ~geometry_mask(area.to_crs(crs).geometry, dn.shape, tr, all_touched=True)
    v = t[dentro]
    tm = g.a(t)
    reg = {"fecha": fecha, "satelite": sat, "bounds": [[g.bounds_ll[1], g.bounds_ll[0]], [g.bounds_ll[3], g.bounds_ll[2]]],
           "ancho": g.w, "alto": g.h,
           "temp": base64.b64encode(np.where(np.isnan(tm), -32768, np.round(tm * 10)).astype("<i2").tobytes()).decode(),
           "tmax": round(float(np.nanmax(v)), 1), "tmed": round(float(np.nanmean(v)), 1),
           "qa_nube": round(100 * float(((qa & 0b11110) > 0)[dentro].mean())),
           "nube_escena": coef(mtl, "CLOUD_COVER"), "hora": re.search(r'SCENE_CENTER_TIME = "(\d\d:\d\d)', mtl).group(1)}
    if "swir22" not in rutas:
        return reg
    sr = {}
    for b, n in [("blue", 2), ("green", 3), ("red", 4), ("nir08", 5), ("swir16", 6), ("swir22", 7)]:
        x = leer_ventana(rutas[b], centro)[0].astype("float32")
        r = x * coef(mtl, f"REFLECTANCE_MULT_BAND_{n}") + coef(mtl, f"REFLECTANCE_ADD_BAND_{n}")
        r[x == 0] = np.nan
        sr[n] = r
    regA = {k: g.a(v_) for k, v_ in {"r": sr[4], "g": sr[3], "b": sr[2], "s7": sr[7], "s6": sr[6], "n5": sr[5]}.items()}
    reg["rgb"] = png_rgb(regA["r"], regA["g"], regA["b"], (0, 0, 0), (1.0, 1.0, 1.0), gamma=0.5)
    reg["swir"] = png_rgb(regA["s7"], regA["s6"], regA["n5"], (0, 0, 0), (0.6, 0.6, 0.6))
    return reg


def main():
    area = gpd.read_file(AQUI / "shape" / "area.shp")
    regs = []
    for d in sorted((AQUI / "datos_pc").iterdir()):
        if d.name.startswith("LC09_L2SP_233085_20260830"):
            continue  # antes de septiembre
        mtl = (d / "MTL.txt").read_text()
        rutas = {p.stem: p for p in d.glob("*.tif")}
        regs.append(procesar(re.search(r"DATE_ACQUIRED = (\S+)", mtl).group(1), "Landsat " + d.name[3], mtl, rutas, area))
    loc = next((AQUI / "datos").glob("LC08_L2SP_233085_20261110_*"))
    mtl = next(loc.glob("*_MTL.txt")).read_text()
    regs.append(procesar("2026-11-10", "Landsat 8", mtl, {"lwir11": next(loc.glob("*ST_B10.TIF")),
                                                          "qa_pixel": next(loc.glob("*QA_PIXEL.TIF"))}, area))
    regs.sort(key=lambda r: r["fecha"])
    for r in regs:
        print(r["fecha"], r["tmax"], "swir" in r)
    geo = json.loads(area.to_crs(4326).to_json())
    html = (AQUI / "plantilla_interactivo.html").read_text(encoding="utf-8")
    html = html.replace("/*DATOS*/[]", json.dumps(regs)).replace("/*AREA*/{}", json.dumps(geo))
    (AQUI / "visor_interactivo.html").write_text(html, encoding="utf-8")


if __name__ == "__main__":
    main()
