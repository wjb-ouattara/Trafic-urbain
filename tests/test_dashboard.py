"""The Grafana dashboard: files that hold together, and queries that MySQL accepts."""
import json
import re
from types import SimpleNamespace

import pytest

from prediction.build_table import ROOT
from prediction.forecaster import road_names

DASHBOARD = json.loads((ROOT / "grafana" / "dashboards" / "traffic.json").read_text(encoding="utf-8"))
QUERIES = {f"panel {panel['title']}": panel["targets"][0]["rawSql"] for panel in DASHBOARD["panels"]}
QUERIES.update({f"menu {menu['label']}": menu["query"] for menu in DASHBOARD["templating"]["list"]})


def test_only_the_tables_of_the_schema_are_read():
    tables = set(re.findall(r"CREATE TABLE IF NOT EXISTS (\w+)", (ROOT / "database" / "schema.sql").read_text(encoding="utf-8")))
    assert tables == {"runs", "observations", "predictions", "roads"}
    for name, query in QUERIES.items():
        assert set(re.findall(r"(?:FROM|JOIN) (\w+)", query)) <= tables, name


def test_the_choices_of_the_menus_are_quoted_by_grafana():
    for name, query in QUERIES.items():
        assert set(re.findall(r"\$\{?[\w:]+\}?", query)) <= {"${run:sqlstring}", "${road:sqlstring}"}, name


def test_the_connection_is_the_read_only_one():
    source = (ROOT / "grafana" / "provisioning" / "datasources" / "mysql.yaml").read_text(encoding="utf-8")
    assert "user: grafana " in source and "password: $GRAFANA_DB_PASSWORD" in source
    rights = re.findall(r"^GRANT (.*) TO", (ROOT / "database" / "grafana_user.sh").read_text(encoding="utf-8"), re.MULTILINE)
    assert rights == ["SELECT ON traffic.*"]


def test_mysql_accepts_every_query():
    """With the real database, only read. Skipped when it is not running."""
    pymysql = pytest.importorskip("pymysql")
    from prediction.live import settings
    options = settings()
    try:
        database = pymysql.connect(host=options.get("MYSQL_HOST", "127.0.0.1"), port=int(options.get("MYSQL_PORT", 3307)),
                                   user="grafana", password=options.get("GRAFANA_DB_PASSWORD", ""), database="traffic", connect_timeout=3)
    except pymysql.err.OperationalError as error:
        pytest.skip(f"no database: {error.args[0]}")
    with database, database.cursor() as cursor:
        for name, query in QUERIES.items():
            try:
                cursor.execute("EXPLAIN " + query.replace("${run:sqlstring}", "'latest'").replace("${road:sqlstring}", "'x'"))
            except pymysql.err.MySQLError as error:
                pytest.fail(f"{name}: {error}")


def test_every_road_has_its_own_french_name():
    def edge(name, *shape):
        return SimpleNamespace(getName=lambda: name, getShape=lambda: list(shape))
    edges = {"a": edge("Boulevard Mohamed Zerktouni شارع محمد الزرقطوني", (0, 0), (10, 10)),
             "b": edge("Boulevard Mohamed Zerktouni شارع محمد الزرقطوني", (10, 10), (20, 21)),
             "c": edge("", (0, 0), (-10, 0))}
    assert road_names(SimpleNamespace(getEdge=edges.get), ["a", "b", "c"]) == {
        "a": "Bd Mohamed Zerktouni, vers le nord-est", "b": "Bd Mohamed Zerktouni, vers le nord-est (2)",
        "c": "Rue sans nom, vers l'ouest"}
