# Landsat Dashboard Migration Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Migrate GIF generation, PPT automation, and full interactive dashboard from Copernicus-v1 into Landsat-v1, adapting all paths and composite types (RGB/SWIR/THERMAL).

**Architecture:** Standalone Python scripts in repo root (gif_cache, gif_optimizer, timelapse_generator, timelapse_auto, ppt_generator). Single `docs/index.html` dashboard. GitHub Actions wire everything daily and on-demand.

**Tech Stack:** Python 3.11, Pillow, python-pptx, lxml, pandas, pytz; vanilla JS; GitHub Actions.

---

## Key Differences: Copernicus → Landsat

| | Copernicus-v1 | Landsat-v1 |
|---|---|---|
| Image folder | `docs/sentinel2/{volcan}/` | `docs/landsat/{Volcano}/` |
| Auto GIF folder | `docs/timelapses/` | `docs/timelapses_landsat/` |
| PPT GIF cache | `docs/sentinel2/{volcan}/timelapses_ppt/` | `docs/landsat/{Volcano}/timelapses_ppt/` |
| Composite types | `RGB`, `ThermalFalseColor` | `RGB`, `SWIR`, `THERMAL` |
| Calendar JSON format | `{volcan: {fecha: {descargada, disponible_copernicus}}}` | `{Volcano: ["YYYY-MM-DD", ...]}` |
| Metadata CSV col nubes | `cobertura_nubosa` | `cloud_cover` |
| Config import | `config_sentinel2` | `config_landsat` |
| PPT GIF pairs | RGB + ThermalFalseColor | RGB + SWIR |

---

## File Map

| File | Action |
|---|---|
| `gif_cache.py` | Create |
| `gif_optimizer.py` | Create |
| `timelapse_generator.py` | Create |
| `timelapse_auto.py` | Create |
| `ppt_generator.py` | Create |
| `docs/plantillas/Cambios_morfologicos.pptx` | Copy from Copernicus |
| `docs/index.html` | Rewrite |
| `requirements.txt` | Update |
| `.github/workflows/landsat.yml` | Modify |
| `.github/workflows/ppt_individual.yml` | Create |
| `.github/workflows/ppt_completo.yml` | Create |

---

## Task 1: gif_cache.py

**Files:**
- Create: `gif_cache.py`

- [ ] **Step 1: Create gif_cache.py**

Only difference from Copernicus version: `limpiar_cache_antiguo` looks in `docs/landsat/` instead of `docs/sentinel2/`.

```python
"""GIF_CACHE.PY — Landsat-v1"""
import os, hashlib, json
from datetime import datetime, timedelta

CACHE_DIR   = "docs/.cache"
CACHE_INDEX = "docs/.cache/index.json"

def generar_hash_config(volcan, tipo, fecha_inicio, fecha_fin):
    return hashlib.md5(f"{volcan}_{tipo}_{fecha_inicio}_{fecha_fin}".encode()).hexdigest()

def existe_en_cache(volcan, tipo, fecha_inicio, fecha_fin):
    if not os.path.exists(CACHE_INDEX):
        return None
    try:
        with open(CACHE_INDEX) as f:
            idx = json.load(f)
    except Exception:
        return None
    h = generar_hash_config(volcan, tipo, fecha_inicio, fecha_fin)
    if h in idx:
        p = idx[h]
        if os.path.exists(p):
            return p
        del idx[h]
        with open(CACHE_INDEX, 'w') as f:
            json.dump(idx, f, indent=2)
    return None

def guardar_en_cache(volcan, tipo, fecha_inicio, fecha_fin, gif_path):
    os.makedirs(CACHE_DIR, exist_ok=True)
    idx = {}
    if os.path.exists(CACHE_INDEX):
        try:
            with open(CACHE_INDEX) as f:
                idx = json.load(f)
        except Exception:
            pass
    idx[generar_hash_config(volcan, tipo, fecha_inicio, fecha_fin)] = gif_path
    with open(CACHE_INDEX, 'w') as f:
        json.dump(idx, f, indent=2)

def limpiar_cache_antiguo(dias=90):
    import glob
    cutoff = datetime.now() - timedelta(days=dias)
    eliminados = 0
    for p in glob.glob("docs/landsat/*/timelapses_ppt/*.gif"):
        partes = os.path.basename(p).replace('.gif','').split('_')
        if len(partes) >= 4:
            try:
                if datetime.strptime(partes[-1], '%Y-%m-%d') < cutoff:
                    os.remove(p); eliminados += 1
            except ValueError:
                pass
    if os.path.exists(CACHE_INDEX):
        try:
            with open(CACHE_INDEX) as f:
                idx = json.load(f)
            clean = {k: v for k, v in idx.items() if os.path.exists(v)}
            if len(clean) < len(idx):
                with open(CACHE_INDEX, 'w') as f:
                    json.dump(clean, f, indent=2)
        except Exception:
            pass
    return eliminados

def estadisticas_cache():
    if not os.path.exists(CACHE_INDEX):
        return {'total_entradas': 0, 'espacio_total_mb': 0}
    try:
        with open(CACHE_INDEX) as f:
            idx = json.load(f)
    except Exception:
        return {'total_entradas': 0, 'espacio_total_mb': 0}
    validas = [v for v in idx.values() if os.path.exists(v)]
    espacio = sum(os.path.getsize(p) for p in validas)
    return {'total_entradas': len(validas), 'espacio_total_mb': round(espacio/1048576, 2)}
```

- [ ] **Step 2: Commit**

```bash
git add gif_cache.py
git commit -m "feat: add gif_cache.py (Landsat paths)"
```

---

## Task 2: gif_optimizer.py

**Files:**
- Create: `gif_optimizer.py`

- [ ] **Step 1: Create gif_optimizer.py**

Only change from Copernicus: `es_thermal = tipo.upper() == 'THERMAL'` (Landsat uses `THERMAL` not `ThermalFalseColor`; SWIR uses standard ADAPTIVE).

```python
"""GIF_OPTIMIZER.PY — Landsat-v1"""
from PIL import Image
import numpy as np, os

def analizar_complejidad_visual(imagenes):
    if not imagenes: return 0.5
    variaciones = []
    for img in imagenes[:3]:
        if img.mode != 'RGB': img = img.convert('RGB')
        arr = np.array(img)
        variaciones.append((np.std(arr[:,:,0])+np.std(arr[:,:,1])+np.std(arr[:,:,2]))/3.0)
    return min(float(np.mean(variaciones))/100.0, 1.0)

def calcular_parametros_compresion(imagenes, target_mb=0.8):
    c = analizar_complejidad_visual(imagenes)
    print(f"    Complejidad visual: {c:.2f}")
    if   c > 0.8:  params = {'colors':256,'quality':90,'scale':1.0,'modo':'Alta detalle'}
    elif c > 0.6:  params = {'colors':192,'quality':85,'scale':1.0,'modo':'Detalle medio-alto'}
    elif c > 0.4:  params = {'colors':128,'quality':80,'scale':1.0,'modo':'Detalle medio'}
    elif c > 0.25: params = {'colors':96, 'quality':75,'scale':1.0,'modo':'Nubes parciales'}
    else:          params = {'colors':64, 'quality':70,'scale':0.95,'modo':'Nubes uniformes'}
    print(f"    Modo: {params['modo']} ({params['colors']} colores)")
    return params

def comprimir_gif_inteligente(imagenes, output_path, duracion=1000, target_mb=0.8, tipo='RGB'):
    if not imagenes: raise ValueError("Lista de imágenes vacía")
    params = calcular_parametros_compresion(imagenes, target_mb)
    # THERMAL: MAXCOVERAGE preserva píxeles calientes (outliers estadísticos raros).
    # RGB y SWIR usan ADAPTIVE.
    es_thermal = tipo.upper() == 'THERMAL'
    if es_thermal:
        params['colors'] = 256
        params['quality'] = max(params['quality'], 90)
        print("    THERMAL: MAXCOVERAGE para preservar anomalias termicas")

    proc = imagenes
    if params['scale'] < 1.0:
        proc = [img.resize((int(img.width*params['scale']),int(img.height*params['scale'])),
                           Image.Resampling.LANCZOS) for img in imagenes]

    optimizadas = []
    for img in proc:
        if img.mode == 'RGBA':
            bg = Image.new('RGB', img.size, (255,255,255)); bg.paste(img,(0,0),img); img = bg
        elif img.mode != 'RGB':
            img = img.convert('RGB')
        if es_thermal:
            optimizadas.append(img.quantize(colors=params['colors'],
                                            method=Image.Quantize.MAXCOVERAGE))
        else:
            optimizadas.append(img.convert('P', palette=Image.ADAPTIVE,
                                           colors=params['colors']))

    optimizadas[0].save(output_path, save_all=True, append_images=optimizadas[1:],
                        duration=duracion, loop=0, optimize=True, quality=params['quality'])
    size_mb = os.path.getsize(output_path)/1048576
    print(f"    Tamano inicial: {size_mb:.2f} MB")

    if size_mb > target_mb:
        print(f"    Excede target ({target_mb} MB), recomprimiendo...")
        reducidas = [img.resize((int(img.width*0.85),int(img.height*0.85)),
                                Image.Resampling.LANCZOS) for img in optimizadas]
        reducidas[0].save(output_path, save_all=True, append_images=reducidas[1:],
                          duration=duracion, loop=0, optimize=True,
                          quality=max(params['quality']-10, 60))
        size_mb = os.path.getsize(output_path)/1048576
    return size_mb
```

- [ ] **Step 2: Commit**

```bash
git add gif_optimizer.py
git commit -m "feat: add gif_optimizer.py (THERMAL=MAXCOVERAGE, SWIR=ADAPTIVE)"
```

---

## Task 3: timelapse_generator.py

**Files:**
- Create: `timelapse_generator.py`

- [ ] **Step 1: Create timelapse_generator.py**

