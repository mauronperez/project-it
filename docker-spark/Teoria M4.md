# Base teórica: rendimiento con Spark, Parquet y almacenamiento de objetos

Introducción a la parte práctica. Objetivo de la sesión: **aprender a decidir cómo escribir los datos según cómo se van a leer**, midiendo y no suponiendo.

---

## 1. Qué vamos a montar

| Pieza | Rol |
|---|---|
| **Spark** (master + worker) | Motor de cómputo distribuido |
| **Jupyter** | Donde escribimos y medimos los experimentos (es el *driver*) |
| **MinIO** | Almacenamiento de objetos compatible con S3 (el "data lake") |
| **Parquet** | Formato de archivo columnar en el que guardamos los datos |

Flujo: Spark lee y escribe Parquet en MinIO por el protocolo S3 (conector `s3a://`).

---

## 2. Qué es un data lake y qué habría pasado sin él

Un **data lake** es un repositorio donde se guardan datos en archivos (Parquet, CSV, JSON...) con el esquema aplicado **al leer** (*schema on read*). La capa física suele ser un almacén de objetos (S3, MinIO, Azure Blob, GCS) o HDFS. MinIO no es "el data lake" en sí: es la **capa de almacenamiento** sobre la que se monta.

### Alternativas y qué cambia

| Opción | Cómo funciona | Límites |
|---|---|---|
| **Disco local** (lo que tendríamos con solo `./data`) | Los archivos viven en una máquina | No escala; solo funciona si todos los procesos ven el mismo disco |
| **HDFS** | Almacenamiento distribuido acoplado al clúster Hadoop | Más operación (NameNode, DataNodes); cómputo y datos van juntos |
| **Base de datos / data warehouse** | Los datos se cargan en tablas con esquema fijo (*schema on write*) | Cargar es costoso, formatos cerrados, normalmente más caro por TB |
| **Almacén de objetos (MinIO/S3)** | Archivos en buckets, accesibles por HTTP | Latencia por petición, sin renombrado real |

### El punto clave: almacenamiento compartido

Cuando Spark escribe, **cada executor escribe sus propios archivos en paralelo** en el mismo destino. Eso exige que todos vean el mismo almacenamiento.

- En nuestra maqueta, `./data` está montado en todos los contenedores, así que *parece* que el disco local basta. Funciona solo porque todo corre en **una misma máquina**.
- En un clúster real con varias máquinas, cada worker escribiría en su disco local y el resultado quedaría **repartido e incompleto**; ningún nodo vería el conjunto. Hace falta un almacenamiento común.

### Qué aporta separar almacenamiento y cómputo

- **Escalan por separado:** más datos no obliga a comprar más CPU, y al revés.
- **Cómputo efímero:** se puede apagar el clúster sin perder datos.
- **Varios motores sobre los mismos datos:** Spark, Trino, DuckDB, pandas...
- **Coste:** los objetos son baratos por TB.

### Qué se pierde

- **Localidad de datos.** En Hadoop el cómputo se mueve a donde está el bloque; aquí los datos viajan por red.
- **Operaciones atómicas.** Un almacén de objetos no tiene "renombrar" real, y el *commit* de una escritura se hace copiando y borrando.
- **Coste por petición.** Cada archivo es una petición HTTP: miles de archivos pequeños penalizan mucho.

Conclusión: sin almacén de objetos (o HDFS) el ejercicio funciona en local, pero no representa lo que ocurre en producción, y los problemas de archivos pequeños se ven menos.

---

## 3. Parquet: por qué es rápido

Parquet es un formato **columnar**: guarda los valores de una columna juntos, en vez de fila a fila.

```
Archivo Parquet
└── Row group (p. ej. ~128 MB)
    └── Column chunk (una columna)
        └── Páginas comprimidas
Pie del archivo: esquema + estadísticas (min/max, nulos) por row group
```

Ventajas para el rendimiento:

1. **Lectura de columnas** (*column pruning*): `SELECT importe` no lee las otras 20 columnas.
2. **Estadísticas min/max** por row group: si filtras `idproducto = 154` y un grupo tiene rango 200-300, **se salta entero** (*predicate pushdown*).
3. **Compresión y codificación eficaces:** columnas con pocos valores distintos (año, canal) se comprimen muchísimo (diccionario, RLE).
4. **Esquema incluido** en el archivo.

