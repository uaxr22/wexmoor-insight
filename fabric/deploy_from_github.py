"""Deploy Wexmoor Insight into a Microsoft Fabric workspace straight from GitHub.

Run inside a Fabric notebook (PySpark) in the target workspace:

    import requests; exec(requests.get("https://raw.githubusercontent.com/uaxr22/wexmoor-insight/main/fabric/deploy_from_github.py").text)

Steps (each logged):
  1. Load powerbi/data/*.csv from the repo into lakehouse tables dbo.<name>, reconcile row counts.
  2. Create or update the semantic model from fabric/WexmoorInsight.SemanticModel (Fabric REST API).
  3. Create or update the report from fabric/WexmoorInsight.Report, bound to that model.
  4. Refresh the semantic model and wait for the result.
  5. Run the DAX regression query DAX-001 in the service and compare with the oracle expectation.

Uses the notebook user's own identity (notebookutils tokens). No secrets are stored.
"""
import base64
import json
import time

import requests

REPO_RAW = "https://raw.githubusercontent.com/uaxr22/wexmoor-insight/main/"
WORKSPACE_ID = "6c0b6bd3-c3d5-42be-861c-534601f2d8c6"
LAKEHOUSE_ID = "73b2b53e-c5a9-4701-a3da-d59f1f57d0bf"
MODEL_NAME = REPORT_NAME = "WexmoorInsight"
FABRIC_API = "https://api.fabric.microsoft.com/v1"
PBI_API = "https://api.powerbi.com/v1.0/myorg"


def log(msg):
    print(time.strftime("%H:%M:%S"), msg, flush=True)


def raw(path):
    r = requests.get(REPO_RAW + path, timeout=120)
    r.raise_for_status()
    return r.text


def token(audience):
    return notebookutils.credentials.getToken(audience)  # noqa: F821 - provided by the Fabric runtime


def fabric(method, path, body=None):
    h = {"Authorization": f"Bearer {token('https://api.fabric.microsoft.com')}", "Content-Type": "application/json"}
    r = requests.request(method, FABRIC_API + path, headers=h, json=body, timeout=120)
    if r.status_code == 202:  # long-running operation
        op = r.headers.get("x-ms-operation-id")
        loc = r.headers.get("Location")
        for _ in range(120):
            time.sleep(int(r.headers.get("Retry-After", 5)))
            s = requests.get(loc or f"{FABRIC_API}/operations/{op}", headers=h, timeout=60).json()
            if s.get("status") in ("Succeeded", "Failed"):
                if s["status"] == "Failed":
                    raise RuntimeError(f"{method} {path} failed: {json.dumps(s)[:2000]}")
                res = requests.get(f"{FABRIC_API}/operations/{op}/result", headers=h, timeout=60)
                return res.json() if res.status_code == 200 and res.text else s
        raise TimeoutError(f"{method} {path} did not finish")
    if r.status_code >= 400:
        raise RuntimeError(f"{method} {path} -> {r.status_code}: {r.text[:2000]}")
    return r.json() if r.text else {}


def part(path, text):
    return {"path": path, "payload": base64.b64encode(text.encode("utf-8")).decode(), "payloadType": "InlineBase64"}


def upsert(kind, name, parts):
    items = fabric("GET", f"/workspaces/{WORKSPACE_ID}/{kind}").get("value", [])
    existing = next((i for i in items if i["displayName"] == name), None)
    if existing:
        fabric("POST", f"/workspaces/{WORKSPACE_ID}/{kind}/{existing['id']}/updateDefinition", {"definition": {"parts": parts}})
        log(f"{kind}: updated {name} ({existing['id']})")
        return existing["id"]
    created = fabric("POST", f"/workspaces/{WORKSPACE_ID}/{kind}", {"displayName": name, "definition": {"parts": parts}})
    item_id = created.get("id") or next(i["id"] for i in fabric("GET", f"/workspaces/{WORKSPACE_ID}/{kind}")["value"]
                                         if i["displayName"] == name)
    log(f"{kind}: created {name} ({item_id})")
    return item_id


