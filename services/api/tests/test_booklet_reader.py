"""Booklet reader end to end without network (Pasha): photos -> records -> rules engine and API.

The fake vision model answers what Qwen3.8 really returned for booklet B2 on 2026-12-05.
"""

import base64
import io
from datetime import date

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.main import create_app
from booklet import reader
from booklet.photos import prepare
from contracts import Profile, seams
from contracts.fixtures import MOCK_SNAPSHOT_ID, load_b2
from llm import client
from llm.client import LLMResult, LLMUnavailable
from tests.test_booklet_photos import jpeg, page, sent

TODAY = date(2026, 12, 5)
DTP = "Diphtérie · Tétanos · Coqueluche · Poliomyélite"
FLU = "Grippe saisonnière (influenza)"


def entry(sec, d_raw, d, prod, lot=None, src="hand", note=None, conf=0.9) -> dict:
    return {"sec": sec, "d_raw": d_raw, "d": d, "prod": prod, "lot": lot, "src": src,
            "note": note, "conf": conf}  # fmt: skip


B2_PAGES = {
    # Photo 1: personal data + the diphtheria/tetanus page.
    1: {
        "holder": "Rochat Jean",  # fictional, like the whole booklet
        "birth": "02.08.1959",
        "entries": [
            entry(DTP, "1977", "1977", "rappel Tétanos", note="recopié"),
            entry(DTP, "14.5.84", "1984-05-14", "Td"),
            entry(DTP, "07.09.2004", "2004-09-07", "Td-pur®", lot="4402312C"),
        ],
    },
    # Photo 2: the flu page (with a COVID sticker on it) and "other vaccinations".
    2: {
        "holder": None,
        "birth": None,
        "entries": [
            entry(FLU, "21.10.2024", "2024-10-21", "Vaxigrip Tetra", "X3K521V", "label", conf=1),
            entry(FLU, "03.11.2025", "2025-11-03", "Vaxigrip®", "Y1M207V", "label", conf=1),
            entry(FLU, "03.11.2025", "2025-11-03", "Spikenvax L8.1", "3008471"),
            entry("Autres vaccinations", "15.10.2026", "2026-10-15", "Shingrix®", "AZO5E21BB",
                  "label", "1re dose", 1),
        ],
    },
}  # fmt: skip


def photos() -> list[bytes]:
    return [jpeg(page((2600, 1880))), jpeg(page((2500, 1760)))]


# The size each photo has when the model gets it (after booklet/photos.py resizes it): the fake
# model tells the two photos apart by it.
SIZES = {sent(prepare(data, i)).size: i for i, data in enumerate(photos(), start=1)}


@pytest.fixture
def vision(monkeypatch: pytest.MonkeyPatch) -> dict:
    """Fake vision model: answers per photo; `fail` lists photos whose call fails."""
    state: dict = {"calls": 0, "fail": set(), "broken": set(), "prompts": []}

    def fake(role, messages, schema, max_tokens):
        content = messages[0]["content"]
        url = content[1]["image_url"]["url"]
        img = Image.open(io.BytesIO(base64.b64decode(url.split(",", 1)[1])))
        photo = SIZES[img.size]
        state["calls"] += 1
        state["prompts"].append(content[0]["text"])
        assert role == "booklet" and schema is reader.PHOTO_SCHEMA
        assert max_tokens == reader.MAX_TOKENS
        if photo in state["fail"]:
            raise LLMUnavailable("booklet: Qwen: timed out; Nemotron: timed out")
        if photo in state["broken"]:
            raise LLMUnavailable("booklet: Qwen: HTTP Error 503; Nemotron: HTTP Error 503")
        data = {**B2_PAGES[photo], **state.get("holders", {}).get(photo, {})}
        return LLMResult(data, "Qwen/Qwen3.8-27B", 2.0, False, {})

    monkeypatch.setattr(reader, "chat_json", fake)
    return state


