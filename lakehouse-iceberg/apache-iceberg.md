# Apache Iceberg
## Fundamentos

El formato de tabla abierto para datos analíticos

---

## Agenda

1. Qué es Iceberg y qué problema resuelve
2. Arquitectura y catálogo
3. Fiabilidad y concurrencia
4. Evolución de esquema y particiones
5. Time travel, ramas y etiquetas
6. SQL y mantenimiento

---

## ¿Qué es Apache Iceberg?

- Un **formato de tabla** abierto para grandes conjuntos de datos analíticos
- Lleva la fiabilidad y sencillez de las tablas SQL al big data
- Varios motores pueden trabajar a la vez sobre las mismas tablas: Spark, Trino, Flink, Presto, Hive, Impala...

**No es** un motor de consultas ni un formato de fichero: organiza ficheros **Parquet, ORC o Avro** mediante metadatos.

---


## Arquitectura

```
Catálogo  ──►  puntero al fichero de metadatos actual
                    │
Metadatos      metadata.json  (esquema, particiones, snapshots)
                    │
               manifest list  (una por snapshot)
                    │
               manifest files (ficheros, particiones, estadísticas)
                    │
Datos          data files (Parquet / ORC / Avro) + delete files
```

Los ficheros no se modifican una vez escritos. Este es el árbol de las versiones 1 a 3 de la especificación.

---

## El catálogo

- Localiza las tablas por nombre y las agrupa en *namespaces*
- Crea, renombra y elimina tablas
- Su función clave: saber cuál es el **metadato actual** de cada tabla

| Catálogo | Dónde guarda la información |
|---|---|
| REST | Servidor con una API estándar |
| Hive Metastore | Metastore de Hive |
| JDBC | Base de datos relacional |
| Nessie | Catálogo transaccional con control de versiones tipo Git |

---

## Snapshots y fiabilidad

- Un **snapshot** es el estado de la tabla en un momento dado
- Cada escritura crea uno nuevo y reutiliza los metadatos que no cambian
- El commit sustituye de forma **atómica** el puntero a los metadatos
- **Aislamiento serializable**
- Los lectores ven una versión consistente **sin bloqueos**

---

## Concurrencia optimista

1. El escritor parte de la versión actual de la tabla
2. Escribe los datos y los nuevos metadatos
3. Intenta el cambio atómico del puntero
4. Si otro escritor confirmó antes, **reintenta** sobre el nuevo estado
5. Si sus supuestos ya no se cumplen, la operación **falla**

Ejemplo: una compactación falla si otro commit eliminó un fichero que iba a reescribir.

---

## Particionado oculto

```sql
CREATE TABLE prod.db.logs (
  level string, message string, event_time timestamp)
USING iceberg
PARTITIONED BY (days(event_time), level);

-- No hace falta filtrar por una columna "event_date"
SELECT level, message FROM prod.db.logs
WHERE event_time BETWEEN '2026-12-01 10:00:00'
                     AND '2026-12-01 12:00:00';
```

Iceberg calcula los valores de partición y descarta los ficheros innecesarios.

---

## Evolución de esquema

- **Añadir, eliminar, renombrar y reordenar** columnas
- **Ampliar tipos**, por ejemplo `int` → `bigint`
- Son cambios de metadatos: **no se reescriben los datos**
- Cada columna tiene un **ID único**: una columna nueva no "resucita" datos antiguos

```sql
ALTER TABLE prod.db.logs ADD COLUMN host string;
ALTER TABLE prod.db.logs RENAME COLUMN message TO msg;
```

---

## Evolución de particiones

```sql
-- Pasar de particionado diario a horario
ALTER TABLE prod.db.logs
REPLACE PARTITION FIELD days(event_time) WITH hours(event_time);
```

- Los datos antiguos conservan su distribución
- Los datos nuevos usan la nueva especificación
- Las consultas no cambian
- El **orden de clasificación** también puede evolucionar

---

## Time travel y rollback

```sql
-- Ver los snapshots disponibles
SELECT * FROM prod.db.logs.snapshots;

-- Consultar el pasado
SELECT * FROM prod.db.logs TIMESTAMP AS OF '2026-12-01 00:00:00';
SELECT * FROM prod.db.logs VERSION AS OF 10963874102873;

-- Volver a un estado anterior
CALL prod.system.rollback_to_snapshot('db.logs', 10963874102873);
```

Las fechas e IDs son ilustrativos. Solo se puede volver a snapshots que no hayan expirado.

---

## Escritura con SQL

```sql
INSERT INTO prod.db.clientes VALUES (1, 'Ana'), (2, 'Luis');

MERGE INTO prod.db.clientes t
USING prod.db.cambios s ON t.id = s.id
WHEN MATCHED THEN UPDATE SET t.nombre = s.nombre
WHEN NOT MATCHED THEN INSERT *;

DELETE FROM prod.db.clientes WHERE id = 2;
```

---

## Actualizaciones a nivel de fila

| Estrategia | Cómo funciona | Favorece |
|---|---|---|
| **Copy-on-write** | Reescribe los ficheros afectados | Lecturas |
| **Merge-on-read** | Registra los borrados aparte y los aplica al leer | Escrituras |

---

## Mantenimiento

```sql
-- Compactar ficheros pequeños
CALL prod.system.rewrite_data_files('db.logs');

-- Expirar snapshots antiguos
CALL prod.system.expire_snapshots(
  table => 'db.logs', older_than => TIMESTAMP '2026-11-01 00:00:00');

-- Eliminar ficheros huérfanos
CALL prod.system.remove_orphan_files(table => 'db.logs');
```

Opcionalmente, `rewrite_manifests` reorganiza los metadatos para acelerar la planificación.

---

## Ideas clave

- Iceberg es una **capa de metadatos** sobre ficheros abiertos
- Commits atómicos y snapshots dan **fiabilidad**
- El esquema y las particiones **evolucionan sin reescribir** la tabla
- **Time travel**, ramas y etiquetas permiten trabajar con versiones
- Las tablas necesitan **mantenimiento** periódico

---

## Referencias

- [Web oficial](https://iceberg.apache.org/)
- [Documentación](https://iceberg.apache.org/docs/latest/)
- [Especificación de tablas](https://iceberg.apache.org/spec/)
- [Primeros pasos con Spark](https://iceberg.apache.org/spark-quickstart/)
- [Terminología](https://iceberg.apache.org/terms/)