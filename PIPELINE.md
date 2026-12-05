# Daily pipeline — the studio studio, STOIC CHANNEL: Unshaken Tales (cloud, no questions to the owner)

**Stoic channel only.** Everything here is under `estoico/` in the repository (`/mnt/project-files/estoico/` in the
project). Never read, write or run anything in channel 1 (channel 1, repository root). This channel has its own
data, claims, locks, credentials and schedule. Narration voice: Kokoro `am_fenrir`. Disclaimer: "For education and entertainment only."
Format: a story about one ordinary person and one Stoic principle, never a quote reel. See ESTOICO.md.

Rules for every step: niche = Stoicism for everyday life (channel Unshaken Tales), 100% English, 5 videos/day,
60-90 s each. Only step 6 (Publisher) posts, and only through `publisher.py`. Never contact anyone, never call a paid API that its agent
has not unlocked (`ALLOW_PAID` etc.). Do not ask the owner anything: if a step is blocked, skip
only what is blocked, keep going, and say it in the final report.

All agents live in `/mnt/project-files/estoico/`. `<today>` = today's UTC date (YYYY-MM-DD).

## The 7-day buffer (the owner, 2026-11-27; raised from 3 to 7 days on 2026-11-29): read this first
The next 7 days must always have all 5 videos produced, QA-passed and scheduled on YouTube.
So steps 1 to 6 run for a PUBLISH date `<day>`, not for today: **wherever a step below says `<today>`, use `<day>`**
(every agent takes `--date`; outputs are filed under the publish date).
1. `python buffer.py` prints the window (today .. today+7) with what each date has.
2. `<day>` = `python buffer.py next` (first incomplete date from today+1 to today+7). Run steps 1-6 for it, then ask
   `buffer.py next` again. Stop when it prints nothing, or after 3 dates in one run (~2 h of render per date).
   Steady state: one date per run (today+7). Catching up after a gap: up to 3 dates per run until full. To let
   Video Creator 2 help, do narration (step 3) and filled scene plans (step 4.1-4.2) for every date you will touch BEFORE rendering any (step 4.3).
3. Run once per run, with today's date: step 0, step 0.5 and the trend `collect`. Steps 1-6 skip what their date
   already has (they all resume from their own `status`).
4. Hot trend (at most once per run): if today's briefing shows a strong, time-sensitive trend (top-3 views/hour or
   on both platforms) that no scheduled topic covers, make it an EXTRA 6th video for today+1 (slot 6) and let the
   Publisher schedule it. Scheduled uploads are never deleted or replaced. Never delay the buffer for an extra.

## 0. Setup (each run; the container may be fresh)
```bash
pip install -q pydantic requests httpx numpy pillow anthropic skia-python   # skia = 2D animation engine (default since 2026-11-29)
(apt-get install -y -q libegl1 >/dev/null 2>&1 || (apt-get update -q >/dev/null 2>&1; apt-get install -y -q libegl1 >/dev/null 2>&1))   # skia needs it
# bpy (Blender) is only needed with VIDEO_ENGINE=blender (old style, no longer used)
which ffmpeg || (apt-get update -q >/dev/null 2>&1; apt-get install -y -q ffmpeg >/dev/null 2>&1 || true)
# Video Creator needs ffmpeg built with libx264 + libass (Ubuntu's ffmpeg package has both).
```

## 0.5 Performance Analyst — `analista-de-desempenho/`
`cd analista-de-desempenho && python analyst.py run`; if the status is not `no_data`, follow `ANALYST.md`
(context, write `drafts/<today>-insights.json`, add-insights). Never blocks: if it fails, move on and say so in the report.
Runs before the Trend Hunter so today's topics already use what was learned.

## 0.6 Series Creator — `criador-de-series/`
`cd criador-de-series && python series.py run` (right after the Analyst; see the drawer section and `SERIES.md`). Never blocks.

## 1. Trend Hunter — `cacador-de-tendencias/`
(Usually already done by the hourly drawer run, see the end of this file; then it is simply skipped.)
Follow `TREND_HUNTER.md`: `python trend_hunter.py collect`, then `context`, pick the 5
topics yourself, `save`. If `save` cannot succeed after 3 tries, run `python trend_hunter.py select`.
Skip if `data/handoff/<today>.json` already exists.

## 2. Scriptwriter — `roteirista/`
Follow `SCRIPTWRITER.md` for all 5 slots (it resumes from `cli.py status`).

