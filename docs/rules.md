# Rule table

Generated from `backend/knowledge/rules.yaml` by `backend/scripts/rules_table.py`.

73 rules under 53 numbers (R14, R47–R50 and R54 have lettered variants, R16 has sub-goals). Status: 73 hypothesis.

## question_planning (11)

| ID | Name | Priority | IF | THEN | Follow-up |
|---|---|---:|---|---|---|
| R1 | leadership-cues | 50 | `(JD-CUE leadership ?cue)` | `(TARGET-COMPETENCY leadership HIGH)` |  |
| R2 | collaboration-cues | 50 | `(JD-CUE teamwork ?cue)` | `(TARGET-COMPETENCY teamwork HIGH)` |  |
| R3 | question-count | 60 | `(SESSION-DURATION ?d)`<br>`?n = max(1, floor((?d - 5) / 6))`<br>`?budget = (?d - 5) * 60000 // ?n` | `(QUESTION-COUNT ?n)`; `(QUESTION-BUDGET ?budget)` |  |
| R4 | cover-competencies-first | 40 | `(PLANNED ?q ?c)`<br>`(TARGET-COMPETENCY ?other ?level)`<br>`NOT (PLANNED ?_ ?other)` | `(BLOCK-COMPETENCY ?c)` |  |
| R18 | conflict-cues | 50 | `(JD-CUE conflict ?cue)` | `(TARGET-COMPETENCY conflict HIGH)` |  |
| R19 | problem-solving-cues | 50 | `(JD-CUE problem-solving ?cue)` | `(TARGET-COMPETENCY problem-solving HIGH)` |  |
| R20 | challenges-cues | 50 | `(JD-CUE challenges ?cue)` | `(TARGET-COMPETENCY challenges HIGH)` |  |
| R21 | default-competencies | 30 | `(SESSION-DURATION ?d)`<br>`NOT (TARGET-COMPETENCY ?_ HIGH)` | `(TARGET-COMPETENCY teamwork MEDIUM)`; `(TARGET-COMPETENCY problem-solving MEDIUM)`; `(TARGET-COMPETENCY challenges MEDIUM)` |  |
| R22 | early-career-examples | 30 | `(EARLY-CAREER-CUE ?cue)` | `(PREFER-EXAMPLES academic)` |  |
| R23 | rank-by-cues | 25 | `(QUESTION-COUNT ?n)`<br>`?high = COUNT (TARGET-COMPETENCY ?_ HIGH)`<br>`?high > ?n`<br>`(TARGET-COMPETENCY ?c HIGH)`<br>`?k = COUNT (JD-CUE ?c ?_)` | `(CUE-WEIGHT ?c ?k)` |  |
| R24 | fill-with-other-competencies | 20 | `(QUESTION-COUNT ?n)`<br>`?targets = COUNT (TARGET-COMPETENCY ?_ ?_)`<br>`?n > ?targets`<br>`(COMPETENCY ?c)`<br>`NOT (TARGET-COMPETENCY ?c ?_)` | `(TARGET-COMPETENCY ?c MEDIUM)` |  |

## answer_analysis (18)

| ID | Name | Priority | IF | THEN | Follow-up |
|---|---|---:|---|---|---|
| R5 | missing-context | 30 | `(ANSWER ?a)`<br>`(CONTEXT-IN-OPENING ?a no)` | `(MISSING-CONTEXT ?a)`; `(ISSUE ?a organization missing-context)` |  |
| R6 | unclear-ownership | 30 | `(ANSWER ?a)`<br>`(PRONOUN-RATIO ?a ?ratio)`<br>`?ratio > 2` | `(UNCLEAR-OWNERSHIP ?a)`; `(ISSUE ?a examples unclear-ownership)` | What did you personally do? |
| R7 | missing-result | 30 | `(ANSWER ?a)`<br>`NOT (STAR-SEGMENT ?a result ?_)` | `(MISSING-RESULT ?a)`; `(ISSUE ?a organization missing-result)` | What was the outcome? |
| R8 | unsupported-result | 30 | `(ANSWER ?a)`<br>`(STAR-SEGMENT ?a result ?i)`<br>`NOT (QUANTIFIED-RESULT ?a ?_)`<br>`NOT (STAKEHOLDER-REACTION ?a ?_)` | `(UNSUPPORTED-RESULT ?a)`; `(ISSUE ?a examples unsupported-result)` | How did you know it worked? |
| R9 | hypothetical-answer | 30 | `(ANSWER ?a)`<br>`(CONDITIONAL-SHARE ?a ?share)`<br>`?share > 0.5` | `(HYPOTHETICAL-ANSWER ?a)`; `(ISSUE ?a examples hypothetical)` | Can you tell me about a specific time that actually happened? |
| R10 | off-topic | 35 | `(ANSWER ?a)`<br>`(RELEVANCE ?a ?score)`<br>`?score < 0.3` | `(OFF-TOPIC ?a)`; `(ISSUE ?a relevance off-topic)` | Let me ask that again: {question} |
| R11 | thin-action | 30 | `(ANSWER ?a)`<br>`(ACTION-SHARE ?a ?share)`<br>`?share < 0.4` | `(THIN-ACTION ?a)`; `(ISSUE ?a organization thin-action)` |  |
| R30 | bare-answer | 40 | `(ANSWER ?a)`<br>`(ANSWER-DURATION ?a ?s)`<br>`(WORD-COUNT ?a ?w)`<br>`?s < 15 and ?w < 25` | `(BARE-ANSWER ?a)`; `(ISSUE ?a organization bare-answer)` | Take your time — can you walk me through it? |
| R31 | well-structured | 25 | `(ANSWER ?a)`<br>`(STAR-SEGMENT ?a situation ?_)`<br>`(STAR-SEGMENT ?a task ?_)`<br>`(STAR-SEGMENT ?a action ?_)`<br>`(STAR-SEGMENT ?a result ?_)`<br>`(ACTION-SHARE ?a ?share)`<br>`?share >= 0.4` | `(WELL-STRUCTURED ?a)`; `(STRENGTH ?a organization well-structured)` |  |
| R32 | shows-learning | 25 | `(REFLECTION ?a)` | `(STRENGTH ?a examples shows-learning)` |  |
| R33 | multiple-stories | 30 | `(ANSWER ?a)`<br>`(STORY-COUNT ?a ?n)`<br>`?n >= 2` | `(MULTIPLE-EXAMPLES ?a)`; `(ISSUE ?a organization multiple-stories)` |  |
| R34 | generic-answer | 30 | `(ANSWER ?a)`<br>`(GENERIC-CLAIM ?a ?phrase ?at)`<br>`NOT (STAR-SEGMENT ?a situation ?_)` | `(GENERIC-ANSWER ?a)`; `(ISSUE ?a examples generic)` | Can you give me one specific time that happened? |
| R35 | blame-framing | 30 | `(QUESTION ?a conflict)`<br>`(BLAME-CUE ?a ?phrase ?at)`<br>`(PRONOUN-RATIO ?a ?ratio)`<br>`(ACTION-SHARE ?a ?share)`<br>`?ratio > 1 or ?share < 0.4` | `(BLAME-FRAMING ?a)`; `(ISSUE ?a examples blame-framing)` |  |
| R36 | missing-lesson | 30 | `(NEGATIVE-OUTCOME ?a ?text)`<br>`NOT (REFLECTION ?a)` | `(MISSING-LESSON ?a)`; `(ISSUE ?a examples missing-lesson)` | What did you learn from it? |
| R37 | weak-leadership-evidence | 30 | `(QUESTION ?a leadership)`<br>`(ANSWER ?a)`<br>`NOT (INITIATIVE-VERB ?a ?_ ?_)` | `(WEAK-COMPETENCY-EVIDENCE ?a)`; `(ISSUE ?a relevance weak-evidence)` |  |
| R38 | clear-ownership-strength | 25 | `(PRONOUN-RATIO ?a ?ratio)`<br>`(ACTION-SHARE ?a ?share)`<br>`?ratio <= 1 and ?share >= 0.4` | `(STRENGTH ?a examples clear-ownership)` |  |
| R39 | measurable-impact | 25 | `(QUANTIFIED-RESULT ?a ?text)` | `(STRENGTH ?a examples measurable-impact)` |  |
| R40 | long-setup | 30 | `(SITUATION-SHARE ?a ?share)`<br>`?share > 0.35`<br>`(STAR-SEGMENT ?a situation ?i)` | `(LONG-SETUP ?a)`; `(ISSUE ?a organization long-setup)` |  |

