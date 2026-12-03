"""Deploy the Power BI semantic model + report to a Fabric / Power BI workspace and refresh it.

    python deploy/deploy.py --environment TEST --workspace-id <guid> [--refresh]

* Publishes powerbi/*.SemanticModel and powerbi/*.Report with fabric-cicd.
* powerbi/parameter.yml swaps the CSV source for Azure SQL and sets the server per environment.
* --refresh triggers a dataset refresh and waits for completion (TC-SIT-002).
* Writes PBI_DATASET_ID to $GITHUB_OUTPUT / ##vso variable so the DAX regression stage can use it.

Auth: service principal from env AZURE_TENANT_ID, AZURE_CLIENT_ID, AZURE_CLIENT_SECRET.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATASET_NAME = "WexmoorInsight"
PBI_SCOPE = "https://analysis.windows.net/powerbi/api/.default"


def credential():
    from azure.identity import ClientSecretCredential
    return ClientSecretCredential(os.environ["AZURE_TENANT_ID"], os.environ["AZURE_CLIENT_ID"], os.environ["AZURE_CLIENT_SECRET"])


def pbi(method: str, url: str, token: str, body: dict | None = None):
    req = urllib.request.Request(f"https://api.powerbi.com/v1.0/myorg/{url}", method=method,
                                 data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=120) as r:
        txt = r.read().decode()
        return json.loads(txt) if txt else {}


def publish(workspace_id: str, environment: str, cred) -> None:
    from fabric_cicd import FabricWorkspace, publish_all_items, unpublish_all_orphan_items
    ws = FabricWorkspace(workspace_id=workspace_id, environment=environment,
                         repository_directory=str(ROOT / "powerbi"),
                         item_type_in_scope=["SemanticModel", "Report"], token_credential=cred)
    publish_all_items(ws)
    unpublish_all_orphan_items(ws)


def refresh(workspace_id: str, token: str, timeout_s: int = 1800) -> str:
    ds = next(d for d in pbi("GET", f"groups/{workspace_id}/datasets", token)["value"] if d["name"] == DATASET_NAME)
    pbi("POST", f"groups/{workspace_id}/datasets/{ds['id']}/refreshes", token, {"notifyOption": "NoNotification"})
    start = time.time()
    while time.time() - start < timeout_s:
        time.sleep(20)
        last = pbi("GET", f"groups/{workspace_id}/datasets/{ds['id']}/refreshes?$top=1", token)["value"][0]
        print(f"refresh status: {last['status']}")
        if last["status"] == "Completed":
            return ds["id"]
        if last["status"] == "Failed":
            raise SystemExit(f"Refresh failed: {last.get('serviceExceptionJson')}")
    raise SystemExit("Refresh timed out")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--environment", required=True, choices=["DEV", "TEST", "PROD"])
    ap.add_argument("--workspace-id", required=True)
    ap.add_argument("--refresh", action="store_true")
    a = ap.parse_args()
    cred = credential()
    publish(a.workspace_id, a.environment, cred)
    print(f"Published to {a.environment} workspace {a.workspace_id}")
    if a.refresh:
        token = cred.get_token(PBI_SCOPE).token
        ds_id = refresh(a.workspace_id, token)
        print(f"Dataset {ds_id} refreshed")
        if os.environ.get("GITHUB_OUTPUT"):
            with open(os.environ["GITHUB_OUTPUT"], "a") as f:
                f.write(f"dataset_id={ds_id}\n")
        print(f"##vso[task.setvariable variable=PBI_DATASET_ID;isOutput=true]{ds_id}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
