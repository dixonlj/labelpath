from __future__ import annotations

import pytest


def test_graph_counts_are_positive(conn):
    nodes = conn.execute("MATCH (n) RETURN count(n) AS n").single()["n"]
    rels = conn.execute("MATCH ()-[r]->() RETURN count(r) AS n").single()["n"]
    drugs = conn.execute("MATCH (d:Drug) RETURN count(d) AS n").single()["n"]
    sections = conn.execute("MATCH (s:Section) RETURN count(s) AS n").single()["n"]
    labels = conn.execute("MATCH (l:Label) RETURN count(l) AS n").single()["n"]
    assert nodes > 0
    assert rels > 0
    assert drugs > 0
    assert sections > 0
    assert labels > 0


def test_warfarin_exists_with_a_section(conn):
    row = conn.execute(
        "MATCH (d:Drug {key: $key})-[:HAS_LABEL]->(:Label)-[:HAS_SECTION]->(s:Section) "
        "RETURN d.key AS key, count(s) AS sections",
        {"key": "warfarin"},
    ).single()
    assert row is not None
    assert row["sections"] >= 1


# Candidate public-label pairs to look for. The first pair that exists in this
# snapshot is the documented "known path". If none exist, the test is skipped.
KNOWN_PATH_CANDIDATES = (
    ("warfarin", "aspirin"),
    ("warfarin", "amiodarone"),
    ("warfarin", "rifampin"),
    ("warfarin", "fluconazole"),
    ("warfarin", "phytonadione"),
    ("heparin", "protamine"),
    ("warfarin", "ibuprofen"),
    ("warfarin", "naproxen"),
)


def _path_row(conn, src, dst):
    return conn.execute(
        "MATCH (a:Drug {key: $src})-[r:LABELED_INTERACTION]->(b {key: $dst}) "
        "RETURN a.key AS from_key, b.key AS to_key, r.summary AS summary, "
        "r.source_kind AS source_kind, r.source_set_id AS source_set_id "
        "LIMIT 5",
        {"src": src, "dst": dst},
    ).fetchall()


def test_known_labeled_interaction_path_or_skip(conn):
    found = None
    for src, dst in KNOWN_PATH_CANDIDATES:
        rows = _path_row(conn, src, dst)
        if rows:
            found = (src, dst, rows[0])
            break
    if found is None:
        pytest.skip(
            "snapshot has no LABELED_INTERACTION for any candidate pair "
            "(warfarin–aspirin, warfarin–amiodarone, warfarin–rifampin, "
            "warfarin–fluconazole, warfarin–phytonadione, heparin–protamine, "
            "warfarin–ibuprofen, warfarin–naproxen); inspect the store before adding a new pair"
        )
    src, dst, row = found
    assert row["from_key"] == src
    assert row["summary"]
    assert row["source_kind"]
    assert row["source_set_id"]


# --- Ingest filters, end to end on a tiny synthetic snapshot ----------------

import importlib.util  # noqa: E402
from pathlib import Path  # noqa: E402

_ROOT = Path(__file__).resolve().parents[1]
_SPEC = importlib.util.spec_from_file_location("labelpath_ingest", _ROOT / "scripts" / "ingest.py")
assert _SPEC is not None and _SPEC.loader is not None
ingest_module = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(ingest_module)


def _item(seed, **sections):
    record = {
        "set_id": "set-" + seed,
        "effective_time": "20261119",
        "openfda": {"generic_name": [seed.upper()], "substance_name": [seed.upper()]},
    }
    record.update({kind: [text] for kind, text in sections.items()})
    return {"seed": seed, "record": record, "file": seed + ".json"}


@pytest.fixture(scope="module")
def tiny_store(tmp_path_factory):
    import relate

    snapshot = [
        _item(
            "apixaban",
            drug_interactions=(
                "Drugs that increase the risk of bleeding include aspirin and "
                "serotonin norepinephrine reuptake inhibitors."
            ),
        ),
        _item(
            "furosemide",
            drug_interactions="Furosemide may decrease arterial responsiveness to norepinephrine.",
        ),
        _item("aspirin", indications_and_usage="Aspirin is indicated for pain."),
        _item(
            "norepinephrine",
            indications_and_usage="Norepinephrine is indicated to raise blood pressure in acute hypotension.",
        ),
        _item(
            "tamsulosin",
            indications_and_usage=(
                "Tamsulosin is indicated for the treatment of benign prostatic hyperplasia. "
                "Tamsulosin is not indicated for the treatment of hypertension."
            ),
        ),
        _item(
            "warfarin",
            contraindications=(
                "Warfarin is contraindicated in pregnancy, except in pregnant women with "
                "mechanical heart valves, who are at high risk of thromboembolism."
            ),
        ),
    ]
    conditions = ["hypertension", "benign prostatic hyperplasia", "pregnancy", "thromboembolism"]
    path = tmp_path_factory.mktemp("ingest") / "tiny.rl"
    ingest_module.ingest(snapshot, conditions, store_file=path)
    connection = relate.connect(str(path), read_only=True)
    yield connection
    connection.close()


def _has_edge(conn, rel, src, dst):
    row = conn.execute(
        "MATCH (a:Drug {key: $src})-[r:%s]->(b {key: $dst}) RETURN count(r) AS n" % rel,
        {"src": src, "dst": dst},
    ).single()
    return bool(row and row["n"])


def test_ingest_ignores_snri_class_name_but_keeps_real_mentions(tiny_store):
    assert _has_edge(tiny_store, "LABELED_INTERACTION", "apixaban", "aspirin")
    assert not _has_edge(tiny_store, "LABELED_INTERACTION", "apixaban", "norepinephrine")
    assert _has_edge(tiny_store, "LABELED_INTERACTION", "furosemide", "norepinephrine")


def test_ingest_skips_not_indicated_sentences(tiny_store):
    assert _has_edge(tiny_store, "INDICATED_FOR", "tamsulosin", "benign prostatic hyperplasia")
    assert not _has_edge(tiny_store, "INDICATED_FOR", "tamsulosin", "hypertension")


def test_ingest_skips_contraindication_exception_clauses(tiny_store):
    assert _has_edge(tiny_store, "CONTRAINDICATED_IN", "warfarin", "pregnancy")
    assert not _has_edge(tiny_store, "CONTRAINDICATED_IN", "warfarin", "thromboembolism")
