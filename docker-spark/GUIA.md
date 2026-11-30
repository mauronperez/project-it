# Escritura y lectura de Parquet

## La idea central

> **No hay una forma "mejor" de escribir Parquet. Hay una forma mejor para las consultas que se van a hacer.**

Escribir y leer son dos momentos del mismo dato. Lo que decides al **escribir** (cuántos archivos, qué carpetas, en qué orden, con qué compresión) fija cuánto trabajo tendrá Spark al **leer**. Y como el dato se escribe una vez y se lee muchas, optimizar solo el tiempo de escritura lleva a conclusiones equivocadas.

---

## Qué montamos

| Pieza | Rol en el experimento |
|---|---|
| **Spark** (master + worker) | Ejecuta las escrituras y las lecturas |
| **Jupyter** | Donde medimos (es el driver) y desde donde vemos la UI en `:4040` |
| **MinIO** (`s3a://datalake`) | Almacén de objetos donde viven los Parquet |
| **Dataset sintético** (30 M de filas) | Lo bastante grande como para que las diferencias se noten |

Flujo: se genera `raw/ventas` una vez, se reescribe de varias formas en `out/a ... out/f`, y después se lanzan las **mismas consultas** sobre cada variante.

---

## Qué decides al escribir

| Decisión | Cómo | Qué afecta al leer |
|---|---|---|
| **Nº de archivos** | `coalesce(n)`, `repartition(n)` | Cuántas peticiones a MinIO y cuántas tareas |
| **Carpetas por valor** | `partitionBy("anio", "mes")` | Spark puede **saltarse carpetas enteras** |
| **Orden dentro del archivo** | `sortWithinPartitions(col)` | Las estadísticas min/max permiten saltarse bloques |
| **Compresión** | `.option("compression", "zstd")` | Bytes que viajan por red y CPU para descomprimir |

Un `write` genera **un archivo por partición de Spark** (y por carpeta, con `partitionBy`). Por eso, sin controlarlo, el número de archivos es una consecuencia accidental.

---

## Qué ocurre al leer

El coste de una consulta depende de tres cosas, y las tres las fijó la escritura:

1. **Bytes leídos:** columnas pedidas, carpetas no saltadas, bloques no descartados.
2. **Archivos abiertos:** cada uno cuesta una petición HTTP y leer su pie de archivo.
3. **Paralelismo:** cuántas tareas se pueden repartir.

---

## Resultados de escritura (nuestras mediciones)

| Variante | Tiempo | Archivos | MB | MB/archivo |
|---|---|---|---|---|
| A por defecto | 8.35 s | 2 | 268.6 | 134 |
| B `coalesce(1)` | 15.50 s | 1 | 268.6 | 269 |
| C `repartition(8)` | 29.13 s | 8 | 369.2 | 46 |
| D `partitionBy` directo | 21.79 s | 120 | 272.8 | 2.3 |
| E `repartition` + `partitionBy` | 20.47 s | 60 | 272.7 | 4.5 |
| F `coalesce(1)` + `partitionBy` | 37.01 s | 60 | 272.7 | 4.5 |

Una sola ejecución por variante: los tiempos son orientativos. Lo fiable son los **archivos y los MB**.

Observaciones:

- **A gana al escribir** porque no hay shuffle. Eso no la hace la mejor para leer.
- **C pesa un 37 % más.** Hipótesis a comprobar: el shuffle desordena las filas y la codificación de Parquet funciona peor.
- **D, E y F generan archivos de 2-5 MB**, demasiado pequeños para un total de ~270 MB. Es el problema de los archivos pequeños.
- **F es la más lenta** porque una sola tarea escribe las 60 carpetas en serie.

---

## Lo que predice la teoría para la lectura

| Consulta | Quién debería ganar | Por qué |
|---|---|---|
| Filtra por `anio` y `mes` | D, E, F | Leen 1-2 archivos de ~4 MB; A, B y C leen los ~270 MB |
| Filtra por `idproducto` | A, B | D, E y F abren 60-120 archivos pequeños sin poder saltarse ninguno |
| Agrega una columna de todo | A, B | Pocos archivos grandes y sin sobrecarga de peticiones |
| Filtra por `idproducto` con datos ordenados | Variante con `sortWithinPartitions` | Min/max por bloque permite descartar row groups |

Son **hipótesis**, no resultados. El experimento de lectura sirve para confirmarlas o refutarlas.

---

## Cómo se mide la lectura

| Métrica | Dónde | Fiabilidad |
|---|---|---|
| **Archivos y bytes leídos** | UI de Spark `:4040` → SQL → nodo *Scan parquet* | Alta |
| **`PartitionFilters`** | `explain()` | Alta |
| **`PushedFilters`** | `explain()` | Alta |
| **Tiempo** | `time.perf_counter`, mediana de 3-5 ejecuciones (descartando la primera) | Orientativa |

Reglas: mismas condiciones en todas las variantes, un solo cambio por experimento, y **varias consultas de distinto tipo**.

---

## Criterio de decisión

| Si las consultas... | Conviene |
|---|---|
| Filtran casi siempre por una columna de pocos valores (año, mes, canal) | `partitionBy` en ella, con `repartition` por esas columnas antes de escribir |
| Filtran por una columna de muchos valores (`idproducto`) | No particionar por ella; ordenar con `sortWithinPartitions` |
| Leen todo, o muy pocas veces | Pocos archivos grandes (~128 MB a 1 GB) |
| Son muy variadas | Un diseño equilibrado: pocos archivos grandes y, como mucho, una partición gruesa (por año) |

Y siempre: evitar archivos diminutos, y elegir el códec según dónde viven los datos y quién los lee.

---

## Qué es el shuffle?

Es la redistribución de filas entre particiones cuando Spark necesita que ciertos datos acaben juntos. Las filas viajan entre tareas, normalmente entre executors distintos.


## Repartition vs partitionBy

repartition("anio", "mes") opera en la memoria RAM (dentro del clúster de Spark) antes de escribir.

partitionBy("anio", "mes") opera en el disco / S3 (el almacenamiento final) al momento de escribir.

## El (e): Por qué resulta efectivo?


> **"No voy a leer todo el Data Lake ni a escanear los archivos de 2020, 2021, 2022 ni 2023. Como los datos están ordenados en carpetas gracias al partitionBy, voy a ir directamente y de forma quirúrgica a la ruta .../anio=2024/mes=3/".**