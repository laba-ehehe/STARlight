"""M5 ContentAnalyzer measures, content_facts, and fixtures through M4 + M5 + rules."""

import pytest
import yaml
from helpers import FIXTURES, KNOWLEDGE, spoken

from starlight.content.analyzer import ContentAnalyzer
from starlight.content.facts import content_facts
from starlight.core import Fact, InferenceEngine, Transcript
from starlight.speech.facts import speech_facts

LIVE = ["answer_analysis", "delivery", "session_control"]
QUESTION = "Tell me about a time you worked on a team under a tight deadline."


def analyze(nlp, text, **kw):
    return ContentAnalyzer(spoken(text), nlp, **kw)


def run(kb, nlp, turns, competency="teamwork", question=QUESTION):
    engine = InferenceEngine(kb)
    engine.wm.assert_all([
        Fact.of("QUESTION", "q1", competency),
        *speech_facts("q1", turns, nlp=nlp),
        *content_facts("q1", turns, nlp, question=question, competency=competency)])
    engine.forward_chain(LIVE)
    return engine, engine.backward_chain(("COMPLETE", "q1"))


def fixture(name):
    return Transcript.load(FIXTURES / "transcripts" / f"{name}.json")


# ---------------------------------------------------------------- end to end


@pytest.mark.parametrize(("name", "rule", "text"), [
    ("strong", None, None),
    ("no_result", "R7", "What was the outcome?"),
    ("we_heavy", "R6", "What did you personally do?"),
    ("hypothetical", "R9", "Can you tell me about a specific time that actually happened?"),
    ("off_topic", "R10", "Let me ask that again: {question}"),
])
def test_fixture_follow_up(kb, nlp, name, rule, text):
    _, result = run(kb, nlp, fixture(name))
    assert (result.followup_rule, result.followup) == (rule, text)


def test_strong_fixture_has_no_issues(kb, nlp):
    engine, _ = run(kb, nlp, fixture("strong"))
    assert engine.wm.facts("ISSUE") == []
    assert engine.wm.facts("WELL-STRUCTURED")


def test_follow_up_answer_closes_the_gap(kb, nlp):
    follow = spoken("In the end, we won second place out of forty teams.", offset_ms=90_000)
    _, result = run(kb, nlp, [fixture("no_result"), follow])
    assert result.followup is None


def test_every_fact_is_in_the_vocabulary(kb, nlp):
    vocab = yaml.safe_load((KNOWLEDGE / "vocabulary.yaml").read_text())["predicates"]
    for name in ("strong", "no_result", "we_heavy", "hypothetical", "off_topic"):
        for f in content_facts("q1", fixture(name), nlp, competency="teamwork"):
            assert vocab[f.pred]["producer"] == f.source == "M5"
            assert len(f.args) == len(vocab[f.pred]["args"]), f


def test_no_facts_for_an_empty_answer(nlp):
    assert content_facts("q1", Transcript([]), nlp) == []


# ---------------------------------------------------------------- measures


@pytest.mark.parametrize(("text", "expected"), [
    ("Last spring, I joined a lab. We built a robot.", True),
    ("At my internship I fixed a bug.", True),
    ("I was the treasurer of a club. I kept the books.", True),
    ("If I was on a team, I would make a plan.", False),
    ("I really like programming. I learn fast.", False),
    ("Every day I write code. I like it.", False),
])
def test_context_in_opening(nlp, text, expected):
    assert analyze(nlp, text).context_in_opening()[0] is expected


@pytest.mark.parametrize(("text", "ratio"), [
    ("I wrote the code and I tested it.", 0.0),
    ("We wrote the code and we tested it. I fixed a bug.", 2.0),
    ("We wrote the code.", 99.0),
])
def test_pronoun_ratio(nlp, text, ratio):
    assert analyze(nlp, text).pronoun_ratio()[0] == ratio


def test_pronoun_ratio_without_pronouns(nlp):
    assert analyze(nlp, "The server crashed twice.").pronoun_ratio() is None


