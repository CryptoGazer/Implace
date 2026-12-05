"""Migrations and seed: pure parts always run; DB parts run in CI against pgvector."""

from pathlib import Path

from app.db.migrate import MIGRATIONS_DIR, apply_migrations, list_migrations
from app.db.seed import SOURCES_XLSX, load_sources, seed
from tests.conftest import requires_db


def test_migrations_listed_in_order() -> None:
    versions = [m.version for m in list_migrations(MIGRATIONS_DIR)]
    assert versions[0] == "001"
    assert versions == sorted(versions)


def test_list_migrations_ignores_non_sql(tmp_path: Path) -> None:
    (tmp_path / "002_b.sql").write_text("SELECT 1;")
    (tmp_path / "001_a.sql").write_text("SELECT 1;")
    (tmp_path / "README.md").write_text("x")
    assert [m.version for m in list_migrations(tmp_path)] == ["001", "002"]


def test_load_sources_from_metadata() -> None:
    sources = {s.id: s for s in load_sources(SOURCES_XLSX)}
    assert set(sources) == {"D01", "D02", "D03", "D04", "D05", "T01", "L01", "L02", "L03", "L04"}
    assert (sources["D01"].kind, sources["D01"].authority_rank) == ("federal_guideline", 1)
    assert (sources["D02"].kind, sources["D02"].authority_rank) == ("federal_law", 1)
    assert (sources["T01"].kind, sources["T01"].authority_rank) == ("cantonal", 2)
    assert (sources["D04"].kind, sources["D04"].authority_rank) == ("association", 3)
    assert sources["L02"].authority_rank == 4
    assert sources["D01"].version_label == "Stand Februar 2026"


@requires_db
def test_migrate_creates_schema_and_is_idempotent(db_conn) -> None:
    assert apply_migrations(db_conn, MIGRATIONS_DIR) == ["001"]
    assert apply_migrations(db_conn, MIGRATIONS_DIR) == []
    tables = {
        r[0]
        for r in db_conn.execute(
            "SELECT table_name FROM information_schema.tables WHERE table_schema = current_schema()"
        )
    }
    assert {"sources", "chunks", "cantonal_rules", "knowledge_snapshots", "answer_audit"} <= tables
    db_conn.execute("INSERT INTO sources (id, title, kind) VALUES ('X', 'x', 'federal_law')")
    version_id = db_conn.execute(
        "INSERT INTO document_versions (source_id, version_label, content_hash)"
        " VALUES ('X', 'v1', 'h') RETURNING id"
    ).fetchone()[0]
    db_conn.execute(
        "INSERT INTO chunks (id, version_id, lang, text) VALUES ('X:1', %s, 'de', 'Impfungen')",
        [version_id],
    )
    hit = db_conn.execute(
        "SELECT count(*) FROM chunks WHERE tsv @@ to_tsquery('german', 'Impfung')"
    ).fetchone()[0]
    assert hit == 1
    dim = db_conn.execute(
        "SELECT atttypmod FROM pg_attribute"
        " WHERE attrelid = 'chunks'::regclass AND attname = 'embedding'"
    ).fetchone()[0]
    assert dim == 1024


@requires_db
def test_seed_inserts_sources_and_active_empty_snapshot(db_conn) -> None:
    apply_migrations(db_conn, MIGRATIONS_DIR)
    seed(db_conn, load_sources(SOURCES_XLSX))
    seed(db_conn, load_sources(SOURCES_XLSX))  # idempotent
    assert db_conn.execute("SELECT count(*) FROM sources").fetchone()[0] == 10
    snaps = db_conn.execute("SELECT id, active FROM knowledge_snapshots").fetchall()
    assert snaps == [("snap-0000", True)]