# ---------------------------------------------------------------------------------------------- 1. lakehouse
def load_lakehouse():
    import pandas as pd
    from pyspark.sql.types import StringType, StructField, StructType
    root = f"abfss://{WORKSPACE_ID}@onelake.dfs.fabric.microsoft.com/{LAKEHOUSE_ID}/Tables/dbo"
    model = json.loads(raw("fabric/WexmoorInsight.SemanticModel/model.bim"))
    tables = [t["name"] for t in model["model"]["tables"]]
    for t in tables:
        pdf = pd.read_csv(REPO_RAW + f"powerbi/data/{t}.csv", dtype=str, keep_default_na=False)
        pdf = pdf.astype(object).where(pdf != "", None)
        schema = StructType([StructField(c, StringType(), True) for c in pdf.columns])
        spark.createDataFrame(pdf.values.tolist(), schema).write.format("delta").mode("overwrite") \
            .option("overwriteSchema", "true").save(f"{root}/{t}")  # noqa: F821 - spark from runtime
        n = spark.read.format("delta").load(f"{root}/{t}").count()  # noqa: F821
        assert n == len(pdf), f"{t}: wrote {n}, export has {len(pdf)}"
        log(f"lakehouse dbo.{t}: {n:,} rows (reconciled)")
    return tables


# ---------------------------------------------------------------------------------------------- 2-3. items
def deploy_items():
    model_id = upsert("semanticModels", MODEL_NAME, [
        part("model.bim", raw("fabric/WexmoorInsight.SemanticModel/model.bim")),
        part("definition.pbism", raw("fabric/WexmoorInsight.SemanticModel/definition.pbism")),
    ])
    ws_name = fabric("GET", f"/workspaces/{WORKSPACE_ID}")["displayName"]
    pbir = {"version": "4.0", "datasetReference": {"byConnection": {
        "connectionString": f"Data Source=powerbi://api.powerbi.com/v1.0/myorg/{ws_name};Initial Catalog={MODEL_NAME};Integrated Security=ClaimsToken",
        "pbiServiceModelId": None, "pbiModelVirtualServerName": "sobe_wowvirtualserver",
        "pbiModelDatabaseName": model_id, "name": "EntityDataSource", "connectionType": "pbiServiceXmlaStyleLive"}}}
    report_id = upsert("reports", REPORT_NAME, [
        part("definition.pbir", json.dumps(pbir)),
        part("report.json", raw("fabric/WexmoorInsight.Report/report.json")),
    ])
    return model_id, report_id


# ---------------------------------------------------------------------------------------------- 4. refresh
def refresh(model_id):
    h = {"Authorization": f"Bearer {token('pbi')}", "Content-Type": "application/json"}
    url = f"{PBI_API}/groups/{WORKSPACE_ID}/datasets/{model_id}/refreshes"
    r = requests.post(url, headers=h, json={"notifyOption": "NoNotification"}, timeout=60)
    if r.status_code >= 400:
        log(f"refresh could not start: {r.status_code} {r.text[:1000]}")
        return False
    for _ in range(90):
        time.sleep(10)
        last = requests.get(url + "?$top=1", headers=h, timeout=60).json()["value"][0]
        if last["status"] in ("Completed", "Failed", "Disabled", "Cancelled"):
            log(f"refresh {last['status']}" + (f": {last.get('serviceExceptionJson')}" if last["status"] != "Completed" else ""))
            return last["status"] == "Completed"
    log("refresh still running after 15 minutes")
    return False


# ---------------------------------------------------------------------------------------------- 5. DAX test
def dax_test():
    import sempy.fabric as sf
    expected = json.loads(raw("tests/dax/expected/DAX-001.json"))["rows"][0]
    df = sf.evaluate_dax(MODEL_NAME, raw("tests/dax/queries/DAX-001_headline_kpis.dax"), workspace=WORKSPACE_ID)
    actual = {c.strip("[]").split("[")[-1].rstrip("]"): df.iloc[0][c] for c in df.columns}
    fails = []
    for k, v in expected.items():
        a = actual.get(k)
        ok = (v is None and a is None) or (a is not None and abs(float(a) - float(v)) <= 1e-9 * max(1, abs(float(v))))
        log(f"  {'PASS' if ok else 'FAIL'} {k}: expected {v} actual {a}")
        fails += [] if ok else [k]
    log("DAX-001 in Fabric: " + ("PASSED" if not fails else f"FAILED {fails}"))
    return not fails


log("Step 1/5 load lakehouse")
load_lakehouse()
log("Step 2-3/5 deploy semantic model and report")
MODEL_ID, REPORT_ID = deploy_items()
log("Step 4/5 refresh semantic model")
REFRESHED = refresh(MODEL_ID)
if REFRESHED:
    log("Step 5/5 DAX regression test (DAX-001)")
    dax_test()
else:
    log("Step 5/5 skipped: set the semantic model's data source credentials (Settings > Data source credentials > "
        "Edit > OAuth2), then run this cell again.")
log(f"Report: https://app.fabric.microsoft.com/groups/{WORKSPACE_ID}/reports/{REPORT_ID}")