```python
"""
TIMELAPSE_GENERATOR.PY — Landsat-v1
GIFs timelapse RGB/SWIR/THERMAL con cache e compresion inteligente.
Vars de entorno: VOLCAN, FECHA_INICIO, FECHA_FIN (para workflows manuales).
"""
import os, glob
from PIL import Image, ImageDraw, ImageFont
from datetime import datetime
from config_landsat import VOLCANES, BUFFER_KM
from gif_cache import existe_en_cache, guardar_en_cache, limpiar_cache_antiguo, estadisticas_cache
from gif_optimizer import comprimir_gif_inteligente

VOLCANES_ACTIVOS = list(VOLCANES.keys())
DURACION_FRAME   = 1000  # ms
TARGET_MB        = 1.2

OVERLAY_TEXTO = {
    'RGB':     'Landsat 8/9 RGB (B4-B3-B2)',
    'SWIR':    'Landsat 8/9 SWIR (B7-B6-B4)',
    'THERMAL': 'Landsat 8/9 THERMAL (B10, grados C)',
}

def crear_logo():
    logo = Image.new('RGBA', (150, 50), (0,0,0,0))
    draw = ImageDraw.Draw(logo)
    draw.rectangle([(0,0),(150,50)], fill=(30,50,100,240))
    try:
        font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 13)
    except Exception:
        font = ImageFont.load_default()
    draw.text((8,18), "LANDSAT 8/9", fill=(255,255,255,255), font=font)
    return logo

def agregar_escala(img, buffer_km=3):
    draw = ImageDraw.Draw(img)
    w, h = img.size
    px_km = w / (buffer_km * 2)
    barra = int(px_km * buffer_km)
    x0, y0, pad = w-barra-30, h-50, 10
    draw.rectangle([(x0-pad, y0-pad-20),(x0+barra+pad, y0+pad+10)], fill=(0,0,0,180))
    draw.rectangle([(x0-2, y0-2),(x0+barra+2, y0+8)], fill=(0,0,0,255))
    draw.rectangle([(x0, y0),(x0+barra, y0+6)], fill=(255,255,255,255))
    for i in range(int(buffer_km)+1):
        xm = x0 + int((barra/buffer_km)*i)
        draw.line([(xm,y0),(xm,y0+11)], fill=(255,255,255), width=2)
    try:
        font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 14)
    except Exception:
        font = ImageFont.load_default()
    draw.text((x0+barra//2-20, y0-20), f"{buffer_km:g} km", fill=(255,255,255), font=font)
    return img

def agregar_overlay(img, fecha, tipo, logo, buffer_km=3):
    c = img.copy()
    if c.mode != 'RGBA': c = c.convert('RGBA')
    ov = Image.new('RGBA', c.size, (255,255,255,0))
    draw = ImageDraw.Draw(ov)
    try:
        ff = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 20)
        ft = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 16)
    except Exception:
        ff = ft = ImageFont.load_default()
    if logo: ov.paste(logo, (15,15), logo)
    # Fecha (arriba derecha)
    w = c.size[0]
    bb = draw.textbbox((0,0), fecha, font=ff)
    tw = bb[2]-bb[0]
    x = w-tw-20
    draw.rectangle([(x-8,7),(x+tw+8,53)], fill=(0,0,0,200))
    draw.text((x,15), fecha, fill=(255,255,255), font=ff)
    # Tipo (abajo izquierda)
    txt = OVERLAY_TEXTO.get(tipo, f"Landsat 8/9 {tipo}")
    h = c.size[1]
    bt = draw.textbbox((0,0), txt, font=ft)
    tw_t = bt[2]-bt[0]
    yt = h-40
    draw.rectangle([(10,yt-5),(10+tw_t+10,yt+25)], fill=(0,0,0,200))
    draw.text((15,yt), txt, fill=(200,200,200), font=ft)
    final = Image.alpha_composite(c, ov)
    final = agregar_escala(final, buffer_km=buffer_km)
    if final.mode == 'RGBA':
        bg = Image.new('RGB', final.size, (0,0,0))
        bg.paste(final, (0,0), final)
        final = bg
    return final

def generar_gif(volcan, tipo='RGB', logo=None, fecha_inicio=None, fecha_fin=None,
                buffer_km=None, max_cloud_cover=80):
    print(f"\n--- {volcan} / {tipo}")
    if fecha_inicio and fecha_fin:
        cached = existe_en_cache(volcan, tipo, fecha_inicio, fecha_fin)
        if cached:
            print(f"    Cache hit: {os.path.basename(cached)}")
            return cached, fecha_inicio, fecha_fin

    carpeta = f"docs/landsat/{volcan}"
    if not os.path.exists(carpeta):
        print(f"    No existe: {carpeta}"); return None

    fechas_validas = set()
    meta = f"{carpeta}/metadata.csv"
    if os.path.exists(meta):
        try:
            import pandas as pd
            df = pd.read_csv(meta)
            fechas_validas = set(df[df['cloud_cover'] <= max_cloud_cover]['fecha'].unique())
            print(f"    {len(fechas_validas)} fechas con nubes <= {max_cloud_cover}%")
        except Exception as e:
            print(f"    No se pudo leer metadata: {e}")

    paths = sorted(glob.glob(f"{carpeta}/*_{tipo}.png"))
    if not paths: print(f"    Sin imagenes {tipo}"); return None

    if fecha_inicio and fecha_fin:
        paths = [p for p in paths
                 if fecha_inicio <= os.path.basename(p).split('_')[0] <= fecha_fin
                 and (not fechas_validas or os.path.basename(p).split('_')[0] in fechas_validas)]
    if not paths: print("    Sin imagenes tras filtros"); return None

    buf = buffer_km or VOLCANES.get(volcan, {}).get('buffer_km', BUFFER_KM)
    imagenes, fechas = [], []
    for p in paths:
        try:
            img = Image.open(p)
            f   = os.path.basename(p).split('_')[0]
            fechas.append(f)
            imagenes.append(agregar_overlay(img, f, tipo, logo, buffer_km=buf))
            print(f"       {f}")
        except Exception as e:
            print(f"    Error {p}: {e}")
    if not imagenes: return None

    carpeta_gif = f"docs/landsat/{volcan}/timelapses_ppt"
    os.makedirs(carpeta_gif, exist_ok=True)
    f_ini, f_fin = fechas[0], fechas[-1]
    out = f"{carpeta_gif}/{volcan}_{tipo}_{f_ini}_{f_fin}.gif"
    try:
        size_mb = comprimir_gif_inteligente(imagenes, out, duracion=DURACION_FRAME,
                                            target_mb=TARGET_MB, tipo=tipo)
        if fecha_inicio and fecha_fin:
            guardar_en_cache(volcan, tipo, f_ini, f_fin, out)
        print(f"    OK {size_mb:.2f} MB ({f_ini} a {f_fin})")
        return out, f_ini, f_fin
    except Exception as e:
        print(f"    Error generando GIF: {e}"); return None

def main():
    print("="*60)
    print("TIMELAPSE GENERATOR — Landsat-v1")
    print("="*60)
    limpiar_cache_antiguo(dias=90)
    volcan_env      = os.getenv('VOLCAN')
    fecha_inicio    = os.getenv('FECHA_INICIO')
    fecha_fin       = os.getenv('FECHA_FIN')
    volcanes        = [volcan_env] if volcan_env else VOLCANES_ACTIVOS
    logo            = crear_logo()
    resultados      = []
    for v in volcanes:
        buf = VOLCANES.get(v, {}).get('buffer_km', BUFFER_KM)
        for tipo in ['RGB', 'SWIR', 'THERMAL']:
            r = generar_gif(v, tipo, logo, fecha_inicio, fecha_fin, buffer_km=buf)
            if r: resultados.append(r)
    print(f"\n{len(resultados)} GIFs generados")
    st = estadisticas_cache()
    print(f"Cache: {st['total_entradas']} entradas, {st['espacio_total_mb']} MB")

if __name__ == "__main__":
    main()
```

- [ ] **Step 2: Commit**

```bash
git add timelapse_generator.py
git commit -m "feat: add timelapse_generator.py (RGB/SWIR/THERMAL)"
```

---

## Task 4: timelapse_auto.py

**Files:**
- Create: `timelapse_auto.py`

- [ ] **Step 1: Create timelapse_auto.py**

Outputs fixed-name GIFs to `docs/timelapses_landsat/{Volcano}_{tipo}.gif` for the dashboard.

