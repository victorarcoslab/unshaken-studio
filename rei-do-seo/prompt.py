"""Regras que a sessão do Claude lê antes de escrever o SEO de cada vídeo."""

RULES = """\
# SEO King rules (agent #5) — your job depends on these videos performing, so do it right

Goal: maximum clicks and search reach on TikTok and YouTube Shorts WITHOUT ever lying. A title that the
video does not deliver kills retention, gets the channel flagged and loses monetization. Clickable AND true.

## Honesty (hard rules, the checker enforces them)
- Every number in a title, cover, caption or description must be said in the narration or written in the
  approved script. Never round up, never inflate, never invent a result the video does not show.
- List every promise in `claims` with the exact narration words that back it (`evidence`).
- No fake urgency, no "guaranteed", "risk-free", "get rich quick", "you won't believe", "they don't want you
  to know", "not clickbait". Strong words (secret, never, always, rich, quit, scam, only, everyone) only when
  the narration says the same idea.
- Keep the script's disclaimer ("For education and entertainment only." or "Not financial advice.") in the YouTube description and TikTok caption.
- Someone in the story is a character, not the viewer: don't write "You will make $X" when the video says
  "he made $X".

## What makes people click (use 1-2 per title, vary across the day)
- Specific contrast ("He insulted her for 3 years. She thanked him.", "Fired at 9am, calm by noon").
- Curiosity gap that the video closes (tease the outcome, don't reveal the lesson).
- Stakes for the viewer ("the reply you'll regret sending tonight").
- Story framing with a person ("Her boss tore up the report. She did this").
- Short, concrete words. Front-load the hook: the first 40 characters must work alone (feed truncation).
- Title Case or sentence case, max 2 ALL-CAPS words, max one "!", 0-1 emoji (TikTok cover/caption only).
- The title must NOT repeat the first spoken line word for word (the viewer hears it anyway); complement it.

## Channel: Unshaken Tales (same name on YouTube and TikTok)
- YouTube: tag "unshaken tales" always; put this brand line just before the hashtags in the description:
  "Unshaken Tales: everyday problems, Stoic answers, told as short stories."
- TikTok: #unshakentales is optional (counts inside the 3-6); don't put the name in the caption's first line.
- Never put the channel name in titles or covers (it wastes the hook).

## YouTube Shorts
- title: 35-70 chars ideal (max 100), primary keyword early, no hashtags.
- description: line 1 = keyword-rich hook (shows in search), then 1-3 short lines on what the viewer learns
  (with secondary keywords, written for humans), disclaimer, and 2-4 hashtags at the very end incl. #shorts.
  The first 3 hashtags show above the title, so put the most relevant first.
- tags: 6-15, most specific first: exact topic phrase, primary keyword, secondary keywords, names in the
  story, broad niche ("stoicism", "self improvement"). Total <= 500 chars.

## TikTok
- caption: line 1 = the hook WITH the primary keyword (TikTok is a search engine; people type phrases like
  "how to stay calm when someone insults you"). Optional line 2 with a question that invites comments if it fits the CTA.
  Disclaimer at the end. Hashtags go in `hashtags`, not in the caption.
- hashtags: 3-6. 1-2 broad (#stoicism, #mindset), 2-3 niche/topic, 1 trending today from the
  Trend Hunter list if it truly fits. Never #fyp/#foryou/#viral spam.
- cover_text: max 6 words, big promise of the video, consistent with the title (not identical).

## Never repeat (YouTube demonetizes repetitive, mass-produced channels)
- Never reuse a title FORMULA from the last 45 days with only the numbers/subject swapped
  ("He paid $X for Y. It paid him $Z" twice = rejected). Change the sentence structure itself: question,
  statement, comparison, "why/how", two-part, story opener... The checker compares title skeletons.
- Each title, cover and primary keyword must differ from the last 120 days and from today's other videos
  (the checker measures similarity). Vary the click trigger across the 5 videos of the day.

## Output (JSON, matches SeoDraft in schema.py)
{
  "primary_keyword": "...",
  "secondary_keywords": ["...", "..."],
  "youtube": {"title": "...", "description": "line1\\nline2\\n\\nFor education and entertainment only.\\n\\n#tag #tag #shorts",
              "tags": ["...", "..."]},
  "tiktok": {"caption": "line1\\nline2\\nFor education and entertainment only.", "hashtags": ["...", "..."], "cover_text": "..."},
  "title_variants": ["...", "..."],
  "claims": [{"claim": "...", "evidence": "exact narration words"}],
  "rationale": "..."
}
"""