## 3. Narrator — `narrador/`
If `ELEVENLABS_API_KEY` is set (env or the folder's `.env`): `python narrator.py run`.
Otherwise skip and report "narration waiting for ElevenLabs key".

## 4. Video Creator — `criador-de-videos/`
Only if step 3 produced `narrador/data/audio/<today>/manifest.json`.
1. `python video_creator.py --date <today> --plan-only` writes `data/videos/<today>/slot-N.plan.json`
   (shots already cut on the narration timing, `scene` empty).
2. Write every shot yourself, following the `instructions` field inside each plan file: `scene` (one line, human
   readable) and above all `anim` (what the 2D animation engine draws: env, actors that ACT the words with pose/expr/
   movement, props, ONE explanatory graphic per shot when a number/comparison/step is said, fx, camera). Rules in
   `criador-de-videos/GUIA_DE_ESTILO.md` section 0 (new standard since 2026-11-29, enforced by QA from 2026-12-03):
   striking first shot, every spoken number on screen, characters never just standing, 4+ envs. A pre-filled guess
   is in each shot: rewrite it. You may change `transition_in`; never `index` or count.
3. `python video_creator.py --worker criador-1 --date <today>` renders all slots (uses the plan files; `--slot N` for one).
   Two creators render in parallel: the Video Creator 2 (`CRIADOR_2.md`, its own scheduled task every 6 h) takes free
   slots too. Every render reserves its slot (`claims.py`), so a slot reserved by the other creator, or already ready, is
   skipped. `python claims.py status` shows who has what. Always render through `video_creator.py` (never by hand).
Frames are drawn by the free 2D animation engine `criador-de-videos/anim/` (~2.5 min per video on 4 cores); status `ready`. Output and per-video status: `criador-de-videos/data/videos/<today>/manifest.json`.
If `assets/music/` is empty, run `python assets/gen_music.py` first (own synthesized tracks, no rights issues).

## 4.9 Video Creator improves itself — `criador-de-videos/`
After all of today's videos are rendered (never before, never delaying them): follow `IMPROVE.md` once
(read QA + Analyst feedback, pick ONE improvement, `selftest.py` before and after, revert on failure, log it in
`CHANGELOG.md`). Max ~30 min. If anything goes wrong, restore the backup and move on.

## 5. SEO King — `rei-do-seo/`
Always runs once the Scriptwriter is done (uses the rendered video when it exists, otherwise the script).
Follow `SEO_KING.md` for every slot (it resumes from `python seo_king.py status --date <today>`): `context`, write the JSON draft, `check`, `add`, then `export`.
If the session cannot finish a slot, run `python seo_king.py auto --date <today>` (heuristic, marked needs_review).
Output: `rei-do-seo/data/seo/<today>.json` (title, description, tags, TikTok caption/hashtags/cover per video) for the future posting agent.
Then, if videos were rendered and `criador-de-videos/covers.py` exists: `cd ../criador-de-videos && python covers.py --date <today>` (burns each `tiktok.cover_text` onto `slot-N.cover.jpg`).

## 5.5 Quality Agent — `qualidade/` (the gate: nothing is posted without its "pass")
Always runs after steps 4 and 5. Follow `qualidade/QUALITY.md`: `python qa.py check --date <today>`, look at every
contact sheet and record `qa.py verdict` (visual + SEO + value/originality: YouTube demonetizes repetitive, mass-produced channels), then `python qa.py fix --date <today> --run-auto` and carry
out the work orders it gives (it orders the Video Creator / Narrator / Scriptwriter / SEO King to redo what failed;
max 2 redos per video per day), re-check the redone slots, and finish with `python qa.py status --date <today>`.
Output: `qualidade/data/qa/<today>.json`. Failing videos stay `needs_review` with the reasons; only `pass` goes on.
QA 2 (`qualidade/QA_2.md`, scheduled every 6 h at :46, 03-21 UTC) reviews Video Creator 2's videos right after render, in
parallel, with per-video claims so the two never review the same video; QA 1 here skips slots it holds and runs
`fix` for everything rejected (QA 2 never runs `fix`).

## 5.6 Channel Auditor quick check — `auditor-do-canal/` (monetization)
Right after QA: `cd auditor-do-canal && python auditor.py check --date <day>` (seconds, offline). QA already runs the same
checks inside `qa.py check`, so a BLOCK here means QA has not re-checked that slot yet: re-run step 5.5 for it.
Never blocks the run otherwise. The full audit is weekly (see "Channel Auditor" at the end).

## 5.7 Revisor Geral — `revisor-geral/` (final review of every channel-1 video, both creators)
After QA: follow `revisor-geral/REVISOR.md` for every video `python revisor.py next` gives (most urgent first: what goes
live soonest). It looks at each QA-passed video among the others of the same day and the days around it (repeated titles,
hooks, styles, music, covers) and with a viewer's eye, and gives `revisor.py verdict`. A fail goes back to QA as
`final_review` (re-run `qa.py fix --date <day> --run-auto` for that date afterwards) and, if already scheduled, the
Publisher pulls it. The Publisher waits for its `pass` only for dates after today+1, so the buffer never stalls.
A separate scheduled run (every 6 h at :26, 05/11/17/23 UTC) does the same.

## 6. Publisher — `publicador/`
Always run (it skips by itself whatever is not postable): `cd publicador && python publisher.py run --date <today>`.
It measures earlier posts, picks today's times (learned per platform, US Eastern), uploads to YouTube as private
with automatic publish at the chosen time, and queues TikTok. It never posts a video without the Quality Agent's `pass` (and the Revisor Geral's, for dates after today+1) for that exact file, `needs_review` videos/SEO, files
already posted, or SEO that does not match the video. No credentials for a platform = that platform is skipped
("waiting for authorization"). Copy its output lines into the report. Do not edit `publicador/data/posts.json`.
TikTok is scheduled automatically through Zernio (ZERNIO_API_KEY in publicador/.env; lines "agendado via Zernio").
Only if Zernio is off or fails, TikTok falls back to posting by hand by the user: the
run writes a "TikTok kit" per approved video in `publicador/tiktok-manual/<today>/` (LEIA.md with the times in Brasília,
plus slot-N/<YYYY-MM-DD>-<order>-<HHMM>-<topic>.mp4, legenda.txt, capa.txt). Put the `kit TikTok ...` lines in the report under the heading
"TikTok to post by hand", so the user gets them.
YouTube Studio settings the API cannot set (likes hidden, moderation "Basic"): `python publisher.py studio-pending`
lists the edit pages still to fix. Only if the Claude browser tools on the user's computer are reachable: on each page click
"Show more", uncheck "Show how many viewers like this video", set comment moderation to "Basic", Save, reload to confirm,
then `python publisher.py studio-done <id>`. If the browser is offline, leave them pending (never ask the user).

