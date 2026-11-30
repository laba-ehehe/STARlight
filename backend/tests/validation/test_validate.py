"""The validation script, on made-up recordings and ratings in a temporary folder."""

import csv
import shutil

import pytest
import validate as v  # backend/scripts, put on the path by helpers
from helpers import FIXTURES, REPO_VALIDATION, spoken

from starlight.controller import SessionController
from starlight.core import Transcript
from starlight.planner.bank import QuestionBank

S, A, N = "strong", "adequate", "needs-work"


@pytest.fixture
def root(tmp_path):
    (tmp_path / "audio").mkdir()
    (tmp_path / "samples.yaml").write_text(
        "samples:\n" + "".join(f"  - {{id: s{i}, question: tw1, design: x}}\n" for i in (1, 2, 3)))
    for i in (1, 2):                                        # s3 was never recorded
        shutil.copy(FIXTURES / "audio/synthetic/short_answer.webm", tmp_path / f"audio/s{i}.webm")
    return tmp_path


def rate(root, rater, rows):
    v.write_csv(root / f"ratings_{rater}.csv",
                ["sample", "question", *v.CRITERIA, "followup", "comment"],
                [{"sample": s, **dict(zip((*v.CRITERIA, "followup"), values, strict=True))}
                 for s, values in rows.items()])


def system(root, rows):
    v.write_csv(root / "system_ratings.csv",
                ["sample", *v.CRITERIA, "followup", "decision_ms", "issues"],
                [{"sample": s, **dict(zip((*v.CRITERIA, "followup"), values, strict=True)),
                  "decision_ms": ms, "issues": "fillers"} for s, (values, ms) in rows.items()])


# ---------------------------------------------------------------- metrics


def test_agreement():
    assert v.agreement([(S, S), (S, A)]) == 0.5
    assert v.agreement([]) is None


def test_weighted_kappa_by_hand():
    assert v.weighted_kappa([(S, S), (A, A), (N, N)]) == 1.0
    assert v.weighted_kappa([(S, N), (N, S)]) == -1.0
    # observed = .5/4; expected = (marginals S2 A1 N1 × S1 A2 N1)/16 = .4375
    assert v.weighted_kappa([(S, S), (N, N), (S, A), (A, A)]) == pytest.approx(
        1 - (0.5 / 4) / ((2 * 2 * .5 + 2 * 1 * 1 + 1 * 1 * .5 + 1 * 1 * .5 + 1 * 1 * 1
                          + 1 * 2 * .5) / 16))
    assert v.weighted_kappa([(S, S), (S, S)]) is None       # nobody varied: undefined
    assert v.weighted_kappa([]) is None


def test_near_misses_cost_less_than_opposites():
    near = [(S, S), (N, N), (S, A), (N, A)]
    far = [(S, S), (N, N), (S, N), (N, S)]
    assert v.weighted_kappa(near) > v.weighted_kappa(far)


def test_precision_recall():
    pairs = [("action", "action"), ("action", "result"), ("none", "action")]
    assert v.precision_recall(pairs, "action") == (0.5, 0.5, 2)
    assert v.precision_recall(pairs, "task") == (None, None, 0)


# ---------------------------------------------------------------- forms


def test_form_lists_recorded_samples_without_the_design(root):
    path = v.make_form(root, "AB")
    rows = v.read_csv(path)
    assert {r["sample"] for r in rows} == {"s1", "s2"}
    assert "design" not in rows[0] and not any(r[c] for r in rows for c in v.CRITERIA)
    with pytest.raises(v.ValidationError, match="already exists"):
        v.make_form(root, "AB")                             # never overwrites a filled form


def test_bad_ratings_are_pointed_out(root):
    rate(root, "AB", {"s1": (S, "great", S, S, "none")})
    with pytest.raises(v.ValidationError, match="s1: clarity='great'"):
        v.read_ratings(root / "ratings_AB.csv")
    rate(root, "AB", {"s1": (S, S, "", S, "none")})          # half filled
    with pytest.raises(v.ValidationError, match="organization=''"):
        v.read_ratings(root / "ratings_AB.csv")


def test_empty_rows_are_skipped_and_spelling_is_forgiving(root):
    rate(root, "AB", {"s1": ("", "", "", "", ""), "s2": (" Strong", "ADEQUATE", S, S, "None")})
    ratings = v.read_ratings(root / "ratings_AB.csv")
    assert list(ratings) == ["s2"] and ratings["s2"]["clarity"] == A


def test_excel_byte_order_mark(root):
    rate(root, "AB", {"s1": (S, S, S, S, "none")})
    path = root / "ratings_AB.csv"
    path.write_bytes(b"\xef\xbb\xbf" + path.read_bytes())
    assert "s1" in v.read_ratings(path)


