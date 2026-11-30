"""M1 JobDescriptionAnalyzer, and its facts through the planning rules."""

import pytest
from helpers import FIXTURES

from starlight.core import InferenceEngine
from starlight.jd.analyzer import JobDescriptionAnalyzer

JD = FIXTURES / "jd"


@pytest.fixture(scope="module")
def jd(nlp):
    return JobDescriptionAnalyzer(nlp)


def cues(jd, text):
    return [(c.competency, c.cue, c.matched) for c in jd.competency_cues(jd.parse(text))]


def pdf_with(lines):
    """A minimal one-page PDF."""
    text = "BT /F1 12 Tf 72 720 Td 14 TL " + " ".join(f"({x}) Tj T*" for x in lines) + " ET"
    objects = ["<< /Type /Catalog /Pages 2 0 R >>", "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
               ("<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
               "/Resources << /Font << /F1 5 0 R >> >> >>"),
               f"<< /Length {len(text)} >>\nstream\n{text}\nendstream",
               "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    out, offsets = "%PDF-1.4\n", []
    for i, obj in enumerate(objects, 1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n{obj}\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n"
    out += "".join(f"{o:010d} 00000 n \n" for o in offsets)
    out += f"trailer << /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n"
    return out.encode("latin-1")


# ---------------------------------------------------------------- parsing and cues


def test_pdf_and_pasted_text_give_the_same_cues(jd, tmp_path):
    lines = ["Software intern", "You will work closely with a cross-functional team."]
    path = tmp_path / "jd.pdf"
    path.write_bytes(pdf_with(lines))
    from_pdf, pasted = jd.parse(path), jd.parse("\n".join(lines))
    assert from_pdf.text.split() == pasted.text.split()
    assert set(jd.extract_competencies(from_pdf)) == set(jd.extract_competencies(pasted))


@pytest.mark.parametrize(("text", "expected"), [
    ("You enjoy debugging crashes.", ("problem-solving", "debug", "debugging")),
    ("Managed a budget.", ("leadership", "manage", "Managed")),
    ("Cross functional work.", ("teamwork", "cross-functional", "Cross functional")),
    ("CROSS-FUNCTIONAL work.", ("teamwork", "cross-functional", "CROSS-FUNCTIONAL")),
    ("You have difficult conversations.",
     ("conflict", "difficult conversation", "difficult conversations")),
])
def test_cues_match_inflections_and_hyphens(jd, text, expected):
    assert expected in cues(jd, text)


def test_cues_are_whole_words(jd):
    assert cues(jd, "Steam engines, leaflets and adaptors.") == []


def test_cue_offsets_point_at_the_text(jd):
    doc = jd.parse("We value a collaborative team.")
    for c in jd.competency_cues(doc):
        assert doc.text[c.start:c.end] == c.matched


def test_repeated_cues_give_one_fact(jd):
    facts = jd.extract_competencies(jd.parse("Our team is a team of teams."))
    assert [str(f) for f in facts] == ["(JD-CUE teamwork team)"]


def test_early_career_cue(jd):
    facts = jd.extract_competencies(jd.parse("Open to students and recent graduates."))
    assert {f.args[0] for f in facts if f.pred == "EARLY-CAREER-CUE"} == {
        "student", "recent graduate"}


# ---------------------------------------------------------------- sample job descriptions


@pytest.mark.parametrize(("name", "high", "early"), [
    ("intern_teamwork", {"teamwork"}, True),
    ("intern_debugging", {"problem-solving"}, True),
    ("support_engineer", {"conflict", "challenges"}, True),
    ("team_lead", {"leadership", "teamwork"}, False),
    ("vague", set(), False),
])
def test_sample_targets(kb, jd, name, high, early):
    engine = InferenceEngine(kb)
    engine.wm.assert_all(jd.extract_competencies(jd.parse(JD / f"{name}.txt")))
    engine.forward_chain("question_planning")
    found = {f.args[0] for f in engine.wm.facts("TARGET-COMPETENCY") if f.args[1] == "HIGH"}
    assert found == high
    assert bool(engine.wm.facts("PREFER-EXAMPLES")) == early
