# Databricks notebook source
# MAGIC %md
# MAGIC ### Workshop configuration
# MAGIC Shared by every workshop notebook through `%run ./_config`. All settings come from the
# MAGIC deployed **c360_azure_ingestion** pipeline (catalog, schema, Azure names), so nothing is
# MAGIC hard-coded.

# COMMAND ----------

import json
from databricks.sdk import WorkspaceClient

w = WorkspaceClient()

_pipelines = [p for p in w.pipelines.list_pipelines() if (p.name or "").endswith("c360_azure_ingestion")]
assert _pipelines, "Pipeline c360_azure_ingestion not found. Deploy the bundle first (databricks bundle deploy -t classic)."
PIPELINE_ID = _pipelines[0].pipeline_id
_spec = w.pipelines.get(PIPELINE_ID).spec
_conf = _spec.configuration or {}

CATALOG = _spec.catalog
SCHEMA = _spec.schema or _spec.target
LANDING = _conf["c360.landing_volume"]               # /Volumes/<catalog>/<schema>/landing
FOREIGN_CATALOG = _conf["c360.foreign_catalog"]      # azsql_erp
SECRET_SCOPE = _conf["c360.secret_scope"]            # Key Vault-backed scope
EH_NAMESPACE = _conf["c360.eventhub_namespace"]
EH_NAME = _conf["c360.eventhub_name"]

# Hands-on exercises write to their own schema so they never touch the pipeline's tables.
WORKSHOP_SCHEMA = f"{CATALOG}.workshop"
WORKSHOP_VOLUME = f"/Volumes/{CATALOG}/workshop/scratch"

WORKSPACE_URL = "https://" + spark.conf.get("spark.databricks.workspaceUrl")
IMG = "https://raw.githubusercontent.com/megachivo/azure-c360-demo/main/docs/images"

# Federation to Azure SQL goes over a private endpoint in the workspace VNet → classic compute.
try:
    ON_CLASSIC = bool(spark.conf.get("spark.databricks.clusterUsageTags.clusterId", None))
except Exception:  # serverless does not expose cluster tags
    ON_CLASSIC = False


def eventhubs_kafka_options(**extra):
    """Kafka options for the Event Hubs namespace; the connection string comes from Key Vault."""
    conn = dbutils.secrets.get(SECRET_SCOPE, "eventhub-connection-string")
    opts = {
        "kafka.bootstrap.servers": f"{EH_NAMESPACE}.servicebus.windows.net:9093",
        "kafka.security.protocol": "SASL_SSL",
        "kafka.sasl.mechanism": "PLAIN",
        "kafka.sasl.jaas.config": (
            "kafkashaded.org.apache.kafka.common.security.plain.PlainLoginModule required "
            f'username="$ConnectionString" password="{conn}";'
        ),
        "kafka.request.timeout.ms": "60000",
    }
    opts.update(extra)
    return opts


def azure_sql_jdbc():
    """JDBC URL + properties for writing new ERP orders (the simulator in notebook 06)."""
    host = w.connections.get(_connection_name()).options["host"]
    url = f"jdbc:sqlserver://{host}:1433;database=erp;encrypt=true;trustServerCertificate=false;loginTimeout=30"
    props = {"user": dbutils.secrets.get(SECRET_SCOPE, "sql-user"),
             "password": dbutils.secrets.get(SECRET_SCOPE, "sql-password"),
             "driver": "com.microsoft.sqlserver.jdbc.SQLServerDriver"}
    return url, props


def _connection_name():
    return w.catalogs.get(FOREIGN_CATALOG).connection_name


def show_image(name, width="100%"):
    displayHTML(f'<img src="{IMG}/{name}.png" style="width:{width};max-width:1400px">')


def link(label, path):
    sep = "&" if "?" in path else "?"
    return f'<a href="{WORKSPACE_URL}{path}{sep}o={w.get_workspace_id()}" target="_blank">{label}</a>'


def pipeline_events(update_id=None, max_events=5000):
    """Pipeline event log through the REST API (works on any compute; the event_log() SQL
    function needs shared compute or a SQL warehouse)."""
    token, seen = None, 0
    while seen < max_events:
        q = {"max_results": 250, **({"page_token": token} if token else {})}
        resp = w.api_client.do("GET", f"/api/2.0/pipelines/{PIPELINE_ID}/events", query=q)
        for e in resp.get("events", []):
            seen += 1
            if update_id and e.get("origin", {}).get("update_id") != update_id:
                continue
            yield e
        token = resp.get("next_page_token")
        if not token:
            break


def flow_rows_written(update_id):
    rows = {}
    for e in pipeline_events(update_id):
        fp = e.get("details", {}).get("flow_progress", {})
        # streaming flows report rows per micro-batch (RUNNING events); MVs report them on COMPLETED
        if e.get("event_type") == "flow_progress" and "num_output_rows" in fp.get("metrics", {}):
            flow = e["origin"]["flow_name"].split(".")[-1]
            rows[flow] = rows.get(flow, 0) + int(fp["metrics"]["num_output_rows"] or 0)
    return rows


def expectation_metrics():
    agg = {}
    for e in pipeline_events():
        for x in e.get("details", {}).get("flow_progress", {}).get("data_quality", {}).get("expectations", []) or []:
            k = (x.get("dataset", "").split(".")[-1], x["name"])
            p, f = agg.get(k, (0, 0))
            agg[k] = (p + int(x.get("passed_records", 0)), f + int(x.get("failed_records", 0)))
    return [(t, n, p, f, round(100 * f / (p + f), 2) if p + f else 0.0) for (t, n), (p, f) in sorted(agg.items(), key=lambda kv: -kv[1][1])]


def summary_counts():
    rows = spark.table(f"{CATALOG}.{SCHEMA}.c360_ingestion_summary").select("azure_source", "rows").collect()
    return {r.azure_source: r.rows for r in rows}


spark.sql(f"CREATE SCHEMA IF NOT EXISTS {WORKSHOP_SCHEMA} COMMENT 'Scratch space for workshop exercises'")
spark.sql(f"CREATE VOLUME IF NOT EXISTS {WORKSHOP_SCHEMA}.scratch COMMENT 'Checkpoints and files for workshop exercises'")

print(json.dumps({
    "pipeline_id": PIPELINE_ID, "catalog": CATALOG, "schema": SCHEMA, "landing_volume": LANDING,
    "foreign_catalog": FOREIGN_CATALOG, "secret_scope": SECRET_SCOPE,
    "eventhub": f"{EH_NAMESPACE}/{EH_NAME}", "workshop_schema": WORKSHOP_SCHEMA, "classic_compute": ON_CLASSIC,
}, indent=2))
if not ON_CLASSIC:
    print("\n⚠️  Attach to the c360-presenter cluster: Azure SQL federation needs the workspace-VNet private endpoint.")