## delivery (9)

| ID | Name | Priority | IF | THEN | Follow-up |
|---|---|---:|---|---|---|
| R12 | answer-too-short | 20 | `(ANSWER ?a)`<br>`(ANSWER-DURATION ?a ?seconds)`<br>`answer_duration ?seconds is SHORT` | `(TOO-SHORT ?a)`; `(ISSUE ?a organization too-short)` |  |
| R13 | answer-too-long | 20 | `(ANSWER ?a)`<br>`(ANSWER-DURATION ?a ?seconds)`<br>`answer_duration ?seconds is LONG` | `(TOO-LONG ?a)`; `(ISSUE ?a organization too-long)` |  |
| R14a | fast-pace | 20 | `(ANSWER ?a)`<br>`(PACE ?a ?wpm)`<br>`pace ?wpm is FAST` | `(CLARITY-ISSUE ?a fast-pace all)`; `(ISSUE ?a clarity fast-pace)` |  |
| R14b | filler-words | 20 | `(ANSWER ?a)`<br>`(FILLER-RATE ?a ?rate)`<br>`?rate > 6`<br>`(FILLER ?a ?word ?at)` | `(CLARITY-ISSUE ?a filler ?at)`; `(ISSUE ?a clarity fillers)` |  |
| R41 | slow-pace | 20 | `(ANSWER ?a)`<br>`(PACE ?a ?wpm)`<br>`pace ?wpm is SLOW` | `(CLARITY-ISSUE ?a slow-pace all)`; `(ISSUE ?a clarity slow-pace)` |  |
| R42 | long-pauses | 20 | `(ANSWER ?a)`<br>`?n = COUNT (LONG-PAUSE ?a ?_ ?_)`<br>`?n >= 3`<br>`(LONG-PAUSE ?a ?at ?ms)` | `(CLARITY-ISSUE ?a pause ?at)`; `(ISSUE ?a clarity long-pauses)` |  |
| R43 | hedging | 20 | `(ANSWER ?a)`<br>`(ANSWER-DURATION ?a ?s)`<br>`?h = COUNT (HEDGE ?a ?_ ?_)`<br>`?rate = ?h * 60 / max(?s, 1)`<br>`?rate > 3`<br>`(HEDGE ?a ?phrase ?at)` | `(CLARITY-ISSUE ?a hedge ?at)`; `(ISSUE ?a clarity hedging)` |  |
| R44 | clear-delivery | 15 | `(ANSWER ?a)`<br>`(PACE ?a ?wpm)`<br>`pace ?wpm is NORMAL`<br>`(FILLER-RATE ?a ?rate)`<br>`?rate <= 3` | `(STRENGTH ?a clarity clear-delivery)` |  |
| R45 | good-length | 15 | `(ANSWER ?a)`<br>`(ANSWER-DURATION ?a ?s)`<br>`answer_duration ?s is IDEAL` | `(STRENGTH ?a organization good-length)` |  |

## session_control (6)

