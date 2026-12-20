# Cron externo de Landsat

## Por qué

USGS publica la escena Landsat L2 alrededor de un día después del paso. Después el panel tarda en
enterarse, porque GitHub ejecuta unas 3 de las 24 corridas horarias que declara `landsat.yml`, y a
horas corridas.

Medido el 2026-12-20 sobre los 40 cambios del marcador `docs/.landsat_last_pub.json` entre el
20-nov y el 19-dic-2026 (hora del commit menos la última `publishDate` que vio el watcher):

| Tramo | Mediana | p90 | Máximo |
|---|---|---|---|
| Publicación USGS a detección (lo que se corrige) | 4,8 h | 13,8 h | 20,5 h |

Es una cota baja: si en un mismo lote entran varias escenas, las primeras esperaron más. Con un
disparo cada hora, ese tramo queda en menos de 1 h más los ~15 min de descarga.

## Cómo funciona

`cron-job.org` dispara `landsat.yml` con `modo: vigilar`. Ese modo pasa por la misma compuerta que
el `schedule`: una consulta M2M Chile entera (gratis, ~1 s) y la descarga de los 43 volcanes sólo
si hay una escena nueva. El disparo manual sin `modo` sigue siendo `completo` (descarga siempre).
El `schedule` de GitHub queda como respaldo. Si el disparo llega con una descarga corriendo, espera
(`concurrency` sin cancelar).

## Pasos que hace Nicolás (después de fusionar)

### 1. Token

Reutilizar el token `copernicus-cron-externo` (fila 35 de `REGISTRO_CREDENCIALES.md`): en
https://github.com/settings/personal-access-tokens abrirlo, **Edit**, Repository access, agregar
`Landsat-v1` y guardar. El valor no cambia, así que el trabajo de Copernicus sigue igual.

### 2. Trabajo en cron-job.org

- Título: `Landsat vigilante`
- URL: `https://api.github.com/repos/MendozaVolcanic/Landsat-v1/actions/workflows/landsat.yml/dispatches`
- Horario (Custom, zona **UTC**): `20 * * * *`
- Advanced, método: `POST`
- Headers: `Accept: application/vnd.github+json`, `Authorization: Bearer ` seguido del token,
  `X-GitHub-Api-Version: 2022-11-28`
- Request body: `{"ref":"master","inputs":{"modo":"vigilar"}}`
- Notificaciones: aviso cuando falla.

**Test run** tiene que responder `204`.

## Verificar

```
gh run list -R MendozaVolcanic/Landsat-v1 -w landsat.yml -L 10
```

Las corridas `workflow_dispatch` deben terminar casi siempre con sólo el job `detectar` (sin
escena nueva). Si alguna baja los 43 volcanes sin escena nueva, el body no llevó `modo: vigilar`.