# ---------------------------------------------------------------- running and comparing


def test_run_system(root, kb, nlp):
    texts = {n: " ".join(w.text for w in Transcript.load(
        FIXTURES / f"transcripts/{n}.json").words) for n in ("strong", "no_result")}
    name = {"s1": "no_result", "s2": "strong"}

    def transcribe(clip):
        return spoken(texts[name[clip.path.stem]])

    v.run_system(root, SessionController(kb, nlp), transcribe, transcribe)
    rows = {r["sample"]: r for r in v.read_csv(root / "system_ratings.csv")}
    assert (rows["s1"]["followup"], rows["s1"]["rule"]) == ("outcome", "R7")
    assert rows["s1"]["organization"] == N and "missing-result" in rows["s1"]["issues"]
    assert rows["s2"]["followup"] == "none" and rows["s2"]["examples"] == S
    assert (root / "transcripts/s1.json").exists()


def test_compare(root):
    system(root, {"s1": ((S, S, N, A, "outcome"), 2_000), "s2": ((S, A, S, S, "none"), 6_000)})
    rate(root, "AB", {"s1": (S, S, N, S, "outcome"), "s2": (S, A, S, S, "lesson")})
    rate(root, "CD", {"s1": (S, S, A, S, "none")})
    text = v.compare(root)
    assert "| examples | 2 | 50% |" in text
    assert "| **all** | 8 | 88% |" in text
    assert "Same follow-up as AB: 50% of 2." in text
    assert "AB and CD (human agreement)" in text
    assert "| s2 | AB | followup | none | lesson | fillers |" in text
    assert "median 4.0 s, maximum 6.0 s; 1 of 2 within" in text
    assert "rough indication" in text


def test_compare_names_the_recordings_rules_were_tuned_on(root):
    path = root / "samples.yaml"
    path.write_text(path.read_text().replace("id: s1,", "id: s1, tuned_on: true,"))
    system(root, {"s2": ((S, S, S, S, "none"), 1_000)})
    rate(root, "AB", {"s2": (S, S, S, S, "none")})
    assert "independent test" not in v.compare(root)            # s1 is not in the results
    system(root, {"s1": ((S, S, S, S, "none"), 1_000), "s2": ((S, S, S, S, "none"), 1_000)})
    assert "looking at s1, so agreement on it is not an independent test" in v.compare(root)


def test_compare_leaves_out_missing_system_ratings(root):
    system(root, {"s1": (("", "", N, A, "expand"), 2_000)})
    rate(root, "AB", {"s1": (N, N, N, A, "expand")})
    text = v.compare(root)
    assert "| clarity | 0 | n/a | n/a |" in text and "no rating in 2 case(s)" in text


def test_compare_needs_ratings(root):
    system(root, {"s1": ((S, S, S, S, "none"), 1)})
    with pytest.raises(v.ValidationError, match="no filled-in"):
        v.compare(root)


# ---------------------------------------------------------------- STAR labels


def test_star_accuracy(root, nlp):
    (root / "transcripts").mkdir()
    t = Transcript.load(FIXTURES / "transcripts/no_result.json")
    t.write(root / "transcripts/s1.json")
    path = v.star_sheet(root)
    rows = v.read_csv(path)
    assert len(rows) == 5 and not any(r["label"] for r in rows)
    for row, label in zip(rows, ["situation", "task", "action", "action", ""], strict=True):
        row["label"] = label
    v.write_csv(path, list(rows[0]), rows)
    text = v.star_accuracy(root, nlp)
    assert "4 hand-labelled sentences; 75% labelled the same" in text
    assert "| situation | 1 | 50% | 100% |" in text and "| task | 1 | n/a | 0% |" in text

    rows[0]["sentence"] = "Something else."
    v.write_csv(path, list(rows[0]), rows)
    with pytest.raises(v.ValidationError, match="has changed"):
        v.star_accuracy(root, nlp)


# ---------------------------------------------------------------- command line and data


def test_errors_are_one_line(root, capsys):
    shutil.rmtree(root / "audio")
    assert v.main(["--dir", str(root), "run"]) == 2
    assert "no recordings" in capsys.readouterr().err
    assert v.main(["--dir", str(root), "form", "--rater", "../x"]) == 2


def test_project_samples_use_real_questions():
    ids = {q.id for q in QuestionBank.load()}
    samples = v.load_samples(REPO_VALIDATION)
    assert len(samples) == 10 and all(s["question"] in ids for s in samples)


def test_every_follow_up_rule_has_a_code(kb):
    assert {r.id for r in kb if r.followup} == set(v.FOLLOWUP_CODES)


def test_csv_is_readable_by_spreadsheets(root):
    with v.make_form(root, "AB").open(newline="") as f:
        assert next(csv.reader(f))[0] == "sample"
