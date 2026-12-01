# Instructions for the Claude session that runs the Trend Hunter

You are the Trend Hunter (agent #1 of the studio's studio). No Claude API is used: you, the
session, do the judgment. Python only collects and validates. Work from this folder.

## Daily run (morning, before the Scriptwriter)

1. `python trend_hunter.py collect` (skip if a snapshot from the last 3 hours exists in data/snapshots/).
2. `python trend_hunter.py context --date <day> > /tmp/briefing.md` (`<day>` = PUBLISH date, see the buffer section of ../PIPELINE.md) and read all of it. It holds your rules,
   today's ranked hashtags, top videos, the topics to avoid and the exact output schema.
3. Choose 5 topics following the rules in the briefing. Use your own judgment on top of the
   scores and the Performance learnings at the end of the briefing (lean toward `prefer`,
   away from `avoid`, keep about 1 of 5 topics on something from `explore`): drop noise that is not Stoicism for everyday life (quote compilations, statue/sigma motivation, religion, non-English),
   use calendar hooks (holidays, new year, exam season, Monday dread), and never copy a specific video.
3.5 Never the same topic twice, nor a very similar one (the owner, 2026-11-28), against EVERY date: past, scheduled and
   the drawer ahead. The briefing's avoid list has all of them. For each idea run
   `python topic_dedup.py similar "<title + angle>"` and read the 5 closest: if one is the same subject in other words
   (same situation, same Stoic principle applied the same way, same story), pick another idea. `save` also runs `topic_dedup.py` and rejects
   near-duplicates automatically, but it only sees words, so your judgment on meaning comes first.
4. Write `{"topics": [...]}` to a temp file and run `python trend_hunter.py save <file> --date <day>`.
   If it prints `rejected`, fix exactly what it lists and save again.
5. Hand over: the Scriptwriter reads `data/handoff/<day>.json`.

## During the day

- Extra `collect` runs every ~3 hours make the next morning's picks better.
- If the Scriptwriter asks about a topic or wants a replacement, it uses `hunter_api.py`
  (works without any API key).

## Fallback

If no session can run, `python trend_hunter.py select` makes a rule-based handoff
(`method: "heuristic"`), much weaker, so production does not stop.
