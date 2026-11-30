# lakehouse-iceberg

Proyecto aparte del de Parquet/MinIO: mismas piezas (Spark + MinIO + Jupyter), pero con
tablas Apache Iceberg. Estado: **esqueleto sin probar** (ver "Qué hay que verificar").

## Estructura

```
lakehouse-iceberg/
├── docker-compose.yml     # spark-master, spark-worker, jupyter, minio, minio-init
├── Dockerfile             # UNA imagen para master, worker y jupyter, con los jars incluidos
├── notebook/
│   ├── common.py          # get_spark() con Iceberg + S3A, y timeit()
├── data/                  # CSV u otros datos locales (montado en jupyter)
└── README.md
```

## Arranque

```bash
cd lakehouse-iceberg
docker compose build        # descarga los jars de Iceberg y S3A (necesita internet)
docker compose up -d
docker compose ps           # minio-init debe quedar en Exited (0)
```

Si el script termina con `OK: la pila funciona`, Spark, Iceberg y MinIO están conectados.

Para abrir Jupyter, busca el token en los logs: `docker compose logs jupyter` y abre
`http://localhost:8888`. Para parar: `docker compose down` (añade `-v` para borrar MinIO).

## Interfaces

| URL | Qué es |
|---|---|
| http://localhost:8888 | Jupyter |
| http://localhost:8080 | Spark master |
| http://localhost:4040 | UI de la aplicación Spark (solo mientras hay sesión activa) |
| http://localhost:9001 | Consola de MinIO (usuario y clave: `minioadmin`) |

## Separación del proyecto de Parquet

- Sin `container_name`, bucket propio (`lakehouse`) y volumen propio.
- Los puertos publicados coinciden con el otro proyecto: levanta **un stack cada vez**
(`docker compose down` en el otro) o cambia los puertos aquí.

## Qué hay que verificar la primera vez

1. **Versiones:** `iceberg-spark-runtime-3.5_2.12` 1.5.2 con Spark 3.5.1 / Scala 2.12. Si

   hay una versión más nueva compatible, cambia `ICEBERG_VERSION` en el `Dockerfile`.
2. **Jars en el driver:** Jupyter usa `pyspark` instalado con pip. Debería leer los jars de

   `/opt/spark/jars` (la imagen define `SPARK_HOME=/opt/spark`). Comprobación:
    `docker compose exec jupyter bash -c 'echo $SPARK_HOME; ls /opt/spark/jars | grep -E "iceberg|hadoop-aws"'`.
    Si da `ClassNotFoundException` en el driver, hay que añadir `spark.jars` en `common.py`.
3. **Driver alcanzable:** `spark.driver.host=jupyter` en `common.py`. Si los executors no

   conectan, revisa los logs del worker.
4. **Catálogo** `hadoop`**:** vale para una demo con un solo escritor. En un almacén de objetos

   no es seguro con escritores concurrentes; la alternativa es un catálogo JDBC (Postgres).

## Siguientes pasos

- [ ] Decidir el catálogo (`hadoop` o JDBC sobre Postgres)
- [ ] Generar el dataset sintético y escribirlo como tabla Iceberg (`writeTo(...).partitionedBy(...)`)
- [ ] Reutilizar `escribir` / `leer` / `contar` del proyecto de Parquet y comparar
- [ ] Demos: `UPDATE`/`MERGE`, time travel, compactación (`rewrite_data_files`)
