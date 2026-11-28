import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from sperrmuell_bonn import build_schedule as bs
from sperrmuell_bonn.opendata import build_schedule, merge_streets, parse_rows

FIXTURE = Path(__file__).parent / "fixtures" / "abfuhr_sample.csv"
NOW = datetime(2026, 11, 23, 10, 0, tzinfo=timezone.utc)


@pytest.fixture(scope="module")
def text():
    return FIXTURE.read_text(encoding="utf-8-sig")


@pytest.fixture(scope="module")
def streets(text):
    rows, _ = parse_rows(text)
    return {s["name"]: s for s in merge_streets(rows)}


def test_only_sperrmuell_rows_and_plan_end(text):
    rows, until = parse_rows(text)
    assert len(rows) == 21
    assert str(until) == "2026-12-31"
    assert "Simone-Veil-Straße" in {r["name"] for r in rows}


def test_whole_street_has_open_ranges(streets):
    seg = streets["Aennchenstr."]["segments"][0]
    assert seg["even"] == [2, None] and seg["odd"] == [1, None]
    assert seg["dates"] == ["2026-03-10", "2026-06-26", "2026-11-13"]


def test_open_end_9999_and_ranges(streets):
    segs = streets["Bonner Str."]["segments"]
    assert segs[0]["even"] == [2, 4] and segs[0]["odd"] == [1, 17]
    assert segs[1]["even"] == [6, None] and segs[1]["odd"] == [19, None]


def test_empty_side_means_no_such_side(streets):
    segs = streets["Reuterstr."]["segments"]
    assert any("even" in s and "odd" not in s for s in segs)
    assert any("odd" in s and "even" not in s for s in segs)


def test_different_dates_stay_separate_segments(streets):
    segs = streets["Reuterstr."]["segments"]
    assert {tuple(s["dates"]) for s in segs} == {
        ("2026-02-02", "2026-05-22", "2026-10-05"),
        ("2026-02-06", "2026-05-29", "2026-10-01"),
    }


def test_excluded_house_numbers(streets):
    seg = streets["Friesdorfer Str."]["segments"][1]
    assert seg["exclude"] == ["258"]


def test_same_street_in_several_zips_is_one_street(streets):
    assert len([1 for s in streets.values() if s["name"] == "Reuterstr."]) == 1


def test_build_schedule_shape(text):
    sch = build_schedule([("sample.csv", text)], NOW)
    assert sch["version"] == 1
    assert sch["covered_until"] == "2026-12-31"
    assert len(sch["streets"]) == 8
    assert sch["sources"][0]["name"] == "sample.csv"
    json.dumps(sch)  # сериализуется


def test_multi_source_merges_and_extends_coverage(text):
    nxt = text.replace("2026", "2027")
    sch = build_schedule([("a.csv", text), ("b.csv", nxt)], NOW)
    assert sch["covered_until"] == "2027-12-31"
    one = next(s for s in sch["streets"] if s["name"] == "Aennchenstr.")
    assert "2027-03-10" in {d for seg in one["segments"] for d in seg["dates"]}
    assert "2026-03-10" in {d for seg in one["segments"] for d in seg["dates"]}


# ---------- CLI ----------
def run(tmp_path, *args):
    out = tmp_path / "schedule.json"
    code = bs.main(["--out", str(out), *args])
    return code, out


def test_cli_writes_file(tmp_path):
    code, out = run(tmp_path, "--source", str(FIXTURE), "--min-streets", "1")
    assert code == 0
    assert len(json.loads(out.read_text())["streets"]) == 8


def test_cli_min_streets_guard_keeps_old_file(tmp_path):
    out = tmp_path / "schedule.json"
    out.write_text('{"keep": true}')
    code, _ = run(tmp_path, "--source", str(FIXTURE))  # по умолчанию нужно >= 1000 улиц
    assert code == 2
    assert json.loads(out.read_text()) == {"keep": True}


def test_cli_unchanged_data_is_not_rewritten(tmp_path):
    code, out = run(tmp_path, "--source", str(FIXTURE), "--min-streets", "1")
    first = out.read_text()
    data = json.loads(first)
    data["generated_at"] = "2000-01-01T00:00:00+00:00"
    out.write_text(json.dumps(data, ensure_ascii=False))
    stamp = out.read_text()
    assert run(tmp_path, "--source", str(FIXTURE), "--min-streets", "1")[0] == 0
    assert out.read_text() == stamp


def test_cli_missing_required_source_fails(tmp_path):
    code, _ = run(tmp_path, "--source", str(tmp_path / "nope.csv"), "--min-streets", "1")
    assert code != 0
