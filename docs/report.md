# STARlight: Milestone #3 report (draft)

CIS4930 Multimedia Expert Systems, University of Florida, Fall 2026 (Prof. Jonathan Kavalan)
Team: Lan Anh Do (team leader), Bhavana Kavarthapu, Nancy Vutuan, Aradhana Hegde, Parth Upadhyaya
December 2, 2026

## 1. Overview

STARlight is a multimedia expert system for behavioral interview practice. From a job
description, an interview format and a duration it plans a mock interview, asks questions,
listens to spoken answers, decides in real time whether to ask a follow-up, and afterwards
returns a synchronized transcript with ratings and feedback on four criteria: relevance,
clarity, organization and supporting examples.

Every decision comes from explicit rules over facts. No language model takes part in the
reasoning. Speech recognition (Whisper) and language analysis (spaCy) only turn media into
facts.

**[TODO: screenshots of the plan, live and report pages]**

## 2. Changes since Milestone #2

| Milestone #2 | Now | Why |
|---|---|---|
| 17 rules | 73 rules under 53 numbers (`docs/rules.md`) | Target was at least 50 |
| Experts confirm the rules | We emailed the experts and received informal input only: rules need to be specific, and direction on how to format them. **No rule has been confirmed,** so all 73 keep status `hypothesis` | Detailed feedback had not arrived when this report was written |
| Work split by module over five members | Split by area (section 10) | Milestone #2 was a plan made early; the work was redistributed as the project developed |
| Follow-up within "5 seconds" in one place, "5–10 seconds" in another | 5 s from pressing Done | Made consistent |
| "Two domain experts" in the text, three in the table | Two: Dr. Amanpreet Kapoor and Crystal Burton | The milestone was inconsistent |
| Relevance from keyword overlap < 30 % (R10) | Topic cues plus described actions | The spaCy similarity we planned to add scored an off-topic answer above a strong one (section 5) |
| Live transcription with a small model | `tiny.en` live, `small.en` for the report | Benchmark (section 6) |
| 32 classes, 79 methods | The planned classes exist except `ReplayPlayer` and `TranscriptView`, which are one React component (`Replay`); some methods moved or were renamed | |

## 3. Knowledge acquisition

The seven steps are on-site observation, problem discussion, problem description, problem
analysis, system refinement, system examination and system validation.

| Step | Status |
|---|---|
| On-site observation, problem discussion, problem description | Not done as sessions; contact with the experts was by email |
| Problem analysis | R1–R17 drafted by the team for Milestone #2; R18–R54 drafted with an AI tool from common coaching practice. All are hypotheses. **[TODO: confirm]** |
| System refinement | Rules changed while testing on fixtures we wrote; every change is in `backend/knowledge/CHANGELOG.md`. The experts' informal input (be specific; how to format rules) was general and is not linked to single rules |
| System examination | Not done by experts |
| System validation | One recording rated by one person who is not an expert (section 7); not by experts |

Lecture 8 warns "Don't be your own expert!". Without a rule-by-rule expert review, the rules
rest mainly on the team and an AI tool, and this is the main limitation of the knowledge base. Each rule carries a
`status` and a `source`, so an expert can confirm, revise or reject rules one by one by
editing a YAML file.

## 4. System design

```mermaid
flowchart LR
  subgraph Browser["M3 web app"]
    Setup --> Plan --> Live --> Report
  end
  subgraph Server["M8 API, SQLite, audio files"]
    Ctl[SessionController]
  end
  Live -- "10 s Opus chunks" --> Ctl
  Ctl --> M1[M1 job description] & M4[M4 speech] & M5[M5 content]
  M1 & M4 & M5 -- facts --> WM[(working memory)]
  KB[(rules, fuzzy sets)] --> M6[M6 inference engine]
  WM <--> M6
  M6 --> M2[M2 planner] & F[follow-up selector] & M7[M7 feedback, report]
  M7 -- "JSON / XML" --> Report
```

### 4.1 Media on one timeline
Every fact carries a time span in milliseconds of session time, and a conclusion inherits the
spans of the facts behind it. This is what lets a feedback item jump to a moment in the audio.
Pauses stop both the recording and the session clock, so the two stay aligned. Each answer
turn is one Opus/WebM recording at 32 kbps, uploaded in 10 s chunks. The server decodes it to
16 kHz 16-bit mono PCM for recognition and keeps a seekable Ogg copy for replay.