Ojo: los nombres de columna importan. Hive/Hue no acepta espacios, mientras que Spark sí.

---

## 4. Dos significados de "partición"

Es la fuente de confusión más habitual.

| | Partición de **Spark** | Partición de **disco** (`partitionBy`) |
|---|---|---|
| Qué es | Trozo del DataFrame en memoria que procesa una tarea | Subcarpeta según el valor de una columna |
| Se controla con | `repartition`, `coalesce`, `spark.sql.shuffle.partitions` | `.write.partitionBy("anio", "mes")` |
| Efecto | Paralelismo y **número de archivos al escribir** | Permite **saltarse carpetas al leer** |

```
ventas/
├── anio=2026/mes=7/part-0000.parquet
└── anio=2026/mes=8/part-0000.parquet
```

Un `write` genera **un archivo por partición de Spark** (y por carpeta, si usas `partitionBy`). Por eso a veces salen varios archivos "sin pedirlo".

---

## 5. `coalesce`, `repartition` y `partitionBy`

| Operación | Qué hace | Coste | Cuándo |
|---|---|---|---|
| `coalesce(n)` | Reduce particiones **sin shuffle completo** | Bajo | Reducir archivos de forma barata |
| `repartition(n)` | Reparte de forma pareja **con shuffle** | Medio-alto | Aumentar particiones o equilibrar |
| `repartition(cols)` | Agrupa filas por columnas | Medio-alto | Antes de `partitionBy` |
| `partitionBy(cols)` | Divide en carpetas por valor | Variable | Si se filtra casi siempre por esas columnas |

Advertencias:

- **`coalesce(1)`** puede reducir también el paralelismo del cálculo previo: todo corre en una sola tarea. Con cálculos pesados, `repartition(1)` evita eso a cambio de un shuffle.
- **`partitionBy` sin `repartition`** multiplica los archivos: cada tarea escribe en cada carpeta que le toca.
- Un solo archivo grande no se puede leer en paralelo si es **una única unidad no divisible**; Parquet sí es divisible por row groups.

---

## 6. El problema de los archivos pequeños

Muchos archivos diminutos son malos en cualquier sistema, y peores en almacenes de objetos:

- Cada archivo implica listar, abrir, leer el pie del archivo: **una o varias peticiones HTTP**.
- Se crean muchas tareas pequeñas, y el tiempo se va en planificación.
- En HDFS, además, cada archivo ocupa memoria en el NameNode.

Referencia práctica: archivos de **unos 128 MB a 1 GB**. Y no particionar por columnas con muchos valores distintos (`IdCliente`, `IdVenta`).

---

## 7. Compresión

Parquet comprime por página, así que **sigue siendo divisible** aunque uses gzip (a diferencia de un `.csv.gz`).

| Códec | Tamaño | Velocidad | Nota |
|---|---|---|---|
| `uncompressed` | Mayor | Más rápida | Mueve más bytes por red |
| `snappy` | Medio | Muy rápida | Valor por defecto en Spark |
| `lz4` | Medio | Muy rápida | Similar a snappy |
| `zstd` | Pequeño | Media-rápida | Buen equilibrio (Spark 3.2+) |
| `gzip` | Pequeño | Lenta | Datos que se leen poco |

Criterio: leer cuesta **CPU para descomprimir + tiempo de transferencia**. En disco local la transferencia es casi gratis; en un almacén de objetos pesa más, y comprimir mejor puede compensar.

Compatibilidad: algunas herramientas antiguas (como el lector de Parquet de Hue) han fallado con snappy. Tampoco es solo cuestión de velocidad.

---

## 8. Escritura frente a lectura: ¿cuál es la más rápida *de verdad*?

Medir cuánto tarda **escribir** cada variante no dice cuál será mejor para **leer**. Son dos costes distintos, y rara vez se optimizan a la vez.

