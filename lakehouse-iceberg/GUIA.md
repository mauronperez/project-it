# Conceptos centrales: Lakehouse vs Data Lake. 

## Resumen:

| Operación | Lake (Parquet en carpetas) | Iceberg |
|---|---|---|
| Corregir filas (`UPDATE`) | Reescribir carpetas a mano | `UPDATE` SQL, atómico |
| Borrar filas (`DELETE`) | Reescribir carpetas a mano | `DELETE` SQL, atómico |
| Carga incremental con correcciones | `append` (duplica) o reescribir todo | `MERGE` |
| Volver a una versión anterior | Imposible tras `overwrite` | Time travel y rollback |
| Añadir o renombrar columnas | Rompe lectores o exige reescribir | Cambio de metadatos |
| Partición por mes | Crear columnas `anio` y `mes` | `months(Fecha)`, sin columnas extra |
| Reagrupar archivos pequeños | `repartition` y reescribir | `rewrite_data_files` |
| Saber qué archivos hay | Listar carpetas en MinIO | Consultar `.files` |