### 4.2 Facts and rules
Rules read only facts such as `(STAR-SEGMENT q1 result 2)` or `(PACE q1 152)`. A rule's
conditions can match facts, their absence (`not`), counts, arithmetic tests and fuzzy sets.
All predicates are declared in `vocabulary.yaml`, and `KnowledgeBase.validate()` checks
every rule against it, including contradictory conclusions and negative feedback without a tip.

### 4.3 Inference
- **Forward chaining** for planning, answer analysis, delivery, session control, ratings and
  feedback. Conflicts are resolved by priority, then specificity, then recency, then rule order.
  Each match fires once (refraction).
- **Backward chaining** for the follow-up: prove `(COMPLETE q)` through the sub-goals answered,
  on topic, real example, clear ownership, result stated, result supported and lesson stated, in
  that order. The first one that fails selects the question.
- **Fuzzy strength:** trapezoidal sets for duration and pace. Strength is the minimum membership
  degree times the minimum certainty; a rule fires at 0.5 or more.
- **Explanation:** HOW shows the rule and facts behind a conclusion. WHY NOT shows every issue
  that kept a criterion from Strong.

### 4.4 Content analysis
STAR labels come from a scored rule-based classifier (cue phrases, grammar, position). A
sentence with weak evidence stays unlabeled, so an answer does not get a Result only because
it has a last sentence. Deviations and thresholds are in the changelog.

### 4.5 Session description
MPEG-7 concepts: Session → Question → Answer → Segment description schemes with descriptors
(pace, fillers, pauses, ...), checked against a JSON Schema, with an XML export of the same tree.
The tag names are in the style of MPEG-7; the file is not a conforming MPEG-7 document.

## 5. Implementation notes and what we learned

- **Vector similarity did not measure relevance.** On our fixtures it scored an off-topic
  answer 0.94 and a strong answer 0.90. The replacement got 10 of 10 right on the short answers
  used to choose it and 9 of 10 on a held-out set. We wrote both sets ourselves.
- **Whisper drops fillers.** A filler-rich prompt helps: on one synthetic clip with six fillers,
  `tiny.en` found 6 with the prompt and 3 without, and it invented none on three clean clips.
- **Ratings needed "no example" rules (R54).** Before, an off-topic one-sentence answer could be
  rated adequate on examples.
- **R4 needs to be re-derived after each question picked,** because a covered competency is
  blocked only while others are uncovered.

## 6. Testing and performance

**Tests:** 302 backend and 45 frontend tests, run in GitHub Actions on every pull request.
Whisper tests are skipped there, because CI does not download models.
**End to end:** a complete interview in real Chrome with a simulated microphone playing
synthetic speech: four chunks uploaded, correct follow-up, report, seekable replay. On that
session both tested jumps landed exactly on the transcript's word times.
**First real voice:** one 6-minute phone session by a team member (one question, one
follow-up) worked from recording to report. It also showed five wrong judgments, which we
fixed and logged in `backend/knowledge/CHANGELOG.md`: a remark counted as a second story, a
number in "should never see two different answers" counted as a measured result, follow-up
time counted in "too long", a tip that blamed the setup without looking at it, and "what I
took away" labeled Action. Because the fixes were made on this answer, it is development
data, not validation.

**Follow-up latency** for a synthetic 120 s answer, from Done to the decision, through the
web API on an Apple M2 (`docs/benchmark.md`):

| Device | 1st request (cold) | 2nd | 3rd |
|---|---:|---:|---:|
| CPU | 4.92 s | 3.75 s | 3.61 s |
| Apple GPU (MPS, experimental) | 3.15 s | 2.89 s | 2.81 s |

All six are within the 5 s target. This is one machine and one synthetic clip.

The real session was slower on its long answer: 5.9 s for a 214 s answer (over the target,
but the answer was longer than the two minutes the target assumes) and 3.5 s for a 131 s one.
Repeating the 214 s answer offline with the validation script gave 9.9, 5.4 and 4.9 s on MPS
and 13.6 s on CPU, on an 8 GB machine that was swapping memory, so free memory matters.
**[TODO: demo laptop, nothing else running]**

## 7. Validation

**Scope: one recording, one rater.** This is a worked example; it says nothing about accuracy
in general. The kit in `validation/` was planned for ten recordings.