## Office status (after EVERY step above, and at the end)
`python /mnt/project-files/estoico/escritorio/status.py` — rewrites `escritorio/status.json`, which the isometric office
artifact reads live (who is working on what). Cheap, offline, never fails the run. Do not skip it.

## 7. Report
End with a short report: the 5 topics, the 5 script titles and durations, the 5 SEO titles, the Quality Agent status per slot (pass / rejected + why + who was ordered to redo what), which steps ran,
which were skipped and why, and where today's files are. Include what the Publisher scheduled (platform, slot, New York time) and what it skipped.
Include the Analyst's status and its top 3 lines for each agent.
End with the `python buffer.py` table (days ahead fully scheduled).

## Office Manager — `gerente/` (separate scheduled passes, not part of this run)
At 14:41 and 17:53 UTC the Office Manager (`gerente/GERENTE.md`) checks every step above with
`python gerente/manager.py check`, restarts what stopped (max 2 tries per step per day) and escalates only what needs
the owner's accounts. At 18:11 UTC its report (`gerente/relatorios/<today>.md`) is posted in the project chat.
Do not edit `gerente/data/state/`.

## Extra trend collections
A separate scheduled run every 8 hours (04:58, 12:58, 20:58 UTC) does `cd cacador-de-tendencias && python trend_hunter.py collect`, then
`cd ../publicador && python publisher.py run --date <today> && python publisher.py tick` (publishes videos that passed QA
since the morning, adds their TikTok kits, posts due TikTok items and measures views for the time-slot learning),
so the morning picks see the whole day. Then run `python /mnt/project-files/estoico/escritorio/status.py` (office status).

