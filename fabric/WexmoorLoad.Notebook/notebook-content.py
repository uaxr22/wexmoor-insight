# Fabric notebook source

# METADATA ********************

# META {
# META   "kernel_info": {
# META     "name": "synapse_pyspark"
# META   },
# META   "dependencies": {}
# META }

# MARKDOWN ********************

# # Wexmoor Insight - load lakehouse
# Run this once (and after each new export) before refreshing the WexmoorInsight semantic model.

# CELL ********************

# Loads the Wexmoor warehouse export (powerbi/data/*.csv in the GitHub repo) into lakehouse tables dbo.<name>.
# Columns are stored as text exactly as exported; the semantic model types them (same as the CSV path).
import pandas as pd
from pyspark.sql.types import StructType, StructField, StringType

BASE = "https://raw.githubusercontent.com/uaxr22/wexmoor-insight/main/powerbi/data/"
ROOT = "abfss://6c0b6bd3-c3d5-42be-861c-534601f2d8c6@onelake.dfs.fabric.microsoft.com/73b2b53e-c5a9-4701-a3da-d59f1f57d0bf/Tables/dbo"
TABLES = ['dim_date', 'dim_site', 'dim_specialty', 'dim_patient', 'fact_ed_attendance', 'fact_referral', 'fact_admission', 'etl_control', 'dq_rule_summary', 'sec_user_site']

results = []
for t in TABLES:
    pdf = pd.read_csv(BASE + t + ".csv", dtype=str, keep_default_na=False)
    pdf = pdf.astype(object).where(pdf != "", None)
    schema = StructType([StructField(c, StringType(), True) for c in pdf.columns])
    sdf = spark.createDataFrame(pdf.values.tolist(), schema)
    sdf.write.format("delta").mode("overwrite").option("overwriteSchema", "true").save(f"{ROOT}/{t}")
    results.append((t, len(pdf)))
    print(f"{t}: {len(pdf):,} rows")

# Reconciliation: rows written must equal rows in the export (TC-SIT-001 in Fabric)
for t, n in results:
    m = spark.read.format("delta").load(f"{ROOT}/{t}").count()
    assert m == n, f"{t}: wrote {m} rows, export has {n}"
print("All", len(results), "tables loaded and reconciled")

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }
