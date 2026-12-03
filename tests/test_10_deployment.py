"""CI/CD: deployment parameterisation produces a valid model for every service environment."""
import json
import re

import pytest
import yaml

from conftest import MODEL_BIM, ROOT


@pytest.mark.tc("TC-SIT-004")
@pytest.mark.regression
@pytest.mark.sit
@pytest.mark.parametrize("environment", ["DEV", "TEST", "PROD"])
def test_parameter_yml_produces_valid_sql_model(environment):
    params = yaml.safe_load((ROOT / "powerbi" / "parameter.yml").read_text())
    text = MODEL_BIM.read_text(encoding="utf-8")
    for rule in params["find_replace"]:
        new = rule["replace_value"][environment]
        if rule.get("is_regex") == "true":
            m = re.search(rule["find_value"], text)
            assert m, f"regex did not match model.bim: {rule['find_value']}"
            text = text[:m.start(1)] + new + text[m.end(1):]
        else:
            assert rule["find_value"] in text
            text = text.replace(rule["find_value"], new)
    model = json.loads(text)["model"]  # must still be valid JSON
    fn = next(e for e in model["expressions"] if e["name"] == "fnGetTable")["expression"]
    body = "\n".join(fn)
    assert 'Sql.Database(SqlServer, SqlDatabase){[Schema = "dw", Item = tableName]}[Data]' in body
    assert "Csv.Document" not in body
    server = next(e for e in model["expressions"] if e["name"] == "SqlServer")["expression"]
    assert f"wexmoor-dw-{environment.lower()}.database.windows.net" in server
