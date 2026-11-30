"""Prueba de humo: comprueba que Spark, Iceberg y MinIO se hablan entre si.

Ejecutar desde la carpeta del proyecto, en tu Mac:
    docker compose exec jupyter python3 /opt/spark-notebooks/smoke_test.py
"""
from common import get_spark

spark = get_spark("smoke_test")

print("Spark", spark.version)

spark.sql("CREATE NAMESPACE IF NOT EXISTS lh.db")
spark.sql("DROP TABLE IF EXISTS lh.db.smoke")
spark.sql("CREATE TABLE lh.db.smoke (id BIGINT, valor STRING) USING iceberg")

spark.sql("INSERT INTO lh.db.smoke VALUES (1, 'a'), (2, 'b'), (3, 'c')")
print("\n== Contenido ==")
spark.sql("SELECT * FROM lh.db.smoke ORDER BY id").show()

print("== Snapshots (uno por escritura) ==")
spark.sql("SELECT snapshot_id, operation FROM lh.db.smoke.snapshots").show(truncate=False)

print("== Archivos de datos (en MinIO) ==")
spark.sql("SELECT file_path, record_count, file_size_in_bytes FROM lh.db.smoke.files").show(truncate=False)

spark.stop()
print("OK: la pila funciona")
