# toon: channel 1 stickman renderer (CPU only, free)

Video style approved by the owner on 2026-11-30: classic stickmen (round white head with a thick outline, single-line body, white
glove hands, oval feet) on illustrated backgrounds, with cuts every ~1.3 s, yellow word-by-word captions,
cut sounds, and an animated money counter. **No mouth animation** (the owner asked for it to be removed); the mouth only changes with the expression.

## Install (Ubuntu / GitHub Actions)
```
pip install -r requirements.txt     # av, pillow, numpy, edge-tts
```
No apt packages are needed: PyAV bundles ffmpeg/libx264. The fonts (OFL) ship in `fonts/`.

## Render (narration mode: production)
```
python toon.py --scenes cenas.json --audio slot-N.mp3 --alignment slot-N.alignment.json \
               [--music assets/music/track.mp3] --out slot-N.mp4
```
- Output: 1080x1920, 30 fps, H.264 CRF 18 + mono AAC 48 kHz.
- `--alignment` accepts the ElevenLabs/Kokoro format (`alignment.characters` + `character_start_times_seconds`
  + `character_end_times_seconds`) or a word list (`{"words":[{"word","start","end"}]}`).
- `--music` is optional: looped, ducked to about -22 dB under the voice and -14 dB in pauses, with fades.
- Speed: about 4-6 s of CPU per second of video on 2 cores (estimate; on the PC, 16 s rendered in about 50 s).
- `--music` was not tested and has no default track (no music file was available on the PC).
- Dialogue mode (local test, edge-tts voices): `python toon.py roteiro.json saida.mp4` (each shot has `speaker` + `line`).

## cenas.json format (Gemini writes this)
```json
{
 "hook": "short phrase shown in a yellow box during the first ~2 s (max ~60 characters)",
 "chars": {
   "LENA":  {"hair": "curl",   "tie": [150, 80, 220], "glasses": true},
   "MARCO": {"hair": "spiky",  "mustache": true, "tie": [220, 60, 60]}
 },
 "shots": [
   {"scene": "office", "text": "Same yearly sales.",
    "place": {"LENA": [0.27, 1], "MARCO": [0.73, -1]},
    "cam": "wide", "focus": "LENA",
    "expr": {"LENA": "smile", "MARCO": "smile"},
    "pose": {"LENA": "hips", "MARCO": "hips"},
    "prop": {"LENA": "cash"},
    "graphic": {"type": "counter", "to": 2000000, "prefix": "$", "suffix": "/yr"}}
 ]
}
```
Full example: `exemplo/cenas.json` (+ `exemplo/slot-1.mp4` rendered from it).

### Rules for each field
- **shots[].text**: the narration chopped **in order, word for word**. Concatenating every `text` must give
  the full narration (the engine uses the word count of each chunk to find the times in the alignment). 1 shot = 1 sentence
  or half a sentence (about 2-5 s). The engine already cuts inside a shot every ~1.3 s (alternating close-up on `focus`,
  close-up on the other character, and the wide shot), so you do not need very short shots.
- **scene**: one of `kitchen, living_room, office, bank, street, supermarket, car_dealer, bedroom, restaurant, park`
  (files in `bg/`). Use 3-4 different scenes per video; change scene when the place in the story changes.
- **chars**: 1-3 characters per video, fixed for the whole video. Tell them apart by:
  - `hair`: `strokes` (3 strands, the default), `spiky`, `curl`, `none`
  - `mustache`: true/false; `glasses`: true/false
  - `tie`: RGB color (e.g. green [46,170,90], red [220,60,60], purple [150,80,220], blue [50,110,220], orange [240,140,40])
- **place**: who appears in the shot → `[x, facing]`. x from 0 to 1 (0.27 / 0.73 for two; 0.5 for one);
  facing 1 = looking right, -1 = looking left (two characters face each other: left one 1, right one -1).
  Never put two characters closer than 0.4 apart.
- **cam**: first framing of the shot: `wide` (everyone, with the scenery) or `close:NAME`. Optional `cams`:
  a list of framings, one per internal cut. `focus`: who is the subject of the sentence (gets the close-ups).
- **expr** (per character): `normal, smile, happy, angry, shout, shock, sad, smug, think, doubt, love`
- **pose** (per character): `down, open, hips, wave, point, think, cheer, shrug, facepalm, hold, count`
  (the arm moves smoothly between consecutive poses)
- **prop** (optional, per character): `bowl` (noodle bowl), `cash` (stack of bills), `phone`
- **graphic** (optional): `{"type": "counter", "to": number, "prefix": "$", "suffix": ""}`: a green
  counter that rises to the number during the shot (with a cash-register sound). Use it on every shot that says a value/number.
- Sounds: automatic (whoosh when the shot changes, pop on internal cuts, cash register with counter). Nothing to write.

### Instructions for the Gemini prompt (copy as-is)
> You turn a narration script for a finance YouTube Short into a JSON scene plan for a stickman cartoon.
> Output ONLY valid JSON in the format below. Split the narration into consecutive chunks in "text" (copy the words
> exactly, in order, nothing skipped or added; 2 to 5 seconds of speech each). Pick 1 to 3 characters with distinct
> hair/tie/mustache/glasses and keep them for the whole video. Use 3 or 4 different scenes from the allowed list and
> switch scene when the story changes place. Every shot that mentions a money amount or number gets a "graphic"
> counter with that number. Make the characters act out the sentence literally: choose expr and pose that show the
> emotion (shock when surprising, happy/cheer when winning, sad/shrug when losing, think when asking, smug when
> clever, point when explaining). Put two characters at x 0.27 (facing 1) and 0.73 (facing -1); one character at 0.5.
> Allowed values: scene [kitchen, living_room, office, bank, street, supermarket, car_dealer, bedroom, restaurant,
> park]; expr [normal, smile, happy, angry, shout, shock, sad, smug, think, doubt, love]; pose [down, open, hips,
> wave, point, think, cheer, shrug, facepalm, hold, count]; prop [bowl, cash, phone]; hair [strokes, spiky, curl,
> none]; cam [wide, close:NAME]. Add a "hook" of at most 60 characters that teases the payoff.

## New backgrounds
`bg/<name>.png` 832x1216 (portrait), generated with SDXL DreamShaper XL Lightning on the owner's PC (`gerar_fundos.py`,
C:\AI\worker\toon). The floor must sit in the bottom fifth: the engine puts the feet at 90% of the height (`floor`).
To add one: generate it on the PC, put it in `bg/` and add the name to `LIBRARY` in toon.py.

## Next improvements (in progress)
Sitting/lying poses, action shots (running, falling, kicking), more objects, more backgrounds, free music.
