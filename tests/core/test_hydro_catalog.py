import json
import re
from collections import Counter
from pathlib import Path

CATALOG = Path(__file__).resolve().parents[2] / "server/yont_io/hydro_data/cases.json"


def test_anonymous_hydro_case_inventory():
    rows = json.loads(CATALOG.read_text())
    assert [row["id"] for row in rows] == [f"C{i:02}" for i in range(1, 18)]
    assert Counter(row["readiness"] for row in rows) == {
        "historian": 7, "partial": 3, "archive": 5, "records": 2
    }
    fields = {"title", "summary", "signals", "gap", "value"}
    for row in rows:
        assert set(row) == fields | {"id", "readiness"}
        for field in fields:
            assert set(row[field]) == {"tr", "en"}
            for text in row[field].values():
                assert text.strip()
                # Publish signal families, not original tag paths, dates or nameplate values.
                assert not re.search(r"(?:[A-Z]{2,5}\d{2}[./_-]|\b(?:19|20)\d{2}\b|\d[,.]\d)", text)
    for locale in ("tr", "en"):
        assert len({row["title"][locale] for row in rows}) == len(rows)
        assert len({row["value"][locale] for row in rows}) == len(rows)
