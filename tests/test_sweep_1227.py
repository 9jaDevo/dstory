"""Dec 27 sweep: what `dstory draft` says when it combines rows, and when a
category is missing from one end of the time range.

#123: with one row per person, salaries were summed per department, so the
      biggest department "led on salary" while another paid three times more.
      Levels (salary, height, bill length) are now averaged, and whenever
      rows are combined the story says how: "total salary", "average salary".
#124: a region with no figure in the first year was left out of "the biggest
      percentage change of any region" without a word, and the panels said
      "Every region rose between 2020 and 2024" over a region that opened in
      2021.
#125 (slope-chart labels pushed below the chart) and its browser checks:
tests/test_e2e_matrix.py.
#127: the opener said "Gadget made up 42%" then "Widget was next, at 42%"
      when both sold 140 units.
"""
import json

import pytest

pd = pytest.importorskip("pandas")

from dstory import draft  # noqa: E402


def _claim(d, cid):
    return next(c for c in d.story["claims"] if c["id"] == cid)


def _scene(d, sid):
    return next(s for s in d.story["scenes"] if s["id"] == sid)


def _static_vet(tmp_path, d, strict=True):
    from dstory.bundle import bundle
    from dstory.vet import vet
    proj = d.to_project(tmp_path / "p")
    html = bundle(proj).out
    return vet(html, data=proj / "data.json", browser=False, strict=strict)


# ---- #123: rows that are combined say how ------------------------------------

def _salaries():
    return pd.DataFrame([("Legal", 150000)] * 4 + [("Support", 45000)] * 30,
                        columns=["department", "salary"])


def test_salaries_are_averaged_and_named_so(tmp_path):
    d = draft(_salaries(), title="Pay")
    rank = _scene(d, "scene-rank")
    assert rank["headline"] == "Legal leads on average salary"
    assert _claim(d, "c-rank")["text"] == "Legal's average salary is 233% higher than Support's."
    assert _claim(d, "c-rank-low")["text"] == "Support has the lowest average salary, at 45K."
    said = d.explain()
    assert "rows that share a department are averaged" in said
    assert 'agg="sum" / --agg sum' in said
    rep = _static_vet(tmp_path, d)
    assert rep.passed, [i for dim in rep.dimensions for i in dim.issues]


def test_agg_sum_says_total_and_how_many_rows_each_adds(tmp_path):
    d = draft(_salaries(), title="Pay", agg="sum")
    rank = _scene(d, "scene-rank")
    assert rank["headline"] == "Support leads on total salary"
    first = rank["steps"][0]["commentary"]
    assert first == ("Support's total salary is 125% higher than Legal's. The totals add up "
                     "30 rows for Support and 4 for Legal.")
    assert "Legal has the lowest total salary, at 600K." in rank["steps"][1]["commentary"]
    rep = _static_vet(tmp_path, d)
    assert rep.passed, [i for dim in rep.dimensions for i in dim.issues]


def test_agg_mean_averages_an_amount():
    df = pd.DataFrame([("North", 10)] * 10 + [("South", 30)] * 2, columns=["region", "sales"])
    assert _scene(draft(df, title="S"), "scene-rank")["headline"] == "North leads on total sales"
    assert _scene(draft(df, title="S", agg="mean"),
                  "scene-rank")["headline"] == "South leads on average sales"


def test_an_unknown_agg_is_refused():
    with pytest.raises(ValueError, match="agg must be one of auto, sum, mean"):
        draft(_salaries(), title="Pay", agg="median")


@pytest.mark.parametrize("measure", ["bill_length_mm", "height_cm", "body_mass_g", "weight",
                                     "hourly_wage", "rating", "trip_duration"])
def test_levels_of_each_row_are_averaged(measure):
    df = pd.DataFrame([("A", 10.0 + i % 3) for i in range(30)] + [("B", 12.0 + i % 3)
                                                                   for i in range(5)],
                      columns=["group", measure])
    head = _scene(draft(df, title="L"), "scene-rank")["headline"]
    assert head.startswith("B leads on average "), head


def test_a_name_that_already_says_total_gets_no_second_total():
    df = pd.DataFrame([("Male", 20.0 + i % 7) for i in range(15)]
                      + [("Female", 17.0 + i % 5) for i in range(8)], columns=["sex", "total_bill"])
    rank = _scene(draft(df, title="Tips"), "scene-rank")
    assert rank["headline"] == "Male leads on total bill"
    assert "The totals add up 15 rows for Male and 8 for Female." in rank["steps"][0]["commentary"]


def test_one_row_per_group_keeps_the_plain_name():
    df = pd.DataFrame({"country": ["A", "B", "C"], "salary": [3.0, 2.0, 1.0]})
    d = draft(df, title="One each")
    assert _scene(d, "scene-rank")["headline"] == "A leads on salary"
    assert "rows that share" not in d.explain()


