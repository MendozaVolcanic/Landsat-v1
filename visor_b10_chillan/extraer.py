"""Extrae de cada .tar Landsat L2SP solo lo necesario para el visor de banda 10
(ST_B10, QA_PIXEL, ST_QA y MTL) y lo recorta a una ventana alrededor del crater.

Por que recortar: cada escena completa pesa ~1 GB y el area de interes (shape
area.shp, ~350 m de lado) cabe en unos pocos pixeles; una ventana de 20 km basta
para dar contexto y ocupa menos de 1 MB por banda.

Uso: python -I extraer.py <carpeta_con_tars> <area.shp> <salida>
"""
import sys
import tarfile
from pathlib import Path

import geopandas as gpd
import rasterio
from rasterio.windows import from_bounds

MEDIA_VENTANA_M = 10_000
BANDAS = ("ST_B10.TIF", "QA_PIXEL.TIF", "ST_QA.TIF")


def main(carpeta: Path, shp: Path, salida: Path) -> None:
    area = gpd.read_file(shp)
    salida.mkdir(parents=True, exist_ok=True)
    for tar in sorted(carpeta.glob("L*_L2SP_*.tar")):
        escena = tar.name[:-4]
        dest = salida / escena
        dest.mkdir(exist_ok=True)
        with tarfile.open(tar) as t:
            miembros = {m.name: m for m in t.getmembers()}
            mtl = miembros[f"{escena}_MTL.txt"]
            (dest / mtl.name).write_bytes(t.extractfile(mtl).read())
            for banda in BANDAS:
                m = miembros[f"{escena}_{banda}"]
                with rasterio.open(t.extractfile(m)) as src:
                    c = area.to_crs(src.crs).geometry.unary_union.centroid
                    win = from_bounds(c.x - MEDIA_VENTANA_M, c.y - MEDIA_VENTANA_M,
                                      c.x + MEDIA_VENTANA_M, c.y + MEDIA_VENTANA_M,
                                      src.transform).round_offsets().round_lengths()
                    datos = src.read(1, window=win)
                    perfil = src.profile | {
                        "width": datos.shape[1], "height": datos.shape[0],
                        "transform": src.window_transform(win), "compress": "deflate",
                        "tiled": False,
                    }
                    perfil.pop("blockxsize", None)
                    perfil.pop("blockysize", None)
                with rasterio.open(dest / f"{escena}_{banda}", "w", **perfil) as dst:
                    dst.write(datos, 1)
        print("ok", escena)


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]))