| ID | Name | Priority | IF | THEN | Follow-up |
|---|---|---:|---|---|---|
| R15 | over-budget | 90 | `(ELAPSED ?q ?elapsed)`<br>`(BUDGET ?q ?budget)`<br>`?elapsed > ?budget + 30000` | `(OVER-BUDGET ?q)`; `(SKIP-FOLLOWUP ?q over-budget)` |  |
| R25 | phone-followup-cap | 80 | `(INTERVIEW-FORMAT phone)` | `(FOLLOWUP-CAP 1)` |  |
| R26 | panel-followup-cap | 80 | `(INTERVIEW-FORMAT panel)` | `(FOLLOWUP-CAP 2)` |  |
| R27 | one-way-video | 80 | `(INTERVIEW-FORMAT video)` | `(FOLLOWUP-CAP 0)` |  |
| R28 | followup-cap-reached | 85 | `(FOLLOWUPS-ASKED ?q ?k)`<br>`(FOLLOWUP-CAP ?cap)`<br>`?k >= ?cap` | `(SKIP-FOLLOWUP ?q cap-reached)` |  |
| R29 | no-time-for-next | 85 | `(TIME-LEFT ?t)`<br>`(NEXT-QUESTION ?q)`<br>`(BUDGET ?q ?b)`<br>`?t < ?b` | `(GO-TO-CLOSING ?q)` |  |

## goal (8)

| ID | Name | Priority | IF | THEN | Follow-up |
|---|---|---:|---|---|---|
| R16 | complete-answer | 100 | `(ANSWER ?a)`<br>`(ANSWERED ?a)`<br>`(ON-TOPIC ?a)`<br>`(REAL-EXAMPLE ?a)`<br>`(CLEAR-OWNERSHIP ?a)`<br>`(RESULT-STATED ?a)`<br>`(RESULT-SUPPORTED ?a)`<br>`(LESSON-STATED ?a)` | `(COMPLETE ?a)` |  |
| R16.0 | answered | 0 | `(ANSWER ?a)`<br>`NOT (BARE-ANSWER ?a)` | `(ANSWERED ?a)` |  |
| R16.1 | on-topic | 0 | `(ANSWER ?a)`<br>`NOT (OFF-TOPIC ?a)` | `(ON-TOPIC ?a)` |  |
| R16.2 | real-example | 0 | `(ANSWER ?a)`<br>`NOT (HYPOTHETICAL-ANSWER ?a)`<br>`NOT (GENERIC-ANSWER ?a)` | `(REAL-EXAMPLE ?a)` |  |
| R16.3 | clear-ownership | 0 | `(ANSWER ?a)`<br>`NOT (UNCLEAR-OWNERSHIP ?a)` | `(CLEAR-OWNERSHIP ?a)` |  |
| R16.4 | result-stated | 0 | `(ANSWER ?a)`<br>`NOT (MISSING-RESULT ?a)` | `(RESULT-STATED ?a)` |  |
| R16.5 | result-supported | 0 | `(ANSWER ?a)`<br>`NOT (UNSUPPORTED-RESULT ?a)` | `(RESULT-SUPPORTED ?a)` |  |
| R16.6 | lesson-stated | 0 | `(ANSWER ?a)`<br>`NOT (MISSING-LESSON ?a)` | `(LESSON-STATED ?a)` |  |

## rating (18)

