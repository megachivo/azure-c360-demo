# Databricks notebook source
# MAGIC %md
# MAGIC # Simulator: new CRM export files land in ADLS Gen2
# MAGIC
# MAGIC Copies the next `files` user JSON files from `_seed/users_incoming/` to `crm/users/` in the
# MAGIC ADLS **landing** container. Each new blob fires an Event Grid `BlobCreated` event into the
# MAGIC queue that Databricks manages for the external location, so the next pipeline update
# MAGIC ingests **only these files** with no directory listing.
# MAGIC
# MAGIC When the staged files run out, it writes a brand-new synthetic users file instead.
# MAGIC
# MAGIC > To show it from the Azure side instead, run `scripts/drop_new_users.sh` (az CLI upload).

# COMMAND ----------

dbutils.widgets.text("landing_volume", "/Volumes/c360_azure/retail/landing")
dbutils.widgets.text("files", "10")
landing = dbutils.widgets.get("landing_volume")
n_files = int(dbutils.widgets.get("files"))

incoming = f"{landing}/_seed/users_incoming"
target = f"{landing}/crm/users"

# COMMAND ----------

import json, uuid, random, datetime

try:
    staged = sorted(f for f in dbutils.fs.ls(incoming) if f.name.endswith(".json"))
except Exception:
    staged = []

moved = []
for f in staged[:n_files]:
    dbutils.fs.cp(f.path, f"{target}/{f.name}")
    dbutils.fs.rm(f.path)
    moved.append(f.name)

if moved:
    print(f"Dropped {len(moved)} CRM file(s) into {target}:")
    for name in moved:
        print("  ", name)
else:
    # Staged files exhausted: create one new export with 200 synthetic customers.
    sample = spark.read.json(f"{target}").limit(2000).toPandas().sample(200)
    now = datetime.datetime.utcnow().strftime("%m-%d-%Y %H:%M:%S")
    lines = []
    for r in sample.to_dict("records"):
        r = {k: v for k, v in r.items() if not k.startswith("_")}
        r["id"] = str(uuid.uuid4())
        r["creation_date"] = now
        r["last_activity_date"] = now
        r["churn"] = random.random() < 0.3
        lines.append(json.dumps(r, default=str))
    name = f"crm_export_{datetime.datetime.utcnow():%Y%m%d_%H%M%S}.json"
    dbutils.fs.put(f"{target}/{name}", "\n".join(lines), overwrite=False)
    moved = [name]
    print(f"Wrote synthetic CRM export {target}/{name} (200 new customers)")

dbutils.notebook.exit(json.dumps(moved))
