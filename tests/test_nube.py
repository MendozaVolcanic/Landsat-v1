"""Máscara de nube desde QA_PIXEL. Correr: python -m pytest tests"""
import os
import sys
from datetime import datetime
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
os.environ.setdefault("USGS_USERNAME", "x")
os.environ.setdefault("USGS_M2M_TOKEN", "x")

import landsat_downloader as ld  # noqa: E402

SEIS = ["blue", "green", "red", "swir16", "swir22", "lwir11"]
DATOS = {"lat": -39.42, "lon": -71.94, "buffer_km": 2.5}


class ClienteFalso:
    """USGS sin red: una escena L2 y las bandas que se le indiquen."""

    def __init__(self, bandas):
        self.bandas, self.pedidas = bandas, []

    def scene_search(self, *a, dataset=None, **k):
        if dataset == ld.DATASET_L1:
            return []
        return [{"_date": "2026-12-20", "entityId": "E", "displayId": "LC09_L2SP_X"}]

    def get_band_urls(self, entity_id, dataset, bandas):
        self.pedidas.append(sorted(bandas))
        return {b: b for b in bandas if b in self.bandas}


@pytest.fixture
def correr(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "docs/landsat/Prueba").mkdir(parents=True)

    def banda(url, *a, **k):
        return np.full((8, 8), 1 << 3 if url == "qa" else 12000, np.float32)
    monkeypatch.setattr(ld, "leer_banda", banda)

    def una(cliente):
        ld.procesar_volcan("Prueba", DATOS, cliente, datetime(2026, 12, 1), datetime(2026, 12, 25), [5])
        return sorted(p.name[11:-4] for p in (tmp_path / "docs/landsat/Prueba").glob("*.png"))
    return una


def test_qa_a_nube():
    # Bits: 0 sin dato, 1 nube dilatada, 2 cirro, 3 nube, 6 despejado
    qa = np.array([1, 1 << 3, 1 << 1, 1 << 2, 1 << 6, (1 << 3) | (1 << 2)])
    assert ld.qa_a_nube(qa).tolist() == [255, 1, 1, 2, 0, 1]


def test_escena_nueva_guarda_la_mascara(correr):
    assert correr(ClienteFalso(SEIS + ["qa"])) == ["NUBE", "RGB", "SWIR", "THERMAL"]
    assert np.array(Image.open("docs/landsat/Prueba/2026-12-20_NUBE.png")).tolist() == [[1] * 8] * 8


def test_sin_qa_la_imagen_se_publica_igual(correr):
    assert correr(ClienteFalso(SEIS)) == ["RGB", "SWIR", "THERMAL"]


def test_falta_una_banda_y_no_se_publica_aunque_haya_qa(correr):
    assert correr(ClienteFalso(SEIS[:5] + ["qa"])) == []


def test_imagen_ya_bajada_recupera_solo_su_mascara(correr):
    correr(ClienteFalso(SEIS))
    segundo = ClienteFalso(SEIS + ["qa"])
    assert "NUBE" in correr(segundo)
    assert segundo.pedidas == [["qa"]]
    tercero = ClienteFalso(SEIS + ["qa"])
    correr(tercero)
    assert tercero.pedidas == []