def test_a_line_over_combined_levels_says_average():
    rows = [(y, d, 50000 + 1000 * (y - 2020) + 500 * k) for y in range(2020, 2025)
            for d in ("Legal", "Support") for k in range(3)]
    df = pd.DataFrame(rows, columns=["year", "department", "salary"])
    d = draft(df, title="Pay")
    texts = [c["text"] for c in d.story["claims"]]
    assert any(t.startswith(("Legal's average salary", "Support's average salary"))
               for t in texts), texts
    assert "rows that share a year and department are averaged" in d.explain()


def test_store_rows_are_added_up_and_said(tmp_path):
    rows = [(y, r, s, 100 + 10 * i) for i, y in enumerate(range(2020, 2025))
            for r in ("North", "South") for s in ("a", "b")]
    d = draft(pd.DataFrame(rows, columns=["year", "region", "store", "sales"]), title="Stores")
    assert "rows that share a year and region are added up" in d.explain()
    rep = _static_vet(tmp_path, d)
    assert rep.passed, [i for dim in rep.dimensions for i in dim.issues]


def test_the_cli_takes_agg(tmp_path):
    from click.testing import CliRunner

    from dstory.cli import cli
    f = tmp_path / "pay.csv"
    _salaries().to_csv(f, index=False)
    res = CliRunner().invoke(cli, ["draft", str(f), "-o", str(tmp_path / "out"), "--no-vet",
                                   "--agg", "sum"])
    assert res.exit_code == 0, res.output
    import json
    story = json.loads((tmp_path / "out" / "data.json").read_text(encoding="utf-8"))
    assert story["scenes"][0]["headline"] == "Support leads on total salary"


# ---- #124: a category missing at one end is named, not silently dropped ------

def _regions(east=(None, 10, 60, 150, 240), extra=None):
    v = {"North": [100, 105, 112, 118, 125], "South": [90, 92, 95, 97, 99], "East": list(east)}
    v.update(extra or {})
    return pd.DataFrame([(2020 + i, r, x) for r in v for i, x in enumerate(v[r]) if x is not None],
                        columns=["year", "region", "sales"])


def test_the_biggest_change_says_whom_it_covers(tmp_path):
    d = draft(_regions(), title="Regions")
    assert _claim(d, "c-shift")["text"] == (
        "North rose 25% between 2020 and 2024, the biggest percentage change of any region "
        "with a 2020 figure")
    shift = _scene(d, "scene-shift")
    assert shift["commentary"].endswith("East has no 2020 figure, so it is not compared.")
    assert "left out, with no 2020 figure: East" in d.explain()
    rep = _static_vet(tmp_path, d)
    assert rep.passed, [i for dim in rep.dimensions for i in dim.issues]


def test_panels_measure_each_region_over_its_own_years():
    d = draft(_regions(), title="Regions")
    panels = _scene(d, "scene-panels")
    assert panels["headline"] == "Every region rose"
    assert panels["commentary"].endswith("East starts in 2021.")
    assert "East goes from 10 in 2021 to 240" in panels["alt"]


def test_a_region_with_no_last_figure():
    d = draft(_regions(east=(50, 60, 70, 80, None)), title="Regions")
    assert "with a 2024 figure" in _claim(d, "c-shift")["text"]
    assert "East has no 2024 figure, so it is not compared." in _scene(d, "scene-shift")["commentary"]
    assert "East ends in 2023." in _scene(d, "scene-panels")["commentary"]


def test_many_left_out_are_counted_and_the_count_is_ours(tmp_path):
    extra = {f"New{i}": [None, 5, 6 + i, 7 + i, 8 + i] for i in range(4)}
    d = draft(_regions(extra=extra), title="Regions", max_scenes=3)
    shift = _scene(d, "scene-shift")
    assert "5 other region values have no 2020 figure and are not compared." in shift["commentary"]
    assert "5 other region values" in shift["plain_numbers"]
    rep = _static_vet(tmp_path, d)
    assert rep.passed, [i for dim in rep.dimensions for i in dim.issues]


def test_nothing_missing_reads_as_before():
    d = draft(_regions(east=(80, 85, 90, 110, 120)), title="Regions", opener=False)
    assert _claim(d, "c-shift")["text"].endswith("the biggest percentage change of any region")
    assert _scene(d, "scene-panels")["headline"].endswith("between 2020 and 2024")


def test_a_leader_with_gaps_is_not_ranked_out_of_the_bump_chart():
    v = {"A": [50, 60, 90, 100, 110], "B": [100, 95, 92, 90, 88], "C": [20, 25, 30, 35, 40],
         "East": [None, 10, 60, 150, 240]}
    df = pd.DataFrame([(2020 + i, r, x) for r in v for i, x in enumerate(v[r]) if x is not None],
                      columns=["year", "region", "sales"])
    d = draft(df, title="Race", max_scenes=6)
    assert not any(s["id"] == "scene-race" for s in d.story["scenes"])
    assert "(skipped) bump-chart: East, which is missing from some year periods" in d.explain()
    complete = df[df.region != "East"]
    race = _scene(draft(complete, title="Race", max_scenes=6), "scene-race")
    assert race["headline"] == "A overtook B to rank first by 2024"


