# traco: still illustrations with stickmen

One still per beat, drawn by code (skia) on CPU. No image service, no GPU, no daily limit.
About 0.25 s per still on a 4-core machine. The same character is pixel-identical in every still and video.

## Install

    pip install skia-python          # plus: sudo apt-get install -y libegl1   (GitHub Actions ubuntu)

## Use

```python
from traco import render_beat, render_still
from traco.auto import looks_from_cast, direct, beat_from_text

cast = looks_from_cast(script["characters"])            # [{"name", "look"}] -> fixed looks (no LLM, deterministic)
plan = direct(beats, script["characters"], ask_json)    # beats [{"say","scene","label"}] -> drawable beats
                                                        # ask_json(system, user) = Gemini; None -> keyword rules only
render_beat(plan[0], "out/000", cast)                   # out/000_v.jpg 1080x1920 + out/000_h.jpg 1920x1080
render_still(plan[0], "out/000.jpg", 1920, 1080, cast)  # one explicit size (any size: 1.25x for zoom room)
```

Long-video pipeline: `traco/motor_traco.py` implements the `longo/visual.py` contract (`NAME="traco"`,
`DRAWS_LABELS=True`, `prepare`, `render_still`, `render_thumb`).

CLI: `python -m traco demo out/` (one still of every scene) · `python -m traco render beats.json out/`
· `python -m traco selftest`.

## Beat

```json
{"scene": "cafe", "time": "day", "framing": "medium", "focus": "Imani",
 "actors": [{"name": "Imani", "pose": "show", "expr": "proud", "item": "card", "x": -0.5, "facing": "right"},
            {"name": "Mr. Pilar", "pose": "hold", "expr": "happy", "item": "cup"}],
 "props": [{"type": "money_pile", "x": 0.7}],
 "label": {"text": "$450,000", "style": "money"},
 "fx": ["sparkle"]}
```

Everything is optional; unknown values fall back to safe defaults, so a beat always renders.

- scene: living_room, kitchen, office, home_office, meeting_room, bank, street, market, store, bakery, cafe, restaurant,
  warehouse, bedroom, park, car_dealer, classroom, hospital, studio (street and market with time night = city at night)
- time: day, sunset, night
- framing: wide (full bodies), medium (waist up, soft background), close (one face)
- pose: stand, open, wave, point, point_up, think, shrug, hips, cheer, facepalm, slump, walk, run, sit, type, hold,
  show, carry, phone, crossed, beg, celebrate, stop, pockets
- expr: happy, joy, neutral, sad, cry, angry, annoyed, shocked, worried, smug, thinking, confused, proud, tired,
  scared, determined
- item (in the hand): cash, coin, phone, bag, briefcase, paper (invoice, bill, contract), card, wallet (empty), cup, box, key, laptop, piggy, chart_up, chart_down
- props (in the scene): car, house, money_pile, piggy_bank, safe, chart_up, chart_down, calendar, cash_register,
  atm, cart, chair, table, tv, boxes
  (`x` -1..1, `scale`, `front: true` to stand in front of the characters)
- label: text up to 28 characters; style money (green), alert (red), yellow, plain, blue. Drawn at the top, away from
  the caption area; heads are moved out of its way.
- fx: question, exclaim, idea, hearts, zzz, storm, sparkle, arrow_up, arrow_down, money_rain, shine

- anchor: left or right puts the focus character on that side (covers: `render_thumb` uses right, lower left free)

## Characters

`looks_from_cast` reads the name and the one-line look of the script. Recognised words: long hair, ponytail, bun, bob,
curly, bald, spiky, short hair, "<color> hair", mustache, beard, glasses, tie, bow tie, scarf, necklace, stethoscope,
cap, beanie, hard hat, crown, kid/child, old/gray. Anything not stated comes from a hash of the name, so the same
name always gives the same character. A look can also be written by hand:

```json
{"hair": "strands", "hair_color": [46, 38, 34], "face": ["mustache"], "neck": "tie", "neck_color": [214, 64, 60],
 "hat": "cap", "hat_color": [60, 120, 214], "lashes": false, "scale": 1.0}
```

## Composition rules already built in

- Feet always on the ground line with a contact shadow; nobody floats or overlaps by default (1, 2 or 3 actors).
- Characters keep black thick outlines; sets use softer coloured outlines and go slightly out of focus in medium and
  close shots, so the characters read first.
- Vertical and horizontal come from the same beat: the camera reframes, the drawing is the same.
- Captions: vertical stills leave 60 to 80% of the height free of faces and labels; horizontal stills leave the bottom 20%.