def test_b2_is_read_into_records(vision: dict) -> None:
    res = reader.extract(photos(), TODAY, "snap-1")
    assert vision["calls"] == 2 and res.snapshot_id == "snap-1" and res.warnings == []
    assert res.birth_date == date(1959, 8, 2) and res.birth_date_raw == "02.08.1959"
    got = [(r.id, [a.value for a in r.antigens], r.date.isoformat()) for r in res.entries]
    assert got == [
        ("p1-1", ["dtp"], "1977-01-01"),
        ("p1-2", ["dtp"], "1984-05-14"),
        ("p1-3", ["dtp"], "2004-09-07"),
        ("p2-1", ["influenza"], "2024-10-21"),
        ("p2-2", ["influenza"], "2025-11-03"),
        ("p2-3", ["covid19"], "2025-11-03"),
        ("p2-4", ["zoster"], "2026-10-15"),
    ]
    covid = res.entries[5]
    assert "section_mismatch" in covid.flags  # COVID on the flu page: the pharmacist checks
    assert "2026-12-05" in vision["prompts"][0]  # two-digit years are resolved against today


def test_reader_output_drives_the_engine_like_the_contract_example(vision: dict) -> None:
    """Same verdicts from what we read as from Timur's hand-made B2 records."""
    fixture = load_b2().request
    res = reader.extract(photos(), TODAY, "snap-1")
    profile = Profile(birth_date=res.birth_date, sex="m", residence_canton="NE")
    ours = seams.assess(profile, res.entries, fixture.as_of, "NE")
    theirs = seams.assess(fixture.profile, fixture.records, fixture.as_of, "NE")

    def verdicts(result) -> dict:
        return {v.vaccine: (v.status, v.due_date, v.permission) for v in result.vaccines}

    assert verdicts(ours) == verdicts(theirs)


def test_one_unreadable_photo_does_not_lose_the_others(vision: dict) -> None:
    vision["fail"] = {2}
    res = reader.extract(photos(), TODAY, "snap-1")
    assert [r.page for r in res.entries] == [1, 1, 1]
    assert res.warnings == ["timeout_page:2"]  # one code per photo: the screen shows one sentence


def test_a_photo_the_models_fail_on_otherwise_is_unreadable(vision: dict) -> None:
    vision["broken"] = {1}
    assert reader.extract(photos(), TODAY, "snap-1").warnings == ["page_unreadable:1"]


def test_not_an_image_is_skipped_without_a_model_call(vision: dict) -> None:
    res = reader.extract([b"not a photo", photos()[0]], TODAY, "snap-1")
    assert vision["calls"] == 1 and res.warnings == ["not_an_image:1"]
    assert len(res.entries) == 3 and res.entries[0].id == "p2-1"


def test_same_page_photographed_twice_counts_once(vision: dict) -> None:
    first = photos()[0]
    res = reader.extract([first, first], TODAY, "snap-1")
    assert len(res.entries) == 3 and res.warnings == ["duplicates_merged:3"]


def test_messy_model_rows_are_cleaned_not_fatal() -> None:
    page_draft = reader.draft(
        {
            "birth": " ",
            "entries": [
                {"sec": "Grippe", "d_raw": "21.10.24", "prod": "Fluarix", "conf": "high",
                 "src": "sticker", "extra": "dropped"},
                {"sec": "Grippe", "d_raw": "", "prod": None, "conf": 0.9},  # empty row
                "not a row",
                {"d_raw": "1.1.20", "conf": 7},
            ],
        }
    )  # fmt: skip
    assert page_draft.birth is None and len(page_draft.entries) == 2
    first, second = page_draft.entries
    assert first.conf == 0.5 and first.src is None and second.conf == 1.0


def test_schema_reads_the_name_only_for_the_one_booklet_check() -> None:
    # Typed text: rows and the birth date. Photos: also the holder's name, never the address.
    assert (
        set(reader.SCHEMA["properties"]) == set(reader.SCHEMA["required"]) == {"birth", "entries"}
    )
    photo = reader.PHOTO_SCHEMA
    assert (
        set(photo["properties"])
        == set(photo["required"])
        == {"holder", "sex", "town", "birth", "entries"}
    )
    row = reader.SCHEMA["properties"]["entries"]["items"]
    fields = {"sec", "d_raw", "d", "prod", "lot", "src", "note", "conf"}
    assert set(row["properties"]) == set(row["required"]) == fields
    assert photo["properties"]["entries"] is reader.SCHEMA["properties"]["entries"]