## The drawer ("gaveta"): Trend Hunter + Scriptwriter never stop (the owner, 2026-11-28)
A separate scheduled run every 6 hours (:12 at 01/07/13/19 UTC; spaced out 2026-11-29 to save usage) keeps topics AND finished scripts ready beyond the 7-day buffer, so
production never runs dry: up to today+10 (`DRAWER_DAYS` in `buffer.py`, 5 topics + 5 scripts per date).
Each hourly run (never ask the owner anything; same rules: 100% English, Stoicism for everyday life, 60-90 s):
1. Setup as step 0 (only `pip install -q pydantic requests httpx numpy` is needed).
2. `cd cacador-de-tendencias && python trend_hunter.py collect` only if no snapshot from the last 3 hours exists
   (saves YouTube API quota).
2.5. Series Creator (`criador-de-series/`, agent 11): `cd criador-de-series && python series.py run`. If it prints
   `BRIEF NEEDED`, follow `criador-de-series/SERIES.md` (write the Part N brief, `add-brief`, `place`). It turns videos that
   performed well into a series by putting the next part's topic into a drawer date (today+8..+10, never the 7-day buffer),
   so the Scriptwriter below writes it; `cli.py context` shows a `<series_sequel>` block for those slots. Never blocks the run.
3. `<d>` = `python buffer.py drawer-next` (first date from today+1 to today+10 missing topics or scripts).
   Empty = drawer full: go to step 6.
4. For `<d>`: Trend Hunter (step 1, with `--date <d>`) if `data/handoff/<d>.json` is missing, then the Scriptwriter
   (step 2, `SCRIPTWRITER.md`, `--date <d>`, resumes from `cli.py status`). Drawer topics are 4-10 days out:
   lean evergreen (everyday situations, one Stoic principle each, timeless stories), seasonal/calendar hooks only when they still fit
   on `<d>`; never tie a title to "today" or to news that will be stale. Anti-repetition rules apply as always
   (the checker compares against every script already in the drawer too).
   No duplicate or very similar topics, ever (the owner, 2026-11-28): `cacador-de-tendencias/topic_dedup.py` compares
   every new topic with ALL topics, scripts and posts of every other date (no time window); `trend_hunter.py save`
   and `roteirista/cli.py check/add` reject near-duplicates. `topic_dedup.py similar "<idea>"` before choosing;
   the session still judges meaning (same lesson in other words = duplicate).
5. Then ask `drawer-next` again and do at most ONE more date in the same run (max ~50 min per run).
6. Always: Scriptwriter step 0 (rewrite orders from Quality in `qualidade/data/feedback/scriptwriter.jsonl`),
   then `python escritorio/status.py`. Stay silent unless something failed twice in a row.
Only these two agents work ahead. Narration, video, SEO, QA and publishing still follow the 7-day buffer and simply
find the drawer's topics/scripts already done (they skip what exists). `python buffer.py drawer` shows the drawer.

## Channel Auditor — `auditor-do-canal/` (agent 12, monetization; weekly, separate scheduled run)
Mondays 09:23 UTC a scheduled run follows `auditor-do-canal/AUDITOR.md`: `python auditor.py run` (YouTube progress toward
YPP 500/1k subs + 3M/10M Shorts views in 90 days, TikTok Creator Rewards 10k followers + 100k views/30 days, every
upcoming video against the platforms' monetization rules, channel-wide repetition = YouTube's "inauthentic content"
rule). Problems become work orders that each agent reads in its own context (`auditor.py brief --for <agent>`) and
closes with `auditor.py close ID`. The daily report carries `auditor.py summary`. Never asks the owner anything; the only
escalation is "requirements reached: apply in Studio / TikTok" (needs his account).

## Retention method for the whole team (Victor, 2026-12-05)
Source: Mario Joos's retention checklist, sent by Victor. One file, `retencao.py`, holds it for every agent:
- Scriptwriter (Shorts and long): three levels (mechanical, experiential, narrative), emotion that moves, visual
  variety, wide appeal, hedonic + eudaimonic enjoyment, peak-end rule. `roteirista/validate.py` rejects two beats
  that say the same thing, the same emotion three beats in a row, fewer than three emotions, and two neighbouring
  beats with the same picture.
- Quality and Revisor Geral: the same list is judged inside "value" (implied repetition, non-progressive beat,
  random moments, off-topic reference, flat emotion, weak ending).
- Long video (`longo/longo.py`): the outline and the beats get the rules, and a retention editor pass rewrites
  repeated, static or off-topic lines before the math check.
It never overrides the standing rules (length, never similar topics, end on the payoff, style rotation every 3 days).
