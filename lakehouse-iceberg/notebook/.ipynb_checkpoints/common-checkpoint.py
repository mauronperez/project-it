"""Utilidades comunes del proyecto: sesion de Spark con Iceberg + MinIO y medicion.

Uso en un notebook:
    from common import get_spark, timeit
    spark = get_spark("demo")
"""
import time

from pyspark.sql import SparkSession

CATALOGO = "lh"                                  # nombre del catalogo Iceberg
WAREHOUSE = "s3a://lakehouse/warehouse"          # dentro del bucket 'lakehouse'


def get_spark(app_name="lakehouse"):
    return (
        SparkSession.builder
        .master("spark://spark-master:7077")
        .appName(app_name)
        # El driver (este contenedor) debe ser alcanzable por los executors
        .config("spark.driver.host", "jupyter")
        .config("spark.driver.bindAddress", "0.0.0.0")
        .config("spark.executor.memory", "1g")
        .config("spark.cores.max", "2")
        # Iceberg: extensiones SQL y catalogo de tipo hadoop sobre MinIO
        .config("spark.sql.extensions",
                "org.apache.iceberg.spark.extensions.IcebergSparkSessionExtensions")
        .config("spark.sql.catalog.%s" % CATALOGO, "org.apache.iceberg.spark.SparkCatalog")
        .config("spark.sql.catalog.%s.type" % CATALOGO, "hadoop")
        .config("spark.sql.catalog.%s.warehouse" % CATALOGO, WAREHOUSE)
        # S3A contra MinIO
        .config("spark.hadoop.fs.s3a.endpoint", "http://minio:9000")
        .config("spark.hadoop.fs.s3a.access.key", "minioadmin")
        .config("spark.hadoop.fs.s3a.secret.key", "minioadmin")
        .config("spark.hadoop.fs.s3a.path.style.access", "true")
        .config("spark.hadoop.fs.s3a.connection.ssl.enabled", "false")
        .getOrCreate()
    )


def timeit(label, fn):
    """Ejecuta fn() y muestra cuanto tarda. Devuelve los segundos."""
    t0 = time.perf_counter()
    fn()
    dt = time.perf_counter() - t0
    print("%-40s %6.2f s" % (label, dt))
    return dt