> **Los datos se escriben una vez y se leen muchas.** Un `partitionBy` puede hacer la escritura más lenta y las lecturas mucho más rápidas. Lo que importa es el coste total a lo largo de la vida del dato.

### Cómo decidir: parte del patrón de lectura

Antes de elegir una estrategia de escritura hay que responder:

1. ¿Qué **consultas** se harán más a menudo?
2. ¿Por qué **columnas se filtra**? ¿Cuántos valores distintos tienen?
3. ¿Qué **columnas se leen**? ¿Todas o pocas?
4. ¿Cuántas **veces** se leerá cada dato?
5. ¿Qué **herramientas** lo leerán (Spark, Hive, pandas...)?

### Cómo medirlo

Se escribe cada variante, y después se ejecutan **las mismas consultas representativas** sobre todas.

| Métrica | Dónde verla | Fiabilidad en la maqueta |
|---|---|---|
| **Bytes leídos** y **archivos leídos** | Spark UI → pestaña *SQL* → nodo *Scan parquet* | Alta |
| **Poda de particiones** | `explain()` → `PartitionFilters` | Alta |
| **Filtros empujados al archivo** | `explain()` → `PushedFilters` | Alta |
| **Número y tamaño de archivos** | Función `contar(path)` | Alta |
| **Tiempo de ejecución** | `time.perf_counter` | Orientativa |

Para los tiempos:

- Repite **3-5 veces** y usa la mediana. Descarta la primera ejecución (arranque y cachés).
- Ejecuta con **las mismas condiciones**: mismos cores, misma memoria, mismo códec.
- Cambia **una sola variable** por experimento.
- Usa **varias consultas**: una que filtra por la columna de partición, otra por una que no lo es, otra que lee pocas columnas y otra que agrega todo. Una variante que gana en una puede perder en otra.

### Amortización: cuándo compensa pagar más al escribir

```
Consultas necesarias = coste extra de escritura / ahorro por consulta
```

Si una variante tarda 30 s más en escribirse y ahorra 5 s por consulta, se amortiza a partir de la sexta consulta. Si el dato se lee una sola vez, no compensa.

### Qué esperar normalmente

| Consulta | Gana |
|---|---|
| Filtra por la columna de partición | Datos con `partitionBy` en esa columna |
| Filtra por otra columna | Sin gran diferencia; mejora si se ordena con `sortWithinPartitions` por ella |
| Lee pocas columnas | Cualquier Parquet (column pruning) |
| Agregación sobre todo | Pocos archivos de tamaño adecuado |
| Pocos datos | Casi todas empatan; la diferencia solo aparece con volumen |

---

## 9. Límites de esta maqueta

- Todo corre en un portátil, con un worker y MinIO en el mismo equipo: **no hay red real**.
- Los **tiempos son orientativos**; los **bytes, archivos y planes** son fiables.
- Con datos pequeños, casi todas las variantes empatan. Por eso se usa un dataset sintético grande.
- Los datos sintéticos comprimen distinto que los reales: `rand()` apenas comprime, un id secuencial comprime muchísimo.
- No generalizar: "`coalesce(1)` va bien" en un dataset pequeño no implica que valga con cientos de GB.

---

## 10. Resumen para llevarse

1. Sin almacenamiento compartido, **no hay escritura distribuida**: por eso el data lake.
2. Parquet es rápido porque **no lee lo que no necesita** (columnas y row groups).
3. Un `write` genera **un archivo por partición de Spark**; se controla con `coalesce` y `repartition`.
4. `partitionBy` sirve para **leer menos**, y debe ir con columnas de pocos valores.
5. Evitar los **archivos pequeños**, sobre todo en almacenes de objetos.
6. El mejor códec depende de **dónde están los datos** y **qué herramientas los leen**.
7. **No se decide por el tiempo de escritura:** se decide midiendo las lecturas que se van a hacer.

---

## 11. Preguntas para abrir la sesión

- ¿Qué pasaría si dos workers escribieran en discos locales distintos?
- Si escribimos una vez y leemos cien, ¿qué nos importa más?
- ¿Por qué particionar por `IdCliente` sería un error?
- ¿Qué tendríamos que medir para afirmar que una variante es mejor?