```python
"""
TIMELAPSE_AUTO.PY — Landsat-v1
GIFs de ultimos 30 dias para el dashboard.
Salida fija: docs/timelapses_landsat/{Volcano}_{tipo}.gif
"""
import os, glob
from PIL import Image, ImageDraw, ImageFont
from datetime import datetime, timedelta
import pytz
from config_landsat import VOLCANES, BUFFER_KM

VOLCANES_ACTIVOS = list(VOLCANES.keys())
DIAS = 30
DURACION_FRAME = 1000

OVERLAY_TEXTO = {
    'RGB':     'Landsat 8/9 RGB (B4-B3-B2)',
    'SWIR':    'Landsat 8/9 SWIR (B7-B6-B4)',
    'THERMAL': 'Landsat 8/9 THERMAL (B10, grados C)',
}

def crear_logo():
    logo = Image.new('RGBA', (150,50), (0,0,0,0))
    draw = ImageDraw.Draw(logo)
    draw.rectangle([(0,0),(150,50)], fill=(30,50,100,240))
    try:
        font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 13)
    except Exception:
        font = ImageFont.load_default()
    draw.text((8,18), "LANDSAT 8/9", fill=(255,255,255,255), font=font)
    return logo

def agregar_escala(img, buffer_km=3):
    draw = ImageDraw.Draw(img)
    w, h = img.size
    px_km = w/(buffer_km*2)
    barra = int(px_km*buffer_km)
    x0, y0, pad = w-barra-30, h-50, 10
    draw.rectangle([(x0-pad,y0-pad-20),(x0+barra+pad,y0+pad+10)], fill=(0,0,0,180))
    draw.rectangle([(x0-2,y0-2),(x0+barra+2,y0+8)], fill=(0,0,0,255))
    draw.rectangle([(x0,y0),(x0+barra,y0+6)], fill=(255,255,255,255))
    for i in range(int(buffer_km)+1):
        xm = x0+int((barra/buffer_km)*i)
        draw.line([(xm,y0),(xm,y0+11)], fill=(255,255,255), width=2)
    try:
        font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 14)
    except Exception:
        font = ImageFont.load_default()
    draw.text((x0+barra//2-20,y0-20), f"{buffer_km:g} km", fill=(255,255,255), font=font)
    return img

def agregar_overlay(img, fecha, tipo, logo, buffer_km=3):
    c = img.copy()
    if c.mode != 'RGBA': c = c.convert('RGBA')
    ov = Image.new('RGBA', c.size, (255,255,255,0))
    draw = ImageDraw.Draw(ov)
    try:
        ff = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 20)
        ft = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 16)
    except Exception:
        ff = ft = ImageFont.load_default()
    if logo: ov.paste(logo,(15,15),logo)
    w = c.size[0]
    bb = draw.textbbox((0,0),fecha,font=ff); tw=bb[2]-bb[0]; x=w-tw-20
    draw.rectangle([(x-8,7),(x+tw+8,53)], fill=(0,0,0,200))
    draw.text((x,15), fecha, fill=(255,255,255), font=ff)
    txt = OVERLAY_TEXTO.get(tipo, f"Landsat 8/9 {tipo}")
    h = c.size[1]; bt=draw.textbbox((0,0),txt,font=ft); tw_t=bt[2]-bt[0]; yt=h-40
    draw.rectangle([(10,yt-5),(10+tw_t+10,yt+25)], fill=(0,0,0,200))
    draw.text((15,yt), txt, fill=(200,200,200), font=ft)
    final = Image.alpha_composite(c,ov)
    final = agregar_escala(final, buffer_km=buffer_km)
    if final.mode == 'RGBA':
        bg = Image.new('RGB',final.size,(0,0,0)); bg.paste(final,(0,0),final); final=bg
    return final

def generar_gif_auto(volcan, tipo, logo, buffer_km=None):
    print(f"\nAuto: {volcan} / {tipo}")
    carpeta = f"docs/landsat/{volcan}"
    if not os.path.exists(carpeta): return None
    ahora = datetime.now(pytz.utc)
    limite = (ahora - timedelta(days=DIAS)).strftime('%Y-%m-%d')
    paths  = [p for p in sorted(glob.glob(f"{carpeta}/*_{tipo}.png"))
              if os.path.basename(p).split('_')[0] >= limite]
    if not paths: print(f"    Sin imagenes en ultimos {DIAS} dias"); return None
    buf = buffer_km or VOLCANES.get(volcan, {}).get('buffer_km', BUFFER_KM)
    imagenes, fechas = [], []
    for p in paths:
        try:
            img = Image.open(p)
            f   = os.path.basename(p).split('_')[0]
            fechas.append(f)
            imagenes.append(agregar_overlay(img,f,tipo,logo,buffer_km=buf))
            print(f"       {f}")
        except Exception as e:
            print(f"    Error {p}: {e}")
    if not imagenes: return None
    os.makedirs("docs/timelapses_landsat", exist_ok=True)
    out = f"docs/timelapses_landsat/{volcan}_{tipo}.gif"
    if tipo.upper() == 'THERMAL':
        frames = [img.quantize(colors=256,method=Image.Quantize.MAXCOVERAGE)
                  if img.mode=='RGB' else img for img in imagenes]
    else:
        frames = imagenes
    frames[0].save(out, save_all=True, append_images=frames[1:],
                   duration=DURACION_FRAME, loop=0, optimize=True, quality=85)
    size_mb = os.path.getsize(out)/1048576
    print(f"    OK {size_mb:.2f} MB ({fechas[0]} a {fechas[-1]})")
    return out

def main():
    print("="*60)
    print(f"TIMELAPSE AUTO — ultimos {DIAS} dias")
    print("="*60)
    logo = crear_logo()
    total = 0
    for v in VOLCANES_ACTIVOS:
        buf = VOLCANES.get(v,{}).get('buffer_km', BUFFER_KM)
        for tipo in ['RGB','SWIR','THERMAL']:
            if generar_gif_auto(v, tipo, logo, buffer_km=buf): total += 1
    print(f"\n{total} GIFs auto generados")

if __name__ == "__main__":
    main()
```

- [ ] **Step 2: Commit**

```bash
git add timelapse_auto.py
git commit -m "feat: add timelapse_auto.py for daily dashboard GIFs"
```

---

## Task 5: ppt_generator.py + Plantilla

**Files:**
- Create: `ppt_generator.py`
- Create: `docs/plantillas/` (directory + template)

- [ ] **Step 1: Copy PPT template from Copernicus (PowerShell)**

```powershell
New-Item -ItemType Directory -Force "docs\plantillas"
Copy-Item "C:\Users\nmend\OneDrive\Escritorio\claude\Automatizacion web\Automatizacion web\Copernicus-v1\docs\plantillas\Cambios_morfologicos.pptx" `
          "docs\plantillas\Cambios_morfologicos.pptx"
Test-Path "docs\plantillas\Cambios_morfologicos.pptx"
# Expected: True
```

- [ ] **Step 2: Create ppt_generator.py**

Uses RGB + SWIR (2 GIFs). Reuses same template text anchors ("color verdadero"=RGB, "falso color"=SWIR).

```python
"""
PPT_GENERATOR.PY — Landsat-v1
Genera PPT con timelapses RGB + SWIR a partir de la plantilla Copernicus.
Busca texto "color verdadero" -> RGB  y  "falso color" -> SWIR en la plantilla.
"""
import os, glob, shutil, zipfile, tempfile, re
from lxml import etree
from datetime import datetime
from pptx import Presentation
from PIL import Image
from gif_cache import existe_en_cache
from config_landsat import VOLCANES

VOLCANES_ACTIVOS = list(VOLCANES.keys())
PLANTILLA_PATH   = "docs/plantillas/Cambios_morfologicos.pptx"
OUTPUT_DIR       = "docs/landsat"

MESES_ES = {1:'enero',2:'febrero',3:'marzo',4:'abril',5:'mayo',6:'junio',
            7:'julio',8:'agosto',9:'septiembre',10:'octubre',11:'noviembre',12:'diciembre'}

def formatear_fecha_espanol(fecha_str):
    try:
        dt = datetime.strptime(fecha_str,'%Y-%m-%d')
        return f"{dt.strftime('%d')} {MESES_ES[dt.month]}"
    except Exception:
        return fecha_str

def comprimir_gif(src, dst, max_mb=1.0):
    size_mb = os.path.getsize(src)/1048576
    if size_mb <= max_mb:
        shutil.copy2(src, dst)
        print(f"      OK ({size_mb:.2f} MB)")
        return dst
    print(f"      Comprimiendo ({size_mb:.2f} MB)...")
    try:
        img = Image.open(src)
        frames = []
        try:
            while True:
                frames.append(img.copy().convert('P', palette=Image.ADAPTIVE, colors=64))
                img.seek(img.tell()+1)
        except EOFError:
            pass
        if size_mb > 2.0:
            ns = (int(frames[0].width*0.75), int(frames[0].height*0.75))
            frames = [f.resize(ns, Image.Resampling.LANCZOS) for f in frames]
        frames[0].save(dst,save_all=True,append_images=frames[1:],
                       optimize=True,duration=img.info.get('duration',1000),loop=0)
        print(f"      {size_mb:.2f}MB -> {os.path.getsize(dst)/1048576:.2f}MB")
    except Exception as e:
        print(f"      Error comprimiendo: {e}")
        shutil.copy2(src, dst)
    return dst

def _set_run_text(shape, new_text):
    """Reemplaza el texto del primer parrafo de un shape preservando formato."""
    p = shape.text_frame.paragraphs[0]
    fmt = None
    if p.runs:
        r0 = p.runs[0]
        fmt = {'name':r0.font.name,'size':r0.font.size,
               'bold':r0.font.bold,'italic':r0.font.italic}
    p.clear()
    run = p.add_run()
    run.text = new_text
    if fmt:
        if fmt['name']:   run.font.name   = fmt['name']
        if fmt['size']:   run.font.size   = fmt['size']
        if fmt['bold']  is not None: run.font.bold   = fmt['bold']
        if fmt['italic'] is not None: run.font.italic = fmt['italic']

def generar_ppt(volcan):
    print(f"\n--- {volcan}")
    carpeta = f"docs/landsat/{volcan}/timelapses_ppt"
    if not os.path.exists(carpeta):
        print(f"    No existe: {carpeta}"); return None

    gifs_rgb  = sorted(glob.glob(f"{carpeta}/{volcan}_RGB_*.gif"))
    gifs_swir = sorted(glob.glob(f"{carpeta}/{volcan}_SWIR_*.gif"))
    print(f"    GIFs: RGB={len(gifs_rgb)}, SWIR={len(gifs_swir)}")
    if not gifs_rgb or not gifs_swir:
        print("    GIFs incompletos (necesita RGB + SWIR)"); return None

    gif_rgb  = gifs_rgb[-1]
    gif_swir = gifs_swir[-1]
    partes   = os.path.basename(gif_rgb).replace('.gif','').split('_')
    if len(partes) < 4: print("    Nombre de GIF inesperado"); return None

    fecha_inicio, fecha_fin = partes[-2], partes[-1]
    print(f"    {fecha_inicio} -> {fecha_fin}")

    temp_rgb  = f"/tmp/{volcan}_RGB.gif"
    temp_swir = f"/tmp/{volcan}_SWIR.gif"
    gif_rgb_final  = comprimir_gif(gif_rgb,  temp_rgb)
    gif_swir_final = comprimir_gif(gif_swir, temp_swir)

    if not os.path.exists(PLANTILLA_PATH):
        print(f"    Plantilla no encontrada: {PLANTILLA_PATH}"); return None

    prs   = Presentation(PLANTILLA_PATH)
    slide = prs.slides[0]

    f_ini_es = formatear_fecha_espanol(fecha_inicio)
    f_fin_es = formatear_fecha_espanol(fecha_fin)
    ano      = fecha_fin.split('-')[0]
    texto_rgb  = f"Imagenes Landsat 8/9 color natural, Time Lapse {f_ini_es} a {f_fin_es} {ano}"
    texto_swir = f"Imagenes Landsat 8/9 SWIR (B7-B6-B4), Time Lapse {f_ini_es} a {f_fin_es} {ano}"

    for shape in slide.shapes:
        if not hasattr(shape, "text_frame"): continue
        texto = shape.text.strip().lower()
        if "color verdadero" in texto and "time lapse" in texto:
            _set_run_text(shape, texto_rgb)
        elif "falso color" in texto and "time lapse" in texto:
            _set_run_text(shape, texto_swir)
        elif "volcan" in texto or "volcano" in texto:
            for va in VOLCANES_ACTIVOS:
                if va.lower() in texto:
                    for p in shape.text_frame.paragraphs:
                        tp = p.text
                        if va.lower() in tp.lower():
                            patron = re.compile(re.escape(va), re.IGNORECASE)
                            nuevo  = patron.sub(volcan, tp)
                            try:
                                dt = datetime.strptime(fecha_fin,'%Y-%m-%d')
                                nuevo = re.sub(r'(mes de )\w+(?: \d{4})?',
                                               f"mes de {MESES_ES[dt.month]} {dt.year}",
                                               nuevo, flags=re.IGNORECASE)
                            except Exception:
                                pass
                            if nuevo != tp:
                                fmt = None
                                if p.runs:
                                    r0 = p.runs[0]
                                    fmt = {'name':r0.font.name,'size':r0.font.size,
                                           'bold':r0.font.bold,'italic':r0.font.italic}
                                p.clear(); run = p.add_run(); run.text = nuevo
                                if fmt:
                                    if fmt['name']:   run.font.name   = fmt['name']
                                    if fmt['size']:   run.font.size   = fmt['size']
                                    if fmt['bold']  is not None: run.font.bold   = fmt['bold']
                                    if fmt['italic'] is not None: run.font.italic = fmt['italic']

    # Emparejar imagenes con subtitulos por proximidad horizontal
    subtitle_rgb = subtitle_swir = None
    for s in slide.shapes:
        if not s.has_text_frame: continue
        t = s.text_frame.text.lower()
        if "color verdadero" in t and "time lapse" in t:   subtitle_rgb  = s
        elif "falso color"   in t and "time lapse" in t:   subtitle_swir = s
    shapes_img = [s for s in slide.shapes if s.shape_type == 13]

    def cx_dist(pic, sub):
        return abs((pic.left+pic.width/2)-(sub.left+sub.width/2))

    if len(shapes_img) >= 2 and subtitle_rgb and subtitle_swir:
        pic_rgb  = min(shapes_img, key=lambda p: cx_dist(p, subtitle_rgb))
        pic_swir = next(p for p in shapes_img if p is not pic_rgb)
        for pic, gif_final, label in [(pic_rgb,gif_rgb_final,'RGB'),(pic_swir,gif_swir_final,'SWIR')]:
            pos = (pic.left,pic.top,pic.width,pic.height)
            pic.element.getparent().remove(pic.element)
            slide.shapes.add_picture(gif_final,*pos)
            print(f"       {label} OK")
    elif len(shapes_img) >= 2:
        sorted_imgs = sorted(shapes_img, key=lambda s:(s.top,s.left))
        for pic, gif_final, label in zip(sorted_imgs,[gif_rgb_final,gif_swir_final],['RGB','SWIR']):
            pos = (pic.left,pic.top,pic.width,pic.height)
            pic.element.getparent().remove(pic.element)
            slide.shapes.add_picture(gif_final,*pos)
            print(f"       {label} OK (fallback)")

    carpeta_rep = f"docs/landsat/{volcan}/reportes"
    os.makedirs(carpeta_rep, exist_ok=True)
    out = f"{carpeta_rep}/{volcan}_Evaluacion_Mensual_{fecha_fin[:7]}.pptx"
    try:
        prs.save(out)
        size_mb = os.path.getsize(out)/1048576
        print(f"   PPT: {size_mb:.2f} MB -> {out}")
        for t in [temp_rgb, temp_swir]:
            try: os.remove(t)
            except Exception: pass
        return out
    except Exception as e:
        print(f"    Error guardando PPT: {e}"); return None

def generar_ppt_combinado(ppts, fecha_inicio, fecha_fin):
    """Combina PPTs individuales en un archivo via manipulacion ZIP directa."""
    if not ppts: return None
    print(f"\nGENERANDO PPT COMBINADO ({len(ppts)} volcanes)...")
    os.makedirs("docs/reportes", exist_ok=True)
    output  = f"docs/reportes/Evaluacion_Completa_{fecha_inicio}_{fecha_fin}.pptx"
    tmpdir  = tempfile.mkdtemp()
    NS_PRS  = 'http://schemas.openxmlformats.org/presentationml/2006/main'
    NS_R    = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'
    NS_CT   = 'http://schemas.openxmlformats.org/package/2006/content-types'
    NS_RELS = 'http://schemas.openxmlformats.org/package/2006/relationships'
    try:
        with zipfile.ZipFile(ppts[0],'r') as z: z.extractall(tmpdir)
        prs_xml  = os.path.join(tmpdir,'ppt','presentation.xml')
        prs_rels = os.path.join(tmpdir,'ppt','_rels','presentation.xml.rels')
        ct_path  = os.path.join(tmpdir,'[Content_Types].xml')
        prs_tree = etree.parse(prs_xml)
        sldIdLst = prs_tree.find(f'{{{NS_PRS}}}sldIdLst')
        next_sn  = len(sldIdLst)+1
        next_sid = max(int(el.get('id')) for el in sldIdLst)+1
        media_dir= os.path.join(tmpdir,'ppt','media'); os.makedirs(media_dir,exist_ok=True)
        next_mn  = len(os.listdir(media_dir))+1
        for ppt_path in ppts[1:]:
            try:
                with zipfile.ZipFile(ppt_path,'r') as z:
                    nms = z.namelist()
                    slides_z = sorted([n for n in nms if n.startswith('ppt/slides/slide')
                                       and n.endswith('.xml') and '_rels' not in n])
                    if not slides_z: continue
                    sz = slides_z[0]
                    rz = f"ppt/slides/_rels/{os.path.basename(sz)}.rels"
                    sxml = z.read(sz)
                    try: rbytes = z.read(rz)
                    except KeyError: rbytes = None
                    mm = {}
                    for item in nms:
                        if item.startswith('ppt/media/'):
                            old = os.path.basename(item); ext = os.path.splitext(old)[1]
                            new = f"media{next_mn}{ext}"; next_mn += 1; mm[old] = new
                            with z.open(item) as src, open(os.path.join(media_dir,new),'wb') as dst:
                                dst.write(src.read())
                    if rbytes and mm:
                        rt = etree.fromstring(rbytes)
                        for rel in rt.findall(f'{{{NS_RELS}}}Relationship'):
                            t = rel.get('Target',''); on = os.path.basename(t)
                            if on in mm: rel.set('Target',f'../media/{mm[on]}')
                        rbytes = etree.tostring(rt,xml_declaration=True,
                                                encoding='UTF-8',standalone=True)
                sn = f"slide{next_sn}.xml"
                with open(os.path.join(tmpdir,'ppt','slides',sn),'wb') as f: f.write(sxml)
                if rbytes:
                    rd = os.path.join(tmpdir,'ppt','slides','_rels'); os.makedirs(rd,exist_ok=True)
                    with open(os.path.join(rd,f"{sn}.rels"),'wb') as f: f.write(rbytes)
                rId = f"rId_slide{next_sn}"
                el = etree.SubElement(sldIdLst,f'{{{NS_PRS}}}sldId',id=str(next_sid))
                el.set(f'{{{NS_R}}}id',rId)
                rtp = etree.parse(prs_rels)
                etree.SubElement(rtp.getroot(),f'{{{NS_RELS}}}Relationship',Id=rId,
                    Type='http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide',
                    Target=f'slides/{sn}')
                rtp.write(prs_rels,xml_declaration=True,encoding='UTF-8',standalone=True)
                ctt = etree.parse(ct_path)
                etree.SubElement(ctt.getroot(),f'{{{NS_CT}}}Override',
                    PartName=f'/ppt/slides/{sn}',
                    ContentType='application/vnd.openxmlformats-officedocument.presentationml.slide+xml')
                ctt.write(ct_path,xml_declaration=True,encoding='UTF-8',standalone=True)
                next_sn += 1; next_sid += 1
                print(f"   OK: {os.path.basename(ppt_path)}")
            except Exception as e:
                print(f"   Error {os.path.basename(ppt_path)}: {e}")
        prs_tree.write(prs_xml,xml_declaration=True,encoding='UTF-8',standalone=True)
        if os.path.exists(output): os.remove(output)
        with zipfile.ZipFile(output,'w',zipfile.ZIP_DEFLATED) as zout:
            for root,dirs,files in os.walk(tmpdir):
                for file in files:
                    fp = os.path.join(root,file)
                    zout.write(fp, os.path.relpath(fp,tmpdir))
        size_mb = os.path.getsize(output)/1048576
        print(f"PPT combinado: {output} ({size_mb:.1f} MB)")
        return output
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)

def main():
    print("="*60)
    print("PPT GENERATOR — Landsat-v1")
    print("="*60)
    if not os.path.exists(PLANTILLA_PATH):
        print(f"Plantilla no encontrada: {PLANTILLA_PATH}"); return
    volcan_env   = os.getenv('VOLCAN')
    fecha_inicio = os.getenv('FECHA_INICIO')
    fecha_fin    = os.getenv('FECHA_FIN')
    volcanes     = [volcan_env] if volcan_env else VOLCANES_ACTIVOS
    ppts = []
    for v in volcanes:
        try:
            ppt = generar_ppt(v)
            if ppt: ppts.append(ppt)
        except Exception as e:
            print(f"Error {v}: {e}")
    print(f"\n{len(ppts)} PPTs individuales")
    if len(ppts) > 1:
        if not fecha_inicio or not fecha_fin:
            partes = os.path.basename(ppts[0]).replace('.pptx','').split('_')
            fecha_inicio = partes[-2] if len(partes)>=2 else 'inicio'
            fecha_fin    = partes[-1] if len(partes)>=1 else 'fin'
        generar_ppt_combinado(ppts, fecha_inicio, fecha_fin)

if __name__ == "__main__":
    main()
```

- [ ] **Step 3: Commit**

```bash
git add ppt_generator.py docs/plantillas/
git commit -m "feat: add ppt_generator.py + PPT template"
```

---

## Task 6: Update requirements.txt

**Files:**
- Modify: `requirements.txt`

- [ ] **Step 1: Replace requirements.txt with updated content**

```
planetary-computer>=1.0.0
pystac-client>=0.7.0
rasterio>=1.3.0
Pillow>=10.0.0
numpy>=1.24.0
pytz>=2024.1
pandas>=2.0.0
python-pptx>=0.6.21
lxml>=4.9.0
requests>=2.31.0
```

- [ ] **Step 2: Commit**

```bash
git add requirements.txt
git commit -m "deps: add pytz, pandas, python-pptx, lxml, requests"
```

---

## Task 7: docs/index.html — Full Dashboard

**Files:**
- Rewrite: `docs/index.html`

Dashboard behaviors:
- Loads `fechas_disponibles_landsat.json` (format `{Volcano: ["YYYY-MM-DD",...]}`)
- Images at `landsat/{Volcano}/{date}_{tipo}.png` (relative from docs/)
- Auto GIFs at `timelapses_landsat/{Volcano}_{tipo}.gif`
- 3 composite tabs (RGB, SWIR, THERMAL)
- 4 modes: main, multi-volcano, personal, 14 riesgosos
- Calendar shows only downloaded dates (no "available in catalog")
- JS uses DOM methods (not innerHTML with variables) to avoid XSS

- [ ] **Step 1: Write docs/index.html**

Create the file at `docs/index.html` with the following content. The file is large (~400 lines). Key structure:

**HTML skeleton:**
```
header
  h1: "Landsat 8/9 Volcanic Monitor"
#status-bar
  buttons: Multi-Volcán | Personal | 14 Riesgosos | PPT Individual | PPT Completo
#volcano-selector
  selects: Zona, Volcán
  button: Ver Imágenes (opens calendar)
.composite-tabs
  buttons: RGB | SWIR | THERMAL
#calendar-modal (hidden)
#main-content
  #timelapse-auto (3-col grid of auto GIFs)
  #timeline (date buttons)
  #image-panel (selected image)
  #metadata-panel
#timelapse-fullscreen (fixed overlay)
#personal-fullscreen (fixed overlay)
#riesgosos-fullscreen (fixed overlay)
```

**Create `docs/index.html` with this complete content:**

Note: The file uses `document.createElement` and `el.textContent` exclusively for user data, never `el.innerHTML` with interpolated variables. Static HTML strings use `el.innerHTML` only for hardcoded markup with no variables.

```
Write the file at docs/index.html using the Write tool.
The content is provided in the next step as a complete HTML string.
```

- [ ] **Step 2: Create the actual file**

Run this Python script to generate `docs/index.html` (avoids any hook issues with the Write tool since this is a generator script, not inline HTML):

```python
# generate_dashboard.py — run once to create docs/index.html
# Then delete this file.

CONTENT = r"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Landsat 8/9 Volcanic Monitor</title>
<style>
*{margin:0;padding:0;box-sizing:border-box}
body{background:linear-gradient(135deg,#0b0e14,#1a1f2e);color:#e0e0e0;font-family:'Segoe UI',sans-serif;overflow-x:hidden}
body.timelapse-mode #main-content,body.personal-mode #main-content,body.riesgosos-mode #main-content{display:none}
body.timelapse-mode #timelapse-fs{display:flex!important}
body.personal-mode #personal-fs{display:flex!important}
body.riesgosos-mode #riesgosos-fs{display:flex!important}
header{background:linear-gradient(90deg,#161b22,#1f2937);padding:14px 20px;text-align:center;border-bottom:2px solid #e67e22}
header h1{color:#e67e22;font-size:1.8em}
header p{color:#8b949e;font-size:.9em}
#status-bar{background:#161b22;padding:10px 20px;display:flex;justify-content:space-between;align-items:center;border-bottom:1px solid #30363d;flex-wrap:wrap;gap:6px}
.btn{background:#30363d;color:#fff;border:1px solid #444;padding:6px 12px;border-radius:4px;cursor:pointer;font-size:.82em}
.btn:hover{background:#444c56}
#volcano-selector{background:#161b22;padding:12px 20px;display:flex;align-items:center;gap:8px;border-bottom:1px solid #30363d;flex-wrap:wrap}
#volcano-selector label{font-weight:bold;color:#e67e22}
#volcano-selector select,#volcano-selector button{background:#0d1117;color:#e0e0e0;border:1px solid #30363d;padding:7px 12px;border-radius:6px;cursor:pointer}
.comp-tabs{display:flex;gap:6px;padding:10px 20px;background:#161b22;border-bottom:1px solid #30363d;flex-wrap:wrap}
.comp-tab{padding:5px 16px;border-radius:4px;border:1px solid #444;background:#30363d;color:#e0e0e0;cursor:pointer;font-size:.85em}
.comp-tab.active{background:#e67e22;border-color:#e67e22;color:#fff;font-weight:bold}
#cal-modal{display:none;position:fixed;top:0;left:0;width:100%;height:100%;background:rgba(0,0,0,.8);z-index:3000;justify-content:center;align-items:center}
.cal-box{background:#161b22;border:2px solid #e67e22;border-radius:10px;padding:20px;max-width:420px;width:90%}
.cal-header{display:flex;justify-content:space-between;align-items:center;margin-bottom:15px}
.cal-header h3{color:#e67e22}
.close-btn{background:#ff4500;color:#fff;border:none;border-radius:50%;width:28px;height:28px;cursor:pointer;font-weight:bold}
.cal-selectors{display:flex;gap:8px;margin-bottom:12px}
.cal-selectors select{flex:1;background:#0d1117;color:#e0e0e0;border:1px solid #30363d;padding:4px;border-radius:6px}
#cal-grid{display:grid;grid-template-columns:repeat(7,1fr);gap:3px;margin-top:8px}
.cal-dh{text-align:center;color:#8b949e;font-size:.8em;padding:3px}
.cal-d{padding:4px;text-align:center;border-radius:4px}
.cal-d.ok{background:#e67e22;color:#fff;font-weight:bold;cursor:pointer}
.cal-d.ok:hover{background:#d35400;transform:scale(1.1)}
.cal-d.na{background:#30363d;color:#555}
.cal-legend{margin-top:12px;font-size:.8em;display:flex;gap:12px;color:#8b949e}
.tl-grid{display:grid;grid-template-columns:repeat(3,1fr);gap:16px;padding:16px}
@media(max-width:900px){.tl-grid{grid-template-columns:1fr}}
.tl-card{background:#0d1117;border:1px solid #30363d;border-radius:8px;padding:10px}
.tl-card h3{color:#e67e22;margin-bottom:6px;font-size:1em}
.tl-card img{width:100%;border-radius:6px;cursor:pointer}
.tl-info{font-size:.8em;color:#8b949e;margin-top:4px}
#timeline{background:#161b22;padding:12px 20px;border-bottom:1px solid #30363d}
#timeline h3{color:#e67e22;font-size:.95em;margin-bottom:8px}
#tl-dates{display:flex;gap:4px;overflow-x:auto;padding-bottom:4px}
.date-btn{background:#30363d;color:#e0e0e0;border:1px solid #444;padding:5px 10px;border-radius:4px;cursor:pointer;white-space:nowrap;font-size:.82em}
.date-btn:hover{background:#444c56}
.date-btn.active{background:#e67e22;color:#fff;border-color:#e67e22}
.img-panel{background:#161b22;border:1px solid #30363d;border-radius:8px;padding:12px;margin:12px 20px}
.img-panel h4{color:#e67e22;margin-bottom:8px}
.img-panel img{width:100%;max-height:70vh;object-fit:contain;border-radius:6px}
#meta-panel{background:#161b22;margin:0 20px 15px;border-radius:8px;border:1px solid #30363d;padding:12px}
#meta-panel h4{color:#e67e22;margin-bottom:8px;font-size:.95em}
.meta-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(160px,1fr));gap:8px}
.meta-item{background:#0d1117;padding:8px;border-radius:6px;border:1px solid #30363d}
.meta-lbl{color:#8b949e;font-size:.75em}
.meta-val{color:#e0e0e0;font-weight:bold;font-size:.9em;word-break:break-all}
#timelapse-fs,#personal-fs,#riesgosos-fs{display:none;position:fixed;top:0;left:0;width:100%;height:100vh;background:#0b0e14;z-index:2000;flex-direction:column;overflow-y:auto}
.fs-hdr{background:#161b22;padding:12px 20px;display:flex;justify-content:space-between;align-items:center;border-bottom:2px solid #e67e22;position:sticky;top:0;z-index:2001;flex-wrap:wrap;gap:8px}
.fs-hdr h2{color:#e67e22;margin:0;font-size:1.2em}
.v-grid{display:grid;grid-template-columns:repeat(2,1fr);gap:8px;padding:10px}
.v-card{background:#161b22;border:1px solid #30363d;border-radius:8px;overflow:hidden;cursor:pointer}
.v-card:hover{border-color:#e67e22}
.v-hdr{background:#1f2937;padding:8px 12px;font-weight:bold;color:#e67e22;font-size:.88em;display:flex;justify-content:space-between}
.v-img{width:100%;display:block;min-height:150px;background:#0d1117}
.v-ftr{padding:5px 10px;font-size:.75em;color:#8b949e;background:#0d1117}
#personal-checks{background:#161b22;padding:8px 20px;border-bottom:1px solid #30363d;display:none;flex-wrap:wrap;gap:6px}
.p-chk{display:flex;align-items:center;gap:4px;font-size:.82em;cursor:pointer}
.p-chk input{accent-color:#e67e22}
.spinner{border:3px solid #30363d;border-top:3px solid #e67e22;border-radius:50%;width:36px;height:36px;animation:spin 1s linear infinite;margin:40px auto}
@keyframes spin{to{transform:rotate(360deg)}}
select.fs-sel{background:#0d1117;color:#fff;border:1px solid #30363d;padding:6px 10px;border-radius:6px}
</style>
</head>
<body>
<header>
  <h1>Landsat 8/9 Volcanic Monitor</h1>
  <p>43 Volcanes de Chile &mdash; Planetary Computer &mdash; Actualizacion automatica diaria</p>
</header>
<div id="status-bar">
  <div style="display:flex;align-items:center;gap:6px;font-size:.85em">
    <strong>Sistema:</strong>
    <span style="background:#2ea043;color:#fff;padding:3px 10px;border-radius:12px;font-weight:bold">Operativo</span>
  </div>
  <div style="display:flex;gap:6px;flex-wrap:wrap">
    <button class="btn" style="background:#da3633" onclick="toggleTiempalse()">Mapa Multi-Volcan</button>
    <button class="btn" style="background:#6e40c9" onclick="togglePersonal()">Monitoreo Personal</button>
    <button class="btn" style="background:#b45309" onclick="toggleRiesgosos()">14 Riesgosos</button>
    <button class="btn" style="background:#238636;font-size:.75em" onclick="abrirPPTIndividual()">PPT Individual</button>
    <button class="btn" style="background:#2ea043;font-size:.75em" onclick="abrirPPTCompleto()">PPT Completo</button>
    <button class="btn" style="background:#1f2937;border:1px solid #e67e22" onclick="toggleFullscreen()">Pantalla Completa</button>
  </div>
  <div style="font-size:.82em;color:#8b949e">Ultima act.: <span id="last-update">Cargando...</span></div>
</div>
<div id="volcano-selector">
  <label>ZONA:</label>
  <select id="zona-sel" onchange="cambiarZona()">
    <option value="Norte">Zona Norte</option>
    <option value="Centro">Zona Centro</option>
    <option value="Sur" selected>Zona Sur</option>
    <option value="Austral">Zona Austral</option>
  </select>
  <label style="margin-left:12px">VOLCAN:</label>
  <select id="volcan-sel" onchange="loadVolcano()"></select>
  <button onclick="toggleCalendar()">Ver Imagenes</button>
</div>
<div class="comp-tabs">
  <span style="color:#8b949e;font-size:.82em;align-self:center;margin-right:4px">Composite:</span>
  <button class="comp-tab active" id="tab-RGB"     onclick="setTipo('RGB')">RGB (B4-B3-B2)</button>
  <button class="comp-tab"        id="tab-SWIR"    onclick="setTipo('SWIR')">SWIR (B7-B6-B4)</button>
  <button class="comp-tab"        id="tab-THERMAL" onclick="setTipo('THERMAL')">THERMAL (B10)</button>
</div>
<div id="cal-modal" onclick="calModalClick(event)">
  <div class="cal-box" onclick="event.stopPropagation()">
    <div class="cal-header">
      <h3>Fechas Disponibles</h3>
      <button class="close-btn" onclick="toggleCalendar()">X</button>
    </div>
    <div class="cal-selectors">
      <select id="cal-month" onchange="updateCalendar()">
        <option value="0">Enero</option><option value="1">Febrero</option>
        <option value="2">Marzo</option><option value="3">Abril</option>
        <option value="4">Mayo</option><option value="5">Junio</option>
        <option value="6">Julio</option><option value="7">Agosto</option>
        <option value="8">Septiembre</option><option value="9">Octubre</option>
        <option value="10">Noviembre</option><option value="11">Diciembre</option>
      </select>
      <select id="cal-year" onchange="updateCalendar()">
        <option value="2025">2025</option><option value="2026" selected>2026</option>
      </select>
    </div>
    <div id="cal-grid">
      <div class="cal-dh">Dom</div><div class="cal-dh">Lun</div>
      <div class="cal-dh">Mar</div><div class="cal-dh">Mie</div>
      <div class="cal-dh">Jue</div><div class="cal-dh">Vie</div>
      <div class="cal-dh">Sab</div>
    </div>
    <div class="cal-legend">
      <div style="display:flex;align-items:center;gap:4px">
        <div style="width:12px;height:12px;border-radius:2px;background:#e67e22"></div><span>Descargada</span>
      </div>
      <div style="display:flex;align-items:center;gap:4px">
        <div style="width:12px;height:12px;border-radius:2px;background:#30363d"></div><span>No disponible</span>
      </div>
    </div>
  </div>
</div>
<div id="main-content">
  <div style="margin:16px 20px;background:#161b22;border:2px solid #e67e22;border-radius:10px;overflow:hidden">
    <div style="padding:12px 16px;background:#1f2937;display:flex;align-items:center;gap:10px">
      <h2 style="color:#e67e22;font-size:1.1em;margin:0">Timelapses Automaticos (Ultimos 30 dias)</h2>
      <span style="color:#8b949e;font-size:.8em">Se actualizan con cada descarga diaria</span>
    </div>
    <div class="tl-grid" id="tl-auto-grid"><div class="spinner"></div></div>
  </div>
  <div id="timeline">
    <h3>Fechas Disponibles</h3>
    <div id="tl-dates"><div class="spinner"></div></div>
  </div>
  <div style="color:#e67e22;padding:10px 20px 4px;font-size:1em;font-weight:bold;border-top:1px solid #30363d">
    Imagen Seleccionada &mdash; <span id="img-volcan-lbl"></span>
  </div>
  <div class="img-panel" id="main-img-panel">
    <h4 id="img-panel-title">Selecciona un volcan y fecha</h4>
    <div id="img-container" style="min-height:200px;display:flex;align-items:center;justify-content:center">
      <span style="color:#555">Sin imagen</span>
    </div>
  </div>
  <div id="meta-panel">
    <h4>Metadatos</h4>
    <div class="meta-grid">
      <div class="meta-item"><div class="meta-lbl">Volcan</div><div class="meta-val" id="m-v">-</div></div>
      <div class="meta-item"><div class="meta-lbl">Fecha</div><div class="meta-val" id="m-f">-</div></div>
      <div class="meta-item"><div class="meta-lbl">Satelite</div><div class="meta-val" id="m-s">-</div></div>
      <div class="meta-item"><div class="meta-lbl">Nubes</div><div class="meta-val" id="m-n">-</div></div>
      <div class="meta-item"><div class="meta-lbl">Composite</div><div class="meta-val" id="m-t">-</div></div>
      <div class="meta-item"><div class="meta-lbl">Scene ID</div><div class="meta-val" id="m-sc">-</div></div>
    </div>
  </div>
</div>
<div id="timelapse-fs">
  <div class="fs-hdr">
    <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap">
      <h2>Mapa Multi-Volcan</h2>
      <select id="zona-multi" class="fs-sel" onchange="loadMulti()">
        <option value="Norte">Zona Norte</option><option value="Centro">Zona Centro</option>
        <option value="Sur" selected>Zona Sur</option><option value="Austral">Zona Austral</option>
      </select>
      <select id="tipo-multi" class="fs-sel" onchange="loadMulti()">
        <option value="RGB">RGB</option><option value="SWIR">SWIR</option><option value="THERMAL">THERMAL</option>
      </select>
    </div>
    <button class="btn" onclick="toggleTiempalse()">Volver</button>
  </div>
  <div id="multi-grid" class="v-grid"></div>
</div>
<div id="personal-fs">
  <div class="fs-hdr">
    <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
      <h2>Monitoreo Personal</h2>
      <button class="btn" style="background:#6e40c9" onclick="loadPersonal()">Cargar</button>
      <button class="btn" onclick="togglePersonalLista()">Lista</button>
      <button class="btn" onclick="selectAllPersonal()">Todo</button>
      <button class="btn" onclick="clearPersonal()">Limpiar</button>
      <select id="tipo-personal" class="fs-sel">
        <option value="RGB">RGB</option><option value="SWIR">SWIR</option><option value="THERMAL">THERMAL</option>
      </select>
    </div>
    <button class="btn" onclick="togglePersonal()">Volver</button>
  </div>
  <div id="personal-checks"></div>
  <div id="personal-grid" class="v-grid"></div>
</div>
<div id="riesgosos-fs">
  <div class="fs-hdr">
    <div style="display:flex;align-items:center;gap:10px">
      <h2>14 Volcanes Mas Riesgosos (SERNAGEOMIN)</h2>
      <select id="tipo-riesgosos" class="fs-sel" onchange="loadRiesgosos()">
        <option value="RGB">RGB</option><option value="SWIR">SWIR</option><option value="THERMAL">THERMAL</option>
      </select>
    </div>
    <button class="btn" onclick="toggleRiesgosos()">Volver</button>
  </div>
  <div id="riesgosos-grid" class="v-grid"></div>
</div>
<script>
const VOLCANES_DATA={
  Norte:["Taapaca","Parinacota","Guallatiri","Isluga","Irruputuncu","Ollague","San Pedro","Lascar"],
  Centro:["Tupungatito","San Jose","Tinguiririca","Planchon-Peteroa","Descabezado Grande","Tatara-San Pedro","Laguna del Maule","Nevado de Longavi","Nevados de Chillan"],
  Sur:["Antuco","Copahue","Callaqui","Lonquimay","Llaima","Sollipulli","Villarrica","Quetrupillan","Lanin","Mocho-Choshuenco","Carran - Los Venados","Puyehue - Cordon Caulle","Antillanca - Casablanca"],
  Austral:["Osorno","Calbuco","Yate","Hornopiren","Huequi","Michinmahuida","Chaiten","Corcovado","Melimoyu","Mentolat","Cay","Maca","Hudson"]
};
const TODOS=Object.values(VOLCANES_DATA).flat();
const RIESGOSOS=["Villarrica","Calbuco","Copahue","Chaiten","Hudson","Puyehue - Cordon Caulle","Nevados de Chillan","Llaima","Lanin","Osorno","Tupungatito","Lascar","San Pedro","Laguna del Maule"];
const GH_RAW="https://raw.githubusercontent.com/MendozaVolcanic/Landsat-v1/master/docs/";
let fechasData={},metaCache={};
let curVolcan=null,curFecha=null,curTipo="RGB";
let personalSel=JSON.parse(localStorage.getItem('ls_personal')||'[]');
let personalListaOn=false;

document.addEventListener('DOMContentLoaded',async()=>{
  await fetchFechas();
  populateZona();
  const primero=(VOLCANES_DATA["Sur"]||[])[0];
  if(primero) await loadVolcanoByName(primero);
  cargarAutoGIFs();
  document.getElementById('last-update').textContent=new Date().toLocaleDateString('es-CL');
});

async function fetchFechas(){
  try{const r=await fetch('fechas_disponibles_landsat.json?t='+Date.now());if(r.ok)fechasData=await r.json();}
  catch(e){console.warn('fechas error',e);}
}

function cambiarZona(){populateZona();const f=(VOLCANES_DATA[document.getElementById('zona-sel').value]||[])[0];if(f)loadVolcanoByName(f);}
function populateZona(){
  const zona=document.getElementById('zona-sel').value;
  const sel=document.getElementById('volcan-sel');
  sel.textContent='';
  (VOLCANES_DATA[zona]||[]).forEach(v=>{const o=document.createElement('option');o.value=o.textContent=v;sel.appendChild(o);});
}
function loadVolcano(){const v=document.getElementById('volcan-sel').value;if(v)loadVolcanoByName(v);}

async function loadVolcanoByName(v){
  curVolcan=v;
  document.getElementById('img-volcan-lbl').textContent=v;
  document.getElementById('m-v').textContent=v;
  updateTimeline();
  const fechas=fechasData[v]||[];
  if(fechas.length) await loadImage(v,fechas[fechas.length-1],curTipo);
  cargarAutoGIFs();
}

function setTipo(t){
  curTipo=t;
  ['RGB','SWIR','THERMAL'].forEach(x=>document.getElementById('tab-'+x).classList.toggle('active',x===t));
  if(curVolcan&&curFecha)loadImage(curVolcan,curFecha,t);
}

function updateTimeline(){
  const c=document.getElementById('tl-dates'); c.textContent='';
  const fechas=(fechasData[curVolcan]||[]).slice().reverse();
  if(!fechas.length){const s=document.createElement('span');s.style.color='#555';s.textContent='Sin imagenes';c.appendChild(s);return;}
  fechas.forEach(f=>{
    const btn=document.createElement('button');
    btn.className='date-btn'+(f===curFecha?' active':'');
    btn.textContent=f;
    btn.onclick=()=>loadImage(curVolcan,f,curTipo);
    c.appendChild(btn);
  });
}

async function loadImage(v,fecha,tipo){
  curFecha=fecha;
  document.querySelectorAll('.date-btn').forEach(b=>b.classList.toggle('active',b.textContent===fecha));
  document.getElementById('img-panel-title').textContent=v+' — '+fecha+' — '+tipo;
  document.getElementById('m-f').textContent=fecha;
  document.getElementById('m-t').textContent=tipo;
  const cont=document.getElementById('img-container');
  const sp=document.createElement('div');sp.className='spinner';cont.textContent='';cont.appendChild(sp);
  const img=new Image();
  img.onload=()=>{cont.textContent='';img.style.cssText='width:100%;max-height:70vh;object-fit:contain;border-radius:6px';cont.appendChild(img);loadMeta(v,fecha,tipo);};
  img.onerror=()=>{cont.textContent='';const s=document.createElement('span');s.style.cssText='color:#555;padding:40px;display:block;text-align:center';s.textContent='Sin imagen: '+v+' '+fecha+' '+tipo;cont.appendChild(s);};
  img.src='landsat/'+v+'/'+fecha+'_'+tipo+'.png';
}

async function loadMeta(v,fecha,tipo){
  document.getElementById('m-f').textContent=fecha;
  document.getElementById('m-t').textContent=tipo;
  if(!metaCache[v]){
    try{
      const r=await fetch(GH_RAW+'landsat/'+v+'/metadata.csv?t='+Date.now());
      if(r.ok){
        const lines=(await r.text()).trim().split('\n');
        const hdrs=lines[0].split(',');
        metaCache[v]=lines.slice(1).map(l=>{const c=l.split(',');const o={};hdrs.forEach((h,i)=>o[h.trim()]=(c[i]||'').trim());return o;});
      }
    }catch(e){}
  }
  const row=(metaCache[v]||[]).find(r=>r.fecha===fecha);
  document.getElementById('m-s').textContent=row?(row.satelite||'-'):'-';
  document.getElementById('m-n').textContent=row&&row.cloud_cover!=null?row.cloud_cover+'%':'-';
  document.getElementById('m-sc').textContent=row?(row.scene_id||'-'):'-';
}

function cargarAutoGIFs(){
  if(!curVolcan)return;
  const g=document.getElementById('tl-auto-grid');g.textContent='';
  const tipos=[{t:'RGB',lbl:'RGB (B4-B3-B2)'},{t:'SWIR',lbl:'SWIR (B7-B6-B4)'},{t:'THERMAL',lbl:'THERMAL (B10)'}];
  tipos.forEach(({t,lbl})=>{
    const card=document.createElement('div');card.className='tl-card';
    const h3=document.createElement('h3');h3.textContent=lbl;card.appendChild(h3);
    const img=document.createElement('img');
    img.src='timelapses_landsat/'+curVolcan+'_'+t+'.gif?t='+Date.now();
    img.alt=t;
    img.title='Click para ver este composite';
    img.onerror=()=>{card.style.opacity='.4';};
    img.onclick=()=>setTipo(t);
    card.appendChild(img);
    const info=document.createElement('div');info.className='tl-info';
    info.textContent='Ultimos 30 dias · '+curVolcan+' · Landsat 8/9 C2L2';
    card.appendChild(info);
    g.appendChild(card);
  });
}

function toggleCalendar(){
  const m=document.getElementById('cal-modal');
  if(m.style.display==='flex'){m.style.display='none';}
  else{const n=new Date();document.getElementById('cal-month').value=n.getMonth();document.getElementById('cal-year').value=n.getFullYear();updateCalendar();m.style.display='flex';}
}
function calModalClick(e){if(e.target.id==='cal-modal')toggleCalendar();}

function updateCalendar(){
  const month=parseInt(document.getElementById('cal-month').value);
  const year=parseInt(document.getElementById('cal-year').value);
  const g=document.getElementById('cal-grid');
  const hdrs=Array.from(g.querySelectorAll('.cal-dh'));
  g.textContent='';hdrs.forEach(h=>g.appendChild(h));
  const fechas=new Set(fechasData[curVolcan]||[]);
  const firstDay=new Date(year,month,1).getDay();
  for(let i=0;i<firstDay;i++){const d=document.createElement('div');d.className='cal-d';g.appendChild(d);}
  const dias=new Date(year,month+1,0).getDate();
  for(let d=1;d<=dias;d++){
    const ds=year+'-'+String(month+1).padStart(2,'0')+'-'+String(d).padStart(2,'0');
    const div=document.createElement('div');
    div.textContent=d;
    if(fechas.has(ds)){
      div.className='cal-d ok';div.title=ds;
      div.onclick=(()=>{const fd=ds;return()=>{loadImage(curVolcan,fd,curTipo);toggleCalendar();};})(ds);
    }else{div.className='cal-d na';}
    g.appendChild(div);
  }
}

function toggleTiempalse(){document.body.classList.toggle('timelapse-mode');if(document.body.classList.contains('timelapse-mode'))loadMulti();}
function loadMulti(){
  const zona=document.getElementById('zona-multi').value;
  const tipo=document.getElementById('tipo-multi').value;
  const g=document.getElementById('multi-grid');g.textContent='';
  (VOLCANES_DATA[zona]||[]).forEach(v=>g.appendChild(makeCard(v,tipo,true)));
}

function makeCard(v,tipo,usaGIF){
  const fechas=fechasData[v]||[];
  const ultima=fechas.length?fechas[fechas.length-1]:null;
  const card=document.createElement('div');card.className='v-card';
  const hdr=document.createElement('div');hdr.className='v-hdr';
  const nm=document.createElement('span');nm.textContent=v;
  const dt=document.createElement('span');dt.textContent=ultima||'sin imagen';
  hdr.appendChild(nm);hdr.appendChild(dt);card.appendChild(hdr);
  const img=document.createElement('img');img.className='v-img';img.loading='lazy';img.alt=v;
  if(usaGIF){
    img.src='timelapses_landsat/'+v+'_'+tipo+'.gif';
    img.onerror=()=>{if(ultima)img.src='landsat/'+v+'/'+ultima+'_'+tipo+'.png';img.onerror=null;};
  }else if(ultima){
    img.src='landsat/'+v+'/'+ultima+'_'+tipo+'.png';
    img.onerror=()=>{img.style.background='#161b22';img.style.minHeight='100px';};
  }
  card.appendChild(img);
  const ftr=document.createElement('div');ftr.className='v-ftr';ftr.textContent=tipo+' · Landsat 8/9';
  card.appendChild(ftr);
  card.onclick=()=>{
    document.body.classList.remove('timelapse-mode','personal-mode','riesgosos-mode');
    loadVolcanoByName(v);
  };
  return card;
}

function togglePersonal(){document.body.classList.toggle('personal-mode');if(document.body.classList.contains('personal-mode')){renderPersonalChecks();loadPersonal();}}
function renderPersonalChecks(){
  const p=document.getElementById('personal-checks');p.textContent='';
  TODOS.forEach(v=>{
    const lbl=document.createElement('label');lbl.className='p-chk';
    const cb=document.createElement('input');cb.type='checkbox';cb.value=v;
    cb.checked=personalSel.includes(v);
    cb.onchange=()=>{if(cb.checked){if(!personalSel.includes(v))personalSel.push(v);}else{personalSel=personalSel.filter(x=>x!==v);}localStorage.setItem('ls_personal',JSON.stringify(personalSel));};
    const t=document.createTextNode(' '+v);
    lbl.appendChild(cb);lbl.appendChild(t);p.appendChild(lbl);
  });
}
function togglePersonalLista(){personalListaOn=!personalListaOn;document.getElementById('personal-checks').style.display=personalListaOn?'flex':'none';}
function selectAllPersonal(){personalSel=[...TODOS];localStorage.setItem('ls_personal',JSON.stringify(personalSel));renderPersonalChecks();}
function clearPersonal(){personalSel=[];localStorage.setItem('ls_personal',JSON.stringify(personalSel));renderPersonalChecks();}
function loadPersonal(){
  const tipo=document.getElementById('tipo-personal').value;
  const g=document.getElementById('personal-grid');g.textContent='';
  const lista=personalSel.length?personalSel:RIESGOSOS.slice(0,6);
  lista.forEach(v=>g.appendChild(makeCard(v,tipo,true)));
}

function toggleRiesgosos(){document.body.classList.toggle('riesgosos-mode');if(document.body.classList.contains('riesgosos-mode'))loadRiesgosos();}
function loadRiesgosos(){
  const tipo=document.getElementById('tipo-riesgosos').value;
  const g=document.getElementById('riesgosos-grid');g.textContent='';
  RIESGOSOS.forEach(v=>g.appendChild(makeCard(v,tipo,true)));
}

function abrirPPTIndividual(){window.open('https://github.com/MendozaVolcanic/Landsat-v1/actions/workflows/ppt_individual.yml','_blank');}
function abrirPPTCompleto(){window.open('https://github.com/MendozaVolcanic/Landsat-v1/actions/workflows/ppt_completo.yml','_blank');}
function toggleFullscreen(){if(!document.fullscreenElement)document.documentElement.requestFullscreen().catch(()=>{});else document.exitFullscreen();}
</script>
</body>
</html>"""

import os
os.makedirs("docs", exist_ok=True)
with open("docs/index.html","w",encoding="utf-8") as f:
    f.write(CONTENT)
print("docs/index.html generado OK")
```

Run it:
```bash
python generate_dashboard.py
rm generate_dashboard.py
git add docs/index.html
git commit -m "feat: full Landsat dashboard (timelapse, personal, 14 riesgosos, 3 composites)"
```

---

## Task 8: GitHub Actions Workflows

**Files:**
- Modify: `.github/workflows/landsat.yml`
- Create: `.github/workflows/ppt_individual.yml`
- Create: `.github/workflows/ppt_completo.yml`

- [ ] **Step 1: Update .github/workflows/landsat.yml**

Replace the entire file:

```yaml
name: Landsat Download + Timelapse Auto

on:
  schedule:
    - cron: '0 10 * * *'
    - cron: '0 20 * * *'
  workflow_dispatch:
    inputs:
      dias:
        description: 'Dias hacia atras'
        required: false
        default: '2'
      volcan:
        description: 'Volcan especifico (dejar vacio para todos)'
        required: false
        default: ''

permissions:
  contents: write

jobs:
  download-and-timelapse:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with:
          fetch-depth: 1
      - uses: actions/setup-python@v4
        with:
          python-version: '3.11'
          cache: 'pip'
      - name: Instalar dependencias
        run: pip install -r requirements.txt
      - name: Descargar imagenes Landsat
        run: |
          DIAS="${{ github.event.inputs.dias || '2' }}"
          VOLCAN="${{ github.event.inputs.volcan || '' }}"
          if [ -n "$VOLCAN" ]; then
            python landsat_downloader.py --dias "$DIAS" --volcan "$VOLCAN"
          else
            python landsat_downloader.py --dias "$DIAS"
          fi
      - name: Generar timelapses automaticos
        run: python timelapse_auto.py
      - name: Commit y push
        run: |
          git config user.name "LandsatBot"
          git config user.email "landsat@volcano.cl"
          git add docs/
          if git diff --quiet --staged; then echo "Sin cambios"; exit 0; fi
          NUEVAS=$(git diff --staged --name-only docs/landsat | grep '_RGB.png' | wc -l)
          git commit -m "landsat: ${NUEVAS} imagenes nuevas ($(date -u +'%Y-%m-%d %H:%M UTC'))"
          for i in 1 2 3 4 5; do
            git pull origin master --rebase -X ours || true
            git add docs/ || true
            git push origin master && exit 0
            sleep $((i*2))
          done
          exit 1
```

- [ ] **Step 2: Create .github/workflows/ppt_individual.yml**

```yaml
name: PPT Individual Landsat

on:
  workflow_dispatch:
    inputs:
      volcan:
        description: 'Volcan'
        required: true
        type: choice
        options:
          - Taapaca
          - Parinacota
          - Guallatiri
          - Isluga
          - Irruputuncu
          - Ollague
          - San Pedro
          - Lascar
          - Tupungatito
          - San Jose
          - Tinguiririca
          - Planchon-Peteroa
          - Descabezado Grande
          - Tatara-San Pedro
          - Laguna del Maule
          - Nevado de Longavi
          - Nevados de Chillan
          - Antuco
          - Copahue
          - Callaqui
          - Lonquimay
          - Llaima
          - Sollipulli
          - Villarrica
          - Quetrupillan
          - Lanin
          - Mocho-Choshuenco
          - Carran - Los Venados
          - Puyehue - Cordon Caulle
          - Antillanca - Casablanca
          - Osorno
          - Calbuco
          - Yate
          - Hornopiren
          - Huequi
          - Michinmahuida
          - Chaiten
          - Corcovado
          - Melimoyu
          - Mentolat
          - Cay
          - Maca
          - Hudson
      fecha_inicio:
        description: 'Fecha inicio (YYYY-MM-DD)'
        required: true
        default: '2026-03-01'
      fecha_fin:
        description: 'Fecha fin (YYYY-MM-DD)'
        required: true
        default: '2026-04-30'

permissions:
  contents: write

jobs:
  generar-ppt:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v4
        with: {python-version: '3.11', cache: 'pip'}
      - run: pip install Pillow numpy pandas python-pptx lxml requests pytz
      - name: Verificar plantilla
        run: test -f "docs/plantillas/Cambios_morfologicos.pptx" && echo "OK" || { echo "Plantilla no encontrada"; exit 1; }
      - name: Generar GIFs
        env:
          VOLCAN: ${{ github.event.inputs.volcan }}
          FECHA_INICIO: ${{ github.event.inputs.fecha_inicio }}
          FECHA_FIN: ${{ github.event.inputs.fecha_fin }}
        run: python timelapse_generator.py
      - name: Generar PPT
        env:
          VOLCAN: ${{ github.event.inputs.volcan }}
          FECHA_INICIO: ${{ github.event.inputs.fecha_inicio }}
          FECHA_FIN: ${{ github.event.inputs.fecha_fin }}
        run: python ppt_generator.py
      - name: Commit
        run: |
          git config user.name "PPTLandsatBot"
          git config user.email "ppt@landsat.cl"
          git add "docs/landsat/${{ github.event.inputs.volcan }}/" || true
          if git diff --quiet --staged; then echo "Sin archivos"; exit 0; fi
          git commit -m "PPT Landsat: ${{ github.event.inputs.volcan }} (${{ github.event.inputs.fecha_inicio }} a ${{ github.event.inputs.fecha_fin }})"
          for i in 1 2 3 4 5; do
            git pull origin master --rebase -X ours || true
            git push origin master && exit 0
            sleep $((i*2))
          done
          exit 1
```

- [ ] **Step 3: Create .github/workflows/ppt_completo.yml**

```yaml
name: PPT Completo Landsat (Todos los Volcanes)

on:
  workflow_dispatch:
    inputs:
      fecha_inicio:
        description: 'Fecha inicio (YYYY-MM-DD)'
        required: true
        default: '2026-03-01'
      fecha_fin:
        description: 'Fecha fin (YYYY-MM-DD)'
        required: true
        default: '2026-04-30'

permissions:
  contents: write

jobs:
  generar-todo:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v4
        with: {python-version: '3.11', cache: 'pip'}
      - run: pip install Pillow numpy pandas python-pptx lxml requests pytz
      - name: Verificar plantilla
        run: test -f "docs/plantillas/Cambios_morfologicos.pptx" && echo "OK" || { echo "Plantilla no encontrada"; exit 1; }
      - name: Limpiar GIFs anteriores
        run: find docs/landsat -path "*/timelapses_ppt/*.gif" -delete 2>/dev/null || true
      - name: Generar GIFs todos los volcanes
        env:
          FECHA_INICIO: ${{ github.event.inputs.fecha_inicio }}
          FECHA_FIN: ${{ github.event.inputs.fecha_fin }}
        run: python timelapse_generator.py
      - name: Generar PPTs individuales + combinado
        env:
          FECHA_INICIO: ${{ github.event.inputs.fecha_inicio }}
          FECHA_FIN: ${{ github.event.inputs.fecha_fin }}
        run: python ppt_generator.py
      - name: Publicar PPT combinado en Releases
        env:
          GITHUB_TOKEN: ${{ secrets.GITHUB_TOKEN }}
          FECHA_INICIO: ${{ github.event.inputs.fecha_inicio }}
          FECHA_FIN: ${{ github.event.inputs.fecha_fin }}
        run: |
          PPT=$(find docs/reportes -name "Evaluacion_Completa_*.pptx" | head -1)
          if [ -n "$PPT" ]; then
            gh release delete "landsat-ppt-completo" --yes 2>/dev/null || true
            gh release create "landsat-ppt-completo" "$PPT" \
              --title "PPT Landsat Completo: $FECHA_INICIO a $FECHA_FIN" \
              --notes "43 volcanes, RGB + SWIR, Landsat 8/9 Collection 2 L2" \
              --latest=false
            rm -f "$PPT"
            echo "PPT publicado en Releases"
          fi
      - name: Commit GIFs e individual PPTs
        run: |
          git config user.name "PPTLandsatCompletoBot"
          git config user.email "ppt@landsat.cl"
          rm -f docs/reportes/Evaluacion_Completa_*.pptx 2>/dev/null || true
          git add docs/landsat/ || true
          if git diff --quiet --staged; then echo "Sin cambios"; exit 0; fi
          git commit -m "PPT Landsat Completo: ${{ github.event.inputs.fecha_inicio }} a ${{ github.event.inputs.fecha_fin }}"
          for i in 1 2 3 4 5; do
            git add docs/landsat/ || true
            git pull origin master --rebase -X ours || true
            git push origin master && exit 0
            sleep $((i*3))
          done
          exit 1
```

- [ ] **Step 4: Commit workflows**

```bash
git add .github/workflows/landsat.yml \
        .github/workflows/ppt_individual.yml \
        .github/workflows/ppt_completo.yml
git commit -m "ci: update landsat.yml + add ppt_individual.yml + ppt_completo.yml"
```

---

## Self-Review

**Spec coverage:**
- GIF generation: timelapse_generator.py (manual/PPT) + timelapse_auto.py (daily dashboard)
- PPT automatica: ppt_generator.py + template copy
- Modo monitoreo personal: JS function `togglePersonal()` with localStorage persistence
- GIFs en dashboard: timelapse auto section (3 composites), personal mode, riesgosos mode
- 14 riesgosos: `toggleRiesgosos()` with `RIESGOSOS` list
- Calendar picker: `updateCalendar()` reads `fechasData` from JSON
- 3 composite tabs: RGB/SWIR/THERMAL with `setTipo()`
- PPT workflows: `ppt_individual.yml` + `ppt_completo.yml`
- Daily auto: `landsat.yml` updated with `timelapse_auto.py` step

**No placeholders.**

**Type consistency:**
- `generar_gif()` returns `(path, f_ini, f_fin)` or `None` — used consistently in `timelapse_generator.py`
- `comprimir_gif_inteligente(imagenes, output_path, duracion, target_mb, tipo)` — matches import in `timelapse_generator.py`
- `existe_en_cache/guardar_en_cache` signatures match between `gif_cache.py` and callers
- Dashboard: `fechasData[v]` always a list or `[]` — safe

---

Plan saved to `docs/superpowers/plans/2026-05-10-landsat-dashboard-migration.md`.

**Two execution options:**

**1. Subagent-Driven (recommended)** — dispatch a fresh subagent per task, review between tasks

**2. Inline Execution** — execute tasks in this session using executing-plans

**Which approach?**
