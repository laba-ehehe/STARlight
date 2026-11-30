# Demo script (about 5 minutes)

## Before (10 minutes earlier)

- [ ] Laptop on power; close the screen recorder, other browsers and tabs
- [ ] Terminal 1: `cd backend && source .venv/bin/activate && STARLIGHT_WHISPER_DEVICE=mps uvicorn starlight.api.app:app`
- [ ] Terminal 2: `cd frontend && npm run dev`, open http://localhost:5173 in Chrome
- [ ] **Run one full practice session.** It loads both Whisper models and checks the microphone. Without it the first report also waits for `small.en` to load
- [ ] Keep that finished report open in a second tab, as a fallback for step 3
- [ ] Real job description on the clipboard; backup video open and paused
- [ ] Sound on (questions are read aloud), notifications off

## Script

| Time | Do | Say |
|---|---|---|
| 0:00 | Setup page: paste the job description, Phone screen, 15 minutes, Plan | "STARlight plans an interview from a real posting." |
| 0:40 | Plan page: open "How was this chosen?" | "Rule R2 matched these cues. Rules are in a YAML file, with no language model in the reasoning." |
| 1:10 | Start the interview. Answer for about 30 s **without saying how it ended** (below) | |
| 2:00 | "What was the outcome?" appears and is read aloud | "Backward chaining tried to prove the answer complete, and the first sub-goal it couldn't prove was RESULT-STATED. That is rule R7." Open "What STARlight heard last" for the rule and the time |
| 2:30 | Answer it with a number: "In the end, we won second place out of forty teams." Get the report | |
| 2:50 | While it prepares | "The report re-transcribes with a better model and runs the rules forward: analysis, ratings, feedback." |
| 3:20 | Report: press play, then click a feedback marker and a STAR segment | "Text, audio and feedback share one timeline." |
| 3:50 | Click a rating that isn't Strong | "WHY NOT: these are the issues that kept it from Strong." Open "Why this feedback?" for HOW |
| 4:30 | Download XML, then close with validation | "One blind rater scored one real answer. STARlight matched 2 of 4 ratings, and the differences showed us a gap: no rule about transitions." |

**An answer of about 30 s with no result:** "Last fall I was on a three-person team for a hackathon,
and I was in charge of the data pipeline. We had a day to build a dashboard for campus bus
delays. I wrote a scraper for the transit feed, cleaned the timestamps, and loaded everything
into a small database. I also set up the charts and helped my teammate debug the map view."

Don't end with "it worked" or a number: that would count as a result, and no follow-up
would be asked.

## If something goes wrong

| Problem | Do |
|---|---|
| Chrome asks for the microphone or blocks it | Allow it in the address bar, press Start answering again |
| "The STARlight server did not answer" | Restart terminal 1; the session is stored, reload the page |
| "Send the answer again" appears | Press it; the recording was kept |
| A different follow-up than expected | Say so: open "What STARlight heard last" and explain the rule that fired |
| The report takes long | Show the finished one in the second tab |
| Microphone or sound fails | Play the backup video |

## Backup video

Record the script above once with QuickTime (New Screen Recording, microphone on), without
other programs running. Cut nothing from the waiting times: the latency is part of the demo.