def test_photos_of_two_booklets_are_flagged_and_the_name_never_leaves(vision: dict) -> None:
    """A couple's booklets in one upload: the second personal-data page names someone else."""
    vision["holders"] = {2: {"holder": "Rochat Marie", "birth": "11.04.1962"}}
    res = reader.extract(photos(), TODAY, "snap-1")
    assert "name_differs:2" in res.warnings
    assert "birth_date_conflict" in res.warnings  # two dates: the pharmacist enters it
    assert len(res.entries) == 7  # nothing dropped: the pharmacist retakes or goes on
    dumped = res.model_dump_json()
    assert "Rochat" not in dumped and "Marie" not in dumped and "Jean" not in dumped


def test_same_holder_on_two_photos_is_not_flagged(vision: dict) -> None:
    vision["holders"] = {2: {"holder": "Jean ROCHAT"}}
    assert reader.extract(photos(), TODAY, "snap-1").warnings == []


def test_seam_and_route_without_a_key_keep_the_mock() -> None:
    assert seams.extract_booklet([b"x"]).snapshot_id == MOCK_SNAPSHOT_ID
    res = TestClient(create_app()).post(
        "/api/booklet/extract", files=[("images", ("p1.jpg", photos()[0], "image/jpeg"))]
    )
    assert res.status_code == 503  # the mock never looks like a reading


def test_route_reads_photos_with_a_key(vision: dict, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NEBIUS_API_KEY", "test-key")
    client.get_llm_settings.cache_clear()
    files = [("images", (f"p{i}.jpg", data, "image/jpeg")) for i, data in enumerate(photos())]
    res = TestClient(create_app()).post("/api/booklet/extract", files=files)
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["snapshot_id"].startswith("rules-") and data["birth_date"] == "1959-08-02"
    assert len(data["entries"]) == 7


def test_dates_from_a_blurry_photo_are_always_marked_for_checking(
    vision: dict, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The model is as sure of a blurred date as of a sharp one (eval 05.12): the photo check,
    not the model's confidence, decides the highlight for that photo."""
    real = reader.prepare

    def blurry_second(data, index, max_side=None):  # noqa: ANN001, ANN202
        photo = real(data, index, max_side)
        if index == 2:
            photo.warnings.append("photo_blurry:2")
        return photo

    monkeypatch.setattr(reader, "prepare", blurry_second)
    res = reader.extract(photos(), TODAY, "snap-1")
    marked = {r.id for r in res.entries if "low_confidence_date" in r.flags}
    assert marked == {"p2-1", "p2-2", "p2-3", "p2-4"}  # photo 1 is sharp: its rows stay as read
    assert "photo_blurry:2" in res.warnings


def test_the_sex_written_in_the_booklet_reaches_the_screen(vision: dict) -> None:
    # Bug 18: the pregnancy question is asked of a man when only the question is read.
    vision["holders"] = {1: {"holder": "Jean Rochat", "sex": "m"}}
    res = reader.extract(photos(), TODAY, "snap-1")
    assert res.sex == "m"
    assert "Rochat" not in res.model_dump_json()  # the name still never leaves


def test_no_sex_on_the_page_or_two_answers_give_none(vision: dict) -> None:
    assert reader.extract(photos(), TODAY, "snap-1").sex is None
    vision["holders"] = {1: {"sex": "w"}, 2: {"sex": "m"}}
    assert reader.extract(photos(), TODAY, "snap-1").sex is None


def test_typed_text_has_no_sex_field() -> None:
    assert "sex" not in reader.SCHEMA["properties"]


def test_the_canton_of_the_booklet_address_reaches_the_screen(vision: dict) -> None:
    # Bug 18: the address said Zürich, the engine still asked about stays in a TBE risk area.
    vision["holders"] = {1: {"holder": "Jean Rochat", "town": "2000 Neuchâtel"}}
    res, traces = reader.extract_with_trace(photos(), TODAY, "snap-1")
    assert res.residence_canton == "NE"
    # Only the canton leaves the reader: not the town, not the name, not in the trace either.
    assert "Neuch" not in res.model_dump_json() and "Neuch" not in repr(traces)


def test_no_address_or_an_unknown_town_gives_no_canton(vision: dict) -> None:
    assert reader.extract(photos(), TODAY, "snap-1").residence_canton is None
    vision["holders"] = {1: {"town": "8805 Richterswil"}}
    assert reader.extract(photos(), TODAY, "snap-1").residence_canton is None


def test_typed_text_has_no_town_field() -> None:
    assert "town" not in reader.SCHEMA["properties"]