| ID | Name | Priority | IF | THEN | Follow-up |
|---|---|---:|---|---|---|
| R46 | relevance-needs-work | 10 | `(OFF-TOPIC ?a)` | `(RATING ?a relevance needs-work)` |  |
| R47a | relevance-adequate | 10 | `(ANSWER ?a)`<br>`NOT (OFF-TOPIC ?a)`<br>`(RELEVANCE ?a ?score)`<br>`?n = COUNT (ISSUE ?a relevance ?_)`<br>`?score < 0.6 or ?n > 0` | `(RATING ?a relevance adequate)` |  |
| R47b | relevance-strong | 10 | `(ANSWER ?a)`<br>`(RELEVANCE ?a ?score)`<br>`?score >= 0.6`<br>`NOT (ISSUE ?a relevance ?_)` | `(RATING ?a relevance strong)` |  |
| R48a | clarity-strong | 10 | `(ANSWER ?a)`<br>`(PACE ?a ?_)`<br>`NOT (ISSUE ?a clarity ?_)` | `(RATING ?a clarity strong)` |  |
| R48b | clarity-adequate | 10 | `(ANSWER ?a)`<br>`?n = COUNT (ISSUE ?a clarity ?_)`<br>`?n == 1` | `(RATING ?a clarity adequate)` |  |
| R48c | clarity-needs-work | 10 | `(ANSWER ?a)`<br>`?n = COUNT (ISSUE ?a clarity ?_)`<br>`?n >= 2` | `(RATING ?a clarity needs-work)` |  |
| R49a | organization-strong | 10 | `(ANSWER ?a)`<br>`NOT (ISSUE ?a organization ?_)` | `(RATING ?a organization strong)` |  |
| R49b | organization-adequate | 10 | `(ANSWER ?a)`<br>`?n = COUNT (ISSUE ?a organization ?_)`<br>`?n == 1` | `(RATING ?a organization adequate)` |  |
| R49c | organization-needs-work | 10 | `(ANSWER ?a)`<br>`?n = COUNT (ISSUE ?a organization ?_)`<br>`?n >= 2` | `(RATING ?a organization needs-work)` |  |
| R50a | examples-strong | 10 | `(ANSWER ?a)`<br>`NOT (NO-EXAMPLE ?a)`<br>`(STAR-SEGMENT ?a result ?_)`<br>`NOT (ISSUE ?a examples ?_)` | `(RATING ?a examples strong)` |  |
| R50b | examples-adequate | 10 | `(ANSWER ?a)`<br>`NOT (NO-EXAMPLE ?a)`<br>`?n = COUNT (ISSUE ?a examples ?_)`<br>`?n == 1` | `(RATING ?a examples adequate)` |  |
| R50c | examples-needs-work | 10 | `(ANSWER ?a)`<br>`?n = COUNT (ISSUE ?a examples ?_)`<br>`?n >= 2` | `(RATING ?a examples needs-work)` |  |
| R50d | examples-adequate-no-result | 10 | `(ANSWER ?a)`<br>`NOT (NO-EXAMPLE ?a)`<br>`NOT (STAR-SEGMENT ?a result ?_)`<br>`NOT (ISSUE ?a examples ?_)` | `(RATING ?a examples adequate)` |  |
| R54a | no-example-bare | 15 | `(BARE-ANSWER ?a)` | `(NO-EXAMPLE ?a)` |  |
| R54b | no-example-off-topic | 15 | `(OFF-TOPIC ?a)` | `(NO-EXAMPLE ?a)` |  |
| R54c | no-example-hypothetical | 15 | `(HYPOTHETICAL-ANSWER ?a)` | `(NO-EXAMPLE ?a)` |  |
| R54d | no-example-generic | 15 | `(GENERIC-ANSWER ?a)` | `(NO-EXAMPLE ?a)` |  |
| R50e | examples-needs-work-no-example | 10 | `(NO-EXAMPLE ?a)` | `(RATING ?a examples needs-work)` |  |

## feedback (3)

| ID | Name | Priority | IF | THEN | Follow-up |
|---|---|---:|---|---|---|
| R17 | lead-with-strength | 10 | `(STRENGTH ?a ?criterion ?kind)`<br>`NOT (ISSUE ?a ?criterion ?_)` | `(LEAD-STRENGTH ?a ?criterion ?kind)` |  |
| R51 | feedback-cap | 10 | `(ANSWER ?a)`<br>`?n = COUNT (ISSUE ?a ?_ ?_)`<br>`?n > 3` | `(FEEDBACK-CAP ?a 3)` |  |
| R53 | session-pattern | 10 | `(ISSUE ?a ?criterion ?kind)`<br>`?n = COUNT (ISSUE ?_ ?criterion ?kind)`<br>`?n >= 2` | `(SESSION-PATTERN ?criterion ?kind ?n)` |  |
