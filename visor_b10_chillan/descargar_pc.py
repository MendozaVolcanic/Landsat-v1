"""Descarga desde Microsoft Planetary Computer (copia libre del USGS Collection 2
nivel 2) solo una ventana de 20 km alrededor del crater, con todas las bandas
utiles, para las pasadas diurnas path 233 row 085.

Por que Planetary Computer: USGS exige cuenta EROS; AWS es "requester pays".
Planetary Computer entrega token anonimo y archivos COG, que se leen por ventana
sin bajar la escena de ~1 GB.

Uso: python -I descargar_pc.py <area.shp> <salida> <desde> <hasta>
"""
import json
import sys
import urllib.request as u
from pathlib import Path

import geopandas as gpd
import rasterio
from rasterio.windows import from_bounds

STAC = "https://planetarycomputer.microsoft.com/api/stac/v1/search"
TOKEN = "https://planetarycomputer.microsoft.com/api/sas/v1/token/landsat-c2-l2"
BANDAS = ["lwir11", "qa_pixel", "qa_radsat", "blue", "green", "red", "nir08", "swir16", "swir22"]
MEDIA_VENTANA_M = 10_000


def main(shp: Path, salida: Path, desde: str, hasta: str) -> None:
    area = gpd.read_file(shp)
    c4326 = area.to_crs(4326).geometry.union_all().centroid
    q = {"collections": ["landsat-c2-l2"], "limit": 100,
         "intersects": {"type": "Point", "coordinates": [c4326.x, c4326.y]},
         "datetime": f"{desde}/{hasta}"}
    req = u.Request(STAC, json.dumps(q).encode(), {"Content-Type": "application/json"})
    items = [f for f in json.load(u.urlopen(req, timeout=60))["features"] if "_233085_" in f["id"]]
    sas = json.load(u.urlopen(TOKEN, timeout=30))["token"]
    for it in items:
        dest = salida / it["id"]
        if (dest / "listo").exists():
            continue
        dest.mkdir(parents=True, exist_ok=True)
        mtl = u.urlopen(it["assets"]["mtl.txt"]["href"] + "?" + sas, timeout=60).read()
        (dest / "MTL.txt").write_bytes(mtl)
        for b in BANDAS:
            with rasterio.open(it["assets"][b]["href"] + "?" + sas) as src:
                c = area.to_crs(src.crs).geometry.union_all().centroid
                win = from_bounds(c.x - MEDIA_VENTANA_M, c.y - MEDIA_VENTANA_M,
                                  c.x + MEDIA_VENTANA_M, c.y + MEDIA_VENTANA_M,
                                  src.transform).round_offsets().round_lengths()
                datos = src.read(1, window=win)
                perfil = {"driver": "GTiff", "dtype": datos.dtype, "count": 1,
                          "width": datos.shape[1], "height": datos.shape[0], "crs": src.crs,
                          "transform": src.window_transform(win), "nodata": src.nodata,
                          "compress": "deflate"}
            with rasterio.open(dest / f"{b}.tif", "w", **perfil) as dst:
                dst.write(datos, 1)
        (dest / "listo").write_text("ok")
        print("ok", it["id"])


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3], sys.argv[4])
