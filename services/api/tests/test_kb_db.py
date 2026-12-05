"""Knowledge base in Postgres: versions, snapshots, hybrid search, ingest (throwaway schema)."""

from datetime import date

import pytest

from app.db.migrate import MIGRATIONS_DIR, apply_migrations
from kb import ingest, search, store
from tests.conftest import requires_db

DIM = 1024
DEMO_DAY = date(2026, 12, 5)


def unit(i: int) -> list[float]:
    v = [0.0] * DIM
    v[i] = 1.0
    return v


@pytest.fixture
def kb(db_conn):
    apply_migrations(db_conn, MIGRATIONS_DIR)
    for sid, title in (("D01", "Schweizerischer Impfplan 2026"), ("D02", "Referenzdokument KLV")):
        db_conn.execute(
            "INSERT INTO sources (id, title, kind, version_label)"
            " VALUES (%s, %s, 'federal_law', %s)",
            [sid, title, f"{sid} label"],
        )
    return db_conn


def add_version(conn, source_id: str, h: str, published, valid_from, status="published") -> int:
    return store.insert_version(
        conn,
        store.NewVersion(
            source_id, f"{source_id} {h}", h, f"{h}.pdf", published, valid_from, status
        ),
    )


def add_chunks(
    conn, source_id: str, vid: int, texts: list[tuple[str, int | None, tuple]]
) -> list[str]:
    ids = [store.chunk_id(source_id, vid, 1, n) for n in range(1, len(texts) + 1)]
    store.replace_chunks(
        conn,
        vid,
        [(cid, 1, "§", "de", vac, text) for cid, (text, _, vac) in zip(ids, texts, strict=True)],
    )
    store.set_embeddings(
        conn, [(cid, unit(e)) for cid, (_, e, _) in zip(ids, texts, strict=True) if e is not None]
    )
    return ids


@requires_db
def test_search_snapshot_dates_and_full_text(kb) -> None:
    v1 = add_version(kb, "D01", "a", date(2026, 2, 1), date(2026, 2, 1))
    flu, measles, no_vec = add_chunks(kb, "D01", v1, [
        ("Grippe und Herpes Zoster gleichzeitig verabreichen.", 0, ("influenza", "zoster")),
        ("Masern Impfung bei Kindern.", 1, ("mmr",)),
        ("Kostenübernahme ohne Vektor: nur Volltext.", None, ()),
    ])  # fmt: skip
    future = add_version(kb, "D02", "b", None, date(2027, 1, 1))  # takes effect after the demo day
    [klv] = add_chunks(
        kb, "D02", future, [("Kostenübernahme Zoster ab 65 Jahren.", 2, ("zoster",))]
    )
    draft = add_version(kb, "D02", "c", date(2026, 12, 1), date(2026, 12, 1), status="draft")
    add_chunks(kb, "D02", draft, [("Entwurf, noch nicht freigegeben.", 0, ())])

    assert store.publish_snapshot(kb, "t") == ("snap-0001", True)
    assert store.publish_snapshot(kb, "t") == ("snap-0001", False)  # same versions: no new one

    hits = search.search(kb, "Grippe Zoster", DEMO_DAY, ["zoster"], (unit(0), unit(0)))
    ids = [h.id for h in hits]
    assert ids[0] == flu and klv in ids and measles in ids
    assert all(not h.id.startswith(f"D02@v{draft}") for h in hits)  # drafts never answer
    assert hits[0].score and hits[0].title == "Schweizerischer Impfplan 2026"

    # Full text alone (the embedding call failed): the chunk without a vector is found too.
    lexical = [h.id for h in search.search(kb, "Kostenübernahme", DEMO_DAY, [], None)]
    assert set(lexical) == {no_vec, klv}

    # Before D01 was published it does not exist for search.
    early = search.search(kb, "Grippe", date(2026, 1, 15), [], (unit(0), unit(0)))
    assert all(h.doc == "D02" for h in early)

    chunk = store.get_chunk(kb, klv)
    assert (chunk.version, chunk.date, chunk.page) == ("D02 b", "2027-01-01", 1)
    assert store.get_chunk(kb, "D01@v999:p1:1") is None


@requires_db
def test_a_new_version_replaces_the_old_one_from_its_start_date(kb) -> None:
    old = add_version(kb, "D01", "old", date(2026, 2, 1), date(2026, 2, 1))
    [old_chunk] = add_chunks(kb, "D01", old, [("Alte Empfehlung Grippe.", 0, ())])
    new = add_version(kb, "D01", "new", date(2027, 2, 1), date(2027, 2, 1))
    [new_chunk] = add_chunks(kb, "D01", new, [("Neue Empfehlung Grippe.", 0, ())])
    sid, _ = store.publish_snapshot(kb, "t")
    assert store.active_snapshot(kb) == sid

    def found(day: date) -> set[str]:
        return {h.id for h in search.search(kb, "Grippe", day, [], (unit(0), unit(0)))}

    assert found(DEMO_DAY) == {old_chunk}
    assert found(date(2027, 3, 1)) == {new_chunk}


