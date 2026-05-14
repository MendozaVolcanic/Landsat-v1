# Landsat-v1 — Instrucciones del proyecto

Repositorio de imágenes Landsat 8/9 + dashboard interactivo + generación de timelapses y reportes PowerPoint para 43 volcanes activos de Chile.
Descarga automática vía GitHub Actions → Microsoft Planetary Computer.
Dashboard propio en `docs/index.html` (GitHub Pages).

## Arquitectura

```
Landsat-v1/
├── landsat_downloader.py    — Descarga Landsat 8/9 desde Planetary Computer (STAC API)
├── config_landsat.py        — Centroides de los 43 volcanes + buffers
├── timelapse_auto.py        — GIFs últimos 30 días (corre en cada workflow diario)
├── timelapse_generator.py   — GIFs con rango custom (workflows PPT) + cache MD5
├── gif_cache.py             — Cache por hash (volcán+tipo+fechas) en docs/.cache/index.json
├── gif_optimizer.py         — Compresión adaptativa; THERMAL=MAXCOVERAGE, RGB/SWIR=ADAPTIVE
├── ppt_generator.py         — PPT desde plantilla con timelapses RGB+SWIR + combinado vía ZIP
├── docs/
│   ├── index.html                              — Dashboard 4 modos
│   ├── plantillas/Cambios_morfologicos.pptx    — Plantilla PPT
│   ├── fechas_disponibles_landsat.json         — Índice consumido por el dashboard
│   ├── timelapses_landsat/<volcan>_<TIPO>.gif  — GIFs auto últimos 30 días
│   ├── landsat/<volcan>/<fecha>_<TIPO>.png     — PNGs por fecha
│   ├── landsat/<volcan>/timelapses_ppt/        — Cache GIFs para PPT
│   └── landsat/<volcan>/reportes/              — PPTs individuales
└── .github/workflows/
    ├── landsat.yml          — Descarga 2x/día + timelapse_auto
    ├── ppt_individual.yml   — PPT manual de un volcán
    └── ppt_completo.yml     — PPT de los 43 + subida a Releases
```

## Composites generados

Por cada volcán × fecha se generan 3 PNGs:
- `<fecha>_RGB.png` — B4-B3-B2 color natural
- `<fecha>_SWIR.png` — B7-B6-B4 anomalías térmicas intensas
- `<fecha>_THERMAL.png` — B10 TIRS temperatura superficial (-20°C → 80°C)

## Reglas

- **Escala 30m/px** para RGB/SWIR, **100m nativa resampleada a 30m** para THERMAL
- **Formato fecha**: `YYYY-MM-DD` estricto (todo el sistema parsea así)
- **Nombres de volcanes**: deben coincidir EXACTAMENTE entre `config_landsat.py`, `docs/index.html` (VOLCANES_DATA) y los workflows
- **THERMAL en GIFs**: SIEMPRE usar `Image.Quantize.MAXCOVERAGE` (no ADAPTIVE) — verificado que ADAPTIVE descarta píxeles rojos rare de anomalía térmica (0/44 vs 44/44 preservados)
- **PPT**: usa pareja RGB + SWIR (no THERMAL). La plantilla `Cambios_morfologicos.pptx` busca textos "color verdadero" (RGB) y "falso color" (SWIR)
- **PPT combinado**: se sube a GitHub Release tag `landsat-ppt-completo` y se borra del filesystem antes del commit (archivos grandes)
- **Dashboard JS**: usar `document.createElement` + `el.textContent` para datos del usuario; NUNCA `el.innerHTML = \`...${variable}...\`` (security hook bloquea esto)
- **Si agregás un volcán nuevo**: actualizar `config_landsat.py`, `docs/index.html` VOLCANES_DATA, y los `options` del dropdown en `.github/workflows/ppt_individual.yml`

## Dependencia con dashboard propio

URLs servidas desde GitHub Pages:
- JSON: `mendozavolcanic.github.io/Landsat-v1/fechas_disponibles_landsat.json`
- PNGs: `.../landsat/<volcan>/<fecha>_<TIPO>.png`
- GIFs auto: `.../timelapses_landsat/<volcan>_<TIPO>.gif`

Metadatos consumidos desde `raw.githubusercontent.com/MendozaVolcanic/Landsat-v1/master/docs/landsat/<volcan>/metadata.csv` (columna clave: `cloud_cover`, no `cobertura_nubosa`).

## Skills a usar proactivamente

- **`python-pro`** — scripts Python (async, type hints, retry logic)
- **`systematic-debugging`** — fallos de Planetary Computer / STAC / PIL / python-pptx
- **`verification-before-completion`** — validar que los 3 PNG/GIF se generan antes de marcar OK
- **`github-actions-templates`** — workflows de descarga y PPT
- **`test-driven-development`** — antes de tocar lógica de composites o cache
- **`anthropic-skills:pptx`** — modificaciones a `ppt_generator.py` o a la plantilla
- **`playwright-expert`** — tests E2E del dashboard si se requieren

Ver `../../CLAUDE.md` para reglas globales del repositorio.