def test_conditional_share(nlp):
    share, span = analyze(nlp, "I wrote a plan. I would call the client.").conditional_share()
    assert share == 0.5 and span is not None
    assert analyze(nlp, "It was fine.").conditional_share() is None


def test_quantified_result_span_points_at_the_number(nlp):
    c = analyze(nlp, "As a result, load time fell by 40 percent for our users.")
    [number] = c.quantified_results()
    assert number.text == "40 percent"
    words = [w.text for w in c.turns[0].words_in(number.span)]
    assert words == ["40", "percent"]


def test_numbers_outside_the_result_do_not_count(nlp):
    assert analyze(nlp, "Last year we had three servers. I fixed them. "
                        "In the end, it worked.").quantified_results() == []


def test_negative_outcome_and_reflection(nlp):
    c = analyze(nlp, "Last fall I led a project. I planned the work alone. "
                     "I skipped the tests. The launch failed badly.")
    assert [m.phrase for m in c.negative_outcomes()] == ["failed"]
    assert c.reflection() is None
    c = analyze(nlp, "In the end, the launch failed. I learned to ask for help.")
    assert c.reflection().text == "I learned to ask for help."


def test_hypothetical_setback_is_not_an_outcome(nlp):
    c = ContentAnalyzer(fixture("hypothetical"), nlp)
    assert c.negative_outcomes() == []


def test_initiative_needs_i_as_the_subject(nlp):
    c = analyze(nlp, "I proposed a new schedule. My manager decided the rest.")
    assert [m.phrase for m in c.initiative_verbs()] == ["proposed"]
    assert analyze(nlp, "We organized the files.").initiative_verbs() == []


def test_story_count(nlp):
    two = ("Last summer I was an intern. I wrote a parser. I tested the parser. "
           "In my junior year I was a tutor. I wrote a guide.")
    assert analyze(nlp, two).story_count() == 2
    assert ContentAnalyzer(fixture("strong"), nlp).story_count() == 1


def test_a_remark_in_the_middle_is_not_a_new_story(nlp):
    one = ("Last summer I was an intern. I wrote a parser. "
           "Honestly, it was really hard at the beginning. "
           + "I asked for help. I fixed the parser. I tested it. " * 3)
    c = analyze(nlp, one)
    assert [s.label for s in c.segments].count("situation") == 2     # still labeled
    assert c.story_count() == 1


def test_a_number_in_what_should_happen_is_not_a_result(nlp):
    c = analyze(nlp, "I check the forms. Users should never see two different answers.")
    assert c.quantified_results() == [] and c.in_label("result") == []
    assert analyze(nlp, "As a result, it would save 20 percent.").quantified_results() == []
    assert analyze(nlp, "As a result, we could cut the cost by 20 percent.").quantified_results()


def test_takeaway_is_a_reflection_and_not_an_action(nlp):
    c = analyze(nlp, "I fixed the server. I tested it twice. I told the team. "
                     "And what I took away is that planning comes first.")
    assert c.reflection() is not None
    assert c.in_label("result")[-1].text.startswith("And what I took away")


def test_hedges_blame_and_generic_claims(nlp):
    c = analyze(nlp, "I always help. I think it was his fault.")
    assert [m.phrase for m in c.generic_claims()] == ["I always"]
    assert [m.phrase for m in c.hedges()] == ["I think"]
    assert [m.phrase for m in c.blame_cues()] == ["his fault"]


# ---------------------------------------------------------------- relevance


def relevance_errors(nlp, part):
    cases = yaml.safe_load((FIXTURES / "relevance.yaml").read_text())[part]
    return [c["text"] for c in cases
            if (analyze(nlp, c["text"], question=c["question"], competency=c["competency"])
                .relevance() >= 0.3) != c["relevant"]]


def test_relevance_separates_the_dev_answers(nlp):
    assert relevance_errors(nlp, "dev") == []


def test_relevance_on_held_out_answers(nlp):
    """One known miss: a short story without cue words (see CHANGELOG)."""
    assert len(relevance_errors(nlp, "held_out")) <= 1