# ---- hardening: one note for a story that names no source -------------------

def test_a_story_with_no_source_gets_one_note_that_names_the_flag():
    from dstory.vet import check_editorial
    d = draft(_regions(), title="Regions")
    notes = check_editorial("<html lang='en'><body></body></html>", d.story).notes
    src = [n for n in notes if "source" in n.lower()]
    assert len(src) == 1, src
    assert "meta.sources is empty" in src[0] and '--source "..."' in src[0]
    assert "No source_line under 3 scenes (scene-trend, scene-panels and scene-shift)" in src[0]
    # With a source, a scene that still lacks a source line is named on its own.
    d = draft(_regions(), title="Regions", source="Test data")
    d.story["scenes"][1].pop("source_line")
    notes = check_editorial("<html lang='en'><body></body></html>", d.story).notes
    assert [n for n in notes if "source" in n.lower()] == [
        "Scene scene-panels has no source_line — add one for stories with data."]


def test_the_cli_says_how_to_credit_the_data(tmp_path):
    from click.testing import CliRunner

    from dstory.cli import cli
    f = tmp_path / "regions.csv"
    _regions().to_csv(f, index=False)
    res = CliRunner().invoke(cli, ["draft", str(f), "-o", str(tmp_path / "a"), "--no-vet"])
    assert res.exit_code == 0, res.output
    assert 'add --source: dstory draft regions.csv --source "Who published it"' in res.output
    res = CliRunner().invoke(cli, ["draft", str(f), "-o", str(tmp_path / "b"), "--no-vet",
                                   "--source", "Test data"])
    assert "add --source" not in res.output


# ---- #127: the opener names tied parts together ------------------------------

def _quarters(last: dict[str, float]) -> pd.DataFrame:
    base = {"Widget": [120, 130, 128, 150], "Gadget": [80, 95, 110, 125],
            "Doohickey": [40, 38, 45, 44], "Gizmo": [30, 31, 33, 35]}
    rows = []
    for i, q in enumerate(["Q1 2023", "Q2 2023", "Q3 2023", "Q4 2023", "Q1 2024"]):
        for p, vals in base.items():
            if p in last:
                rows.append({"Quarter": q, "Product": p,
                             "Units": vals[i] if i < 4 else last[p]})
    return pd.DataFrame(rows)


def _opener(d) -> dict:
    sc = next(s for s in d.story["scenes"] if s["id"] == "scene-opener")
    return sc


def _clean(rep) -> None:
    assert rep.passed, [i for dim in rep.dimensions for i in dim.issues]
    assert not [n for dim in rep.dimensions for n in dim.notes if "say they tie" in n]


def test_two_tied_parts_are_named_together(tmp_path):
    d = draft(_quarters({"Widget": 140, "Gadget": 140, "Doohickey": 50}), title="Q")
    f = _opener(d)["frames"][1]
    assert f["headline"] in (
        "In Q1 2024, Gadget and Widget made up the largest parts of the total: 42% each",
        "In Q1 2024, Widget and Gadget made up the largest parts of the total: 42% each")
    assert f["commentary"] == "Doohickey was next, at 15%."
    assert "are the largest parts, equal in size" in _opener(d)["alt"]
    assert "was next, at 42%" not in json.dumps(d.story)
    assert any("tie for first in Q1 2024" in r for r in d.reasons)
    _clean(_static_vet(tmp_path, d))


def test_all_parts_equal_and_more_than_three_tied(tmp_path):
    d = draft(_quarters({"Widget": 50, "Gadget": 50, "Doohickey": 50}), title="Q")
    f = _opener(d)["frames"][1]
    assert f["headline"].endswith("made up equal parts of the total: 33% each")
    assert "commentary" not in f
    d = draft(_quarters({"Widget": 60, "Gadget": 60, "Doohickey": 60, "Gizmo": 60}), title="Q")
    f = _opener(d)["frames"][1]
    assert f["headline"] == "In Q1 2024, 4 Product values made up equal parts of the total: 25% each"
    assert "4 Product values" in _opener(d)["plain_numbers"]
    _clean(_static_vet(tmp_path, d))


def test_no_tie_reads_as_before_and_close_shares_are_told_apart(tmp_path):
    d = draft(_quarters({"Widget": 150, "Gadget": 140, "Doohickey": 50}), title="Q")
    f = _opener(d)["frames"][1]
    assert f["headline"] == "In Q1 2024, Widget made up 44% of the total"
    assert f["commentary"] == "Gadget was next, at 41%."
    assert "plain_numbers" not in _opener(d)
    # 167 and 166 of 500 both round to 33%: the text says 33.4% and 33.2%.
    d = draft(_quarters({"Widget": 167, "Gadget": 166, "Doohickey": 100, "Gizmo": 67}),
              title="Q")
    f = _opener(d)["frames"][1]
    assert f["headline"] == "In Q1 2024, Widget made up 33.4% of the total"
    assert f["commentary"] == "Gadget was next, at 33.2%."
    _clean(_static_vet(tmp_path, d))
