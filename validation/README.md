# Validation

How well does STARlight agree with people who did not write its rules? Recordings and
transcripts stay on this computer (`audio/` and `transcripts/` are in `.gitignore`,
because the repository is public). Ratings files are committed: use initials, not names.

Run everything from `backend/` with the virtual environment active.

| Step | Who | What |
|---|---|---|
| 1 | Speakers | Record the answers in `samples.yaml` as `audio/sample01.webm`, ... Fewer than 10 is fine; the numbers then say less. Get each speaker's agreement |
| 2 | You | `python scripts/validate.py form --rater AB` writes `ratings_AB.csv` |
| 3 | Rater | Listens and fills in the form **before** seeing any STARlight result or `samples.yaml` |
| 4 | You | `python scripts/validate.py run` transcribes and rates every recording (`system_ratings.csv`) |
| 5 | You | `python scripts/validate.py compare` writes `results.md` |
| 6 | You | `python scripts/validate.py star-sheet`, fill in `star_labels.csv` without looking at STARlight's labels, then `python scripts/validate.py star` |

**Filling in the form.** For each criterion write `strong`, `adequate` or `needs-work`:
- *relevance*: does it answer the question?
- *clarity*: is it easy to listen to (pace, fillers, pauses)?
- *organization*: does the story have a clear shape and a sensible length?
- *examples*: one real example, clear what the speaker did, with a result?

`followup`: the one thing you would ask next, as a code: `none`, `expand` (too short),
`repeat-question` (off topic), `specific-example` (hypothetical or general), `ownership`
(what did you do?), `outcome` (what happened?), `evidence` (how do you know it worked?),
`lesson` (what did you learn?).

**Tuning.** If you change rules after `compare`, rename the old `results.md` to
`results_before.md`, log the change in `backend/knowledge/CHANGELOG.md` and run steps 4–5
again. Say in the report that the same recordings were used for tuning and testing.
