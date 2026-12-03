# 10. Deployment setup (Power BI Service via GitHub Actions)

The CD workflow (`.github/workflows/cd.yml`) runs after every green CI build on `main`. Until the steps below are done, its *preflight* job reports what is missing and skips deployment.

## 1. Azure / Power BI tenant (tenant admin)
1. **Entra ID → App registrations → New registration**: name it `wexmoor-insight-cicd`. Note the **Tenant ID** and **Client ID**. Under *Certificates & secrets*, create a **client secret**.
2. **Entra ID → Groups**: create the security group `sg-wexmoor-powerbi-automation` and add the app registration to it.
3. **Power BI / Fabric Admin portal → Tenant settings**, enabled for that group:
   - *Service principals can use Fabric APIs*
   - *Semantic Model Execute Queries REST API*, used by the DAX tests
   - *Allow XMLA endpoints and Analyze in Excel with on-premises semantic models* (optional)
4. Create three workspaces on Fabric or Premium-per-user capacity: `Wexmoor Insight [DEV]`, `[TEST]` and `[PROD]`. Add the app registration to each as **Admin** or **Member**. Copy each workspace ID (the GUID in the workspace URL).

## 2. Data warehouse (data engineer)
1. Create Azure SQL databases `wexmoor_dw` on `wexmoor-dw-dev`, `-test` and `-prod` (or change the names in `powerbi/parameter.yml`).
2. Run `sql/tsql/01_create_dw.sql`. Load DEV and TEST with the synthetic data in `powerbi/data/*.csv` (`bcp`, Azure Data Studio import, or ADF). The DAX regression expectations assume this synthetic dataset.
3. After the first deployment, set the semantic model's **data source credentials** in the Service: *Settings → Data source credentials → OAuth2 or service principal*. Alternatively, bind the model to a cloud connection.

## 3. GitHub repository settings
**Settings → Secrets and variables → Actions**

| Type | Name | Value |
|---|---|---|
| Secret | `AZURE_TENANT_ID` | Tenant ID |
| Secret | `AZURE_CLIENT_ID` | App registration client ID |
| Secret | `AZURE_CLIENT_SECRET` | Client secret value |
| Variable | `PBI_WORKSPACE_DEV` | DEV workspace GUID |
| Variable | `PBI_WORKSPACE_TEST` | TEST workspace GUID |
| Variable | `PBI_WORKSPACE_PROD` | PROD workspace GUID |

**Settings → Environments:** create `dev`, `test` and `production`. Add **Required reviewers** to `test` (the Test Lead) and `production` (the Product Owner and Information Asset Owner). Their approval is the formal sign-off gate.

## 4. Run it
**Actions → CD - deploy Power BI → Run workflow**, or merge to `main`. The workflow then:
1. Deploys to DEV, refreshes and runs the DAX pack.
2. Waits for Test Lead approval, deploys to TEST, refreshes, runs the DAX pack with RLS impersonation, and keeps the evidence for 365 days.
3. Waits for sign-off, deploys to PROD, refreshes and runs the smoke test.

## 5. Row-level security members
In each workspace, open the semantic model → **Security**. Add Entra ID users or groups to **Site Manager** and **Trust-wide**. Keep `sec_user_site` (the `ref_user_access` source) in step with real UPNs.

## 6. Live deployment: Microsoft Fabric trial (03/12/2026)
This route needs no service principal or GitHub tenant setting. It is how the current live version was deployed.

| Item | Value |
|---|---|
| Workspace | Wexmoor Insight (Fabric Trial capacity), id `6c0b6bd3-c3d5-42be-861c-534601f2d8c6` |
| Lakehouse | `wexmoor_lh` (schemas enabled), tables `dbo.*` loaded from `powerbi/data` |
| Semantic model | WexmoorInsight, import from the lakehouse SQL analytics endpoint through cloud connection `wexmoor_lh_sql` (OAuth 2.0) |
| Report | WexmoorInsight, 5 pages |
| Deploy notebook | `Deploy_Wexmoor_From_GitHub`, which runs `fabric/deploy_from_github.py` from this repo |

**Redeploy after a change:** merge to `main`, open the notebook and run cell 1. It reloads the lakehouse, updates the model and report, refreshes, and runs DAX-001 in Fabric.

**Result of the first run:**
- Lakehouse: 10/10 tables loaded and reconciled.
- Model and report: created.
- Refresh: Completed, once the cloud connection was mapped.
- DAX-001: passed on all 11 KPIs, matching the oracle exactly.

A second run (03/12/2026 21:38) deployed the DEF-009 fix. It kept the connection mapping, refreshed successfully and re-passed DAX-001. Screenshots of the live dashboards are in `docs/evidence/`.

To use Fabric's own Git sync instead, a Fabric admin must enable *Users can sync workspace items with GitHub repositories*. Then connect the workspace to this repo with folder `/fabric`.