@requires_db
def test_ingest_is_idempotent(kb, monkeypatch) -> None:
    from llm import client

    kb.execute(
        "INSERT INTO sources (id, title, kind, version_label) VALUES ('D04', 'pharmaSuisse',"
        " 'association', 'Stand 11.11.2026')"
    )
    calls = []
    monkeypatch.setattr(
        client, "embed", lambda texts, timeout=None: calls.append(texts) or [unit(3) for _ in texts]
    )
    first = ingest.ingest_document(kb, "D04", ingest.DOCUMENTS["D04"])
    assert first["status"] == "new version" and first["chunks"] >= 1
    assert first["embedded_now"] == first["chunks"]
    [(cid, text)] = kb.execute("SELECT id, text FROM chunks").fetchall()
    assert cid == f"D04@v{first['version_id']}:p1:1"
    assert "Nur Folgeimpfungen erlaubt" in text and "GR | 16" not in text  # rows dropped
    again = ingest.ingest_document(kb, "D04", ingest.DOCUMENTS["D04"])
    assert (again["status"], again["embedded_now"], len(calls)) == ("unchanged", 0, 1)
    rebuilt = ingest.ingest_document(kb, "D04", ingest.DOCUMENTS["D04"], rebuild=True)
    assert rebuilt["status"] == "re-chunked" and rebuilt["version_id"] == first["version_id"]


@requires_db
def test_a_candidate_snapshot_is_invisible_until_activated_and_can_be_rolled_back(kb) -> None:
    v1 = add_version(kb, "D01", "de", date(2026, 2, 1), date(2026, 2, 1))
    [de] = add_chunks(kb, "D01", v1, [("Grippe und Zoster am selben Tag.", 0, ())])
    first, _ = store.publish_snapshot(kb, "t")
    v2 = add_version(kb, "D02", "fr", date(2026, 2, 1), date(2026, 2, 1))
    [fr] = add_chunks(kb, "D02", v2, [("Grippe et zona le même jour.", 0, ())])
    candidate, created = store.publish_snapshot(kb, "t", activate=False)
    assert created and candidate != first and store.active_snapshot(kb) == first
    assert store.publish_snapshot(kb, "t", activate=False) == (candidate, False)

    def found(snapshot: str | None = None) -> set[str]:
        hits = search.search(kb, "Grippe", DEMO_DAY, [], (unit(0), unit(0)), snapshot=snapshot)
        return {h.id for h in hits}

    assert found() == {de}  # answers still come from the active snapshot
    assert found(candidate) == {de, fr}  # the eval reads the candidate
    store.activate_snapshot(kb, candidate)
    assert store.active_snapshot(kb) == candidate and found() == {de, fr}
    store.activate_snapshot(kb, first)  # rollback
    assert found() == {de}
    with pytest.raises(ValueError):
        store.activate_snapshot(kb, "snap-9999")


@requires_db
def test_ingest_registers_a_source_the_metadata_sheet_lacks(kb) -> None:
    doc = ingest.DOCUMENTS["D01-FR"]
    ingest.register_source(kb, "D01-FR", doc)
    ingest.register_source(kb, "D01-FR", doc)  # idempotent
    row = kb.execute(
        "SELECT title, lang, version_label, kind FROM sources WHERE id = 'D01-FR'"
    ).fetchone()
    assert row == (
        "Plan de vaccination suisse 2026",
        "FR",
        "État : février 2026",
        "federal_guideline",
    )


def test_one_edition_per_page_in_the_questions_language() -> None:
    def chunk(cid: str, doc: str, page: int) -> "search.SourceChunk":
        return search.SourceChunk(
            id=cid, doc=doc, version="v", date="2026-02-01", page=page, text="x"
        )

    hits = [
        chunk("it43", "D01-IT", 43),
        chunk("de43", "D01", 43),
        chunk("fr43", "D01-FR", 43),
        chunk("fr43b", "D01-FR", 43),
        chunk("it15", "D01-IT", 15),
        chunk("d02", "D02", 43),
    ]

    def ids(lang: str | None) -> list[str]:
        return [h.id for h in search.pick_editions(hits, lang)]

    assert ids("fr") == ["fr43", "fr43b", "it15", "d02"]  # p15 has no French copy found
    assert ids("de") == ids("en") == ["de43", "it15", "d02"]  # the German original
    assert ids("it") == ["it43", "it15", "d02"]