- The recording (`sample03`, 214 s) is the first real session of section 6.
- DN rated it from 1 to 5. We converted the scores to the three levels afterwards (1–2
  needs-work, 3 adequate, 4–5 strong). DN is not on the team and is not the speaker, and had
  not seen STARlight's report before rating (as reported by the team). DN is a
  student with interviewing experience, not an interview expert.
- The rules were changed after looking at this recording and before DN's scores reached us,
  so "after" below is not an independent test. "Before" is the report of the original session,
  which also included the answer to the follow-up.

| | DN | STARlight before the fixes | STARlight after the fixes |
|---|---|---|---|
| Relevance | strong (5) | strong | strong |
| Clarity | strong (4) | strong | strong |
| Organization | needs-work (2) | needs-work | adequate |
| Examples | strong (4) | strong | adequate |
| Follow-up | none | evidence (R8) | evidence (R8) |

Agreement on the four criteria was 4 of 4 before the fixes and 2 of 4 after them. (If a 4 is
read as adequate instead of strong, it is 2 of 4 both times.) We kept the
fixes because two of the earlier matches rested on wrong reasons: "needs-work" needed a second
story that was not there, and "strong" needed a number that was not a result.

**What we learned from the differences:**
- **Organization:** DN's reasons were missing transitions ("needs better transitions to show
  where they are") and length. STARlight found the length (R13). It has no rule about
  transitions between the parts of the answer, which is a gap in the knowledge base.
- **Examples and follow-up:** R8 asks for a number or a reaction behind every result and calls
  the example adequate without one. DN considered the answer complete. One rater cannot say
  whether R8 is too strict; it is a question for an expert.

We did not change any rule after DN's ratings. Full output: `validation/results.md`. STAR label
accuracy was not measured.

## 8. Limitations

- Experts gave informal input but did not review the rules one by one, and validation is one recording rated by one person (section 7).
- The fixtures used to develop the rules were written by us; some thresholds were chosen on them.
- A story about the wrong topic with several actions is not recognized as off topic, and a short
  on-topic story without cue words can be called off topic.
- "I would" for past habits counts as hypothetical.
- A follow-up answer that only says what one *would* do is not called hypothetical when the
  first answer was told in the past tense.
- Some uses of "like" as a filler are missed, and technical and product names were misheard in the real session.
- A number near the end of an answer can be taken for a measurable result (seen with a cut-off
  answer: "We had 24 ...").
- "Missing result" has no moment of its own; its marker points to the whole answer.
- Feedback times depend on Whisper's word times. Accents and background noise were not tested.
- English only; scanned PDFs cannot be read; one computer, no login.
- The job descriptions in the tests are ours, not real postings. The real session
  used one real internship posting.

## 9. User guide

Installation and settings are in `README.md`, the demo in `docs/demo.md`.

1. Paste a job description or choose a PDF, pick format and length, test the microphone.
2. Read the plan. "How was this chosen?" shows the rule.
3. Press Start answering, speak, press Done answering. Answer follow-ups the same way. Pause
   stops the clock and the recording; Skip sends no answer.
4. Press Get my report. Click a rating for its explanation, a marker or word to hear that
   moment, and "Why this feedback?" for the rule behind an item.
5. Download the session as JSON or XML, or delete it with its recordings.

## 10. Contributions and use of AI tools

| Member | Contribution |
|---|---|
| Lan Anh Do | Team leader; backend; frontend |
| Bhavana Kavarthapu | Backend; frontend; writing and reviewing rules |
| Nancy Vutuan | Frontend; writing and reviewing rules |
| Aradhana Hegde | Validation and testing |
| Parth Upadhyaya | Validation and testing |

Each member confirmed their role to the team leader. "Reviewing
rules" here is review by the team; it does not replace review by an expert (section 3).

**AI tools.** The code in the repository, including the automated tests, was written with Claude
Code (Anthropic) under the direction of the team leader, who tested the application and merged
every change. All commits come from the team leader's account. Rules R18–R54, the lexicons and
question bank, and drafts of this report were also written with it. R1–R17 come from Milestone
#2. The ratings in section 7 are DN's own. No AI tool takes part in the running system's
reasoning. The course has no
policy on AI tools (as reported by the team leader); we disclose their use anyway.
**[TODO: team confirms this paragraph]**

## Appendix

- Rule table: `docs/rules.md`. Change log: `backend/knowledge/CHANGELOG.md`
- Benchmark: `docs/benchmark.md`
- **[TODO: signed expert statements: attach if signed, otherwise say they were not]**
