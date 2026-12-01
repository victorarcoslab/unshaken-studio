"""Channel Auditor (agent #11) — the monetization rulebook.

Everything the auditor checks lives here, with where it comes from. Platform rules change: the weekly audit
prints `RULES_VERIFIED` and the session re-reads the official pages once a month (AUDITOR.md step 4) and
updates this file when something changed.
"""
from __future__ import annotations

RULES_VERIFIED = "2026-11-28"   # last time a session checked the numbers below against the official pages

# ----------------------------------------------------------------------------- monetization thresholds
YPP = {
    # YouTube Partner Program. Lower tier = fan funding (memberships, Super Thanks, Shopping), no ad revenue.
    "fan_funding": {"subs": 500, "public_uploads_90d": 3, "shorts_views_90d": 3_000_000, "watch_hours_365d": 3_000},
    # Full tier = ad revenue share, including the Shorts feed revenue pool.
    "ads": {"subs": 1_000, "shorts_views_90d": 10_000_000, "watch_hours_365d": 4_000},
    "also_needed": ["2-Step Verification on the Google account", "an AdSense account linked in Studio",
                    "no active Community Guidelines strikes", "living in a YPP country (Brazil is one)"],
    "sources": ["https://support.google.com/youtube/answer/72851",
                "https://support.google.com/youtube/answer/1311392"],
}
TIKTOK_REWARDS = {
    # TikTok Creator Rewards Program (paid per qualified For You view, only videos longer than 1 minute).
    "followers": 10_000, "views_30d": 100_000, "min_video_sec": 60, "age": 18,
    "countries_note": "the TikTok account's region must be an eligible country (US, UK, DE, JP, KR, FR, BR...)",
    "sources": ["https://www.tiktok.com/creator-academy/en/article/creator-rewards-program"],
}

# ----------------------------------------------------------------------------- per-video limits
MIN_SEC_TIKTOK = 60.1        # "longer than 1 minute": under this = not paid (block). 60.1-63 s = warning
SAFE_SEC = 63.0              # below this = warning (aim 65 s+; the Narrator now slows down under 61 s)
MAX_SEC = 179.0              # YouTube Shorts limit is 3 min; our own rule is 60-90 s
YT_TITLE_MAX = 100
YT_TAGS_CHARS_MAX = 500
YT_HASHTAGS_IGNORED_OVER = 15  # more than 15 hashtags -> YouTube ignores ALL of them (metadata policy)
YT_HASHTAGS_GOOD = 5
DISCLAIMERS = ["not financial advice", "not investment advice", "for education", "educational purposes"]

# Advertiser-friendly guidelines: words that get limited ads (yellow icon) when they are in the title,
# thumbnail/cover or the first seconds. In the body of a story they are only a warning.
AD_UNFRIENDLY = {
    "profanity": ["fuck", "fucking", "shit", "bitch", "bastard", "asshole", "damn", "wtf", "f\\*ck", "sh\\*t"],
    "violence": ["kill", "killed", "killing", "murder", "murdered", "shooting", "gun", "guns", "massacre",
                 "stabbed", "bloody", "dead body", "terrorist", "bomb"],
    "self_harm": ["suicide", "suicidal", "self-harm", "kill himself", "kill herself", "kill myself"],
    "drugs": ["cocaine", "heroin", "meth", "weed", "drug dealer", "fentanyl", "overdose"],
    "adult": ["sex", "sexy", "porn", "onlyfans", "nude", "stripper", "escort"],
    "tragedy": ["war in", "genocide", "pandemic", "covid"],
}
# phrases that make a sensitive word harmless ("killing it" = doing great)
AD_SAFE_PHRASES = ["killing it", "kill it", "killer app", "killer deal", "dead money", "deadline", "bombed the interview"]

# YouTube "Scams, deceptive practices" + Google Ads financial rules + Shorts YMYL: promises of sure money.
SCAMMY = ["guaranteed return", "guaranteed returns", "guaranteed profit", "guaranteed income", "risk-free",
          "risk free", "get rich quick", "double your money", "free money", "can't lose", "cannot lose",
          "100% profit", "secret banks don't want", "banks hate", "make money fast", "easy money",
          "quit your job tomorrow", "passive income guaranteed", "overnight millionaire", "infinite money",
          "money glitch", "cash glitch", "dm me to invest", "link in bio to invest"]
# words that turn a phrase into a debunk ("free money apps aren't free") -> only a warning
NEGATIONS = ["not", "isn't", "aren't", "isnt", "arent", "no", "never", "myth", "scam", "trap", "lie", "fake", "don't",
             "doesn't", "won't", "nothing", "there's no", "beware"]
# limited-ads topics: fine to explain, never to promote
PROMO_RISK = ["buy this coin", "buy this stock now", "sports betting", "bet on", "casino bonus", "forex signals",
              "trading signals", "copy my trades", "crypto giveaway", "airdrop"]
CLICKBAIT_CAPS_RATIO = 0.5   # > half of the title's letters in CAPS = shouting, limited ads + "misleading" risk

# ----------------------------------------------------------------------------- channel-level (inauthentic content)
# YouTube renamed "repetitious content" to "inauthentic content" (July 2025): mass-produced, template content where
# videos differ only slightly is NOT monetizable, even with original scripts. These are the channel-wide limits.
WINDOW_DAYS = 30                 # look at the last 30 days of posts + the scheduled buffer
MAX_SHARE_HOOK = 0.35            # one hook type in more than 35% of videos = template
MAX_SHARE_STRUCTURE = 0.35
MAX_SHARE_TITLE_SHAPE = 0.25     # e.g. "Why X Costs $Y" repeated
MAX_SHARE_MUSIC = 0.40           # one music bed in more than 40% of videos
MAX_SHARE_VISUAL = 0.40          # one visual variant in more than 40% of videos
MAX_SHARE_OPENING = 0.15         # same first 3 words of the narration
MIN_VIDEOS_FOR_SHARE = 8         # shares are only judged with 8+ videos in the window

# Who fixes what (names match the QA work-order agents)
AGENTS = {
    "scriptwriter": "Roteirista", "seo": "Rei do SEO", "video_creator": "Criador de Vídeos",
    "narrator": "Narrador", "publisher": "Publicador", "trend_hunter": "Caçador de Tendências",
    "quality": "Qualidade", "owner": "the owner (conta)",
}

# Standing rules each agent gets in its context (brief --for <agent>), always on.
STANDING = {
    "scriptwriter": [
        "TikTok pays only for videos LONGER than 60 s: write for 65-80 s; the Kokoro voice runs ~3 words/s, so 195+ words.",
        "No words from the ad-unfriendly list in the hook or title (violence, drugs, sex, profanity, suicide, tragedy).",
        "Never promise cures or miracles ('cure anxiety', 'never feel pain again'); never invent or misattribute a quote; never a quote-list video.",
        "Explain risky topics (crypto, gambling, trading), never promote them; no 'buy this coin/stock now'.",
        "Inauthentic-content rule: each video must be clearly different (story, cast, structure, takeaway); "
        "no recurring template opening line.",
        "Real people: only facts that are public and checkable; never invent quotes or numbers about them.",
    ],
    "seo": [
        "'For education and entertainment only.' in every YouTube description and TikTok caption.",
        "At most 5 hashtags in a YouTube description (over 15 = YouTube ignores all of them).",
        "Titles/covers: no ALL CAPS shouting, no ad-unfriendly words, no promise the video does not keep.",
        "Never 'guaranteed', 'risk-free', 'free money', 'money glitch' in title, cover, description or caption.",
    ],
    "video_creator": [
        "Rotate music beds and visual variants: none in more than 40% of the last 30 days of videos.",
        "Only our own music (assets/music from gen_music.py) and OFL fonts; never download images, clips or songs.",
        "Keep the stylized, clearly unreal 3D look (that is why YouTube's synthetic-media flag stays off). "
        "If a video ever shows a realistic real person or place, tell the Publisher to set the flag.",
        "Never trim a render below 61 s (TikTok Creator Rewards minimum).",
    ],
    "narrator": ["Never let a narration end under 61 s (config MIN_SEC=61, slows down to reach 63 s)."],
    "publisher": [
        "TikTok: always turn on the 'AI-generated content' label (kit LEIA.md tells the owner).",
        "YouTube: madeForKids false, category Education, synthetic-media flag only for realistic content.",
        "Keep at least 60 min between two posts on the same platform.",
    ],
    "trend_hunter": [
        "Avoid topics that only work with ad-unfriendly angles (crime, death, tragedy, drugs, adult).",
        "Spread topics across work, love, family, friendship, money, health and self (no single life area >35%) and across Stoic principles (no single principle >25%).",
    ],
    "quality": ["The auditor's 'monetização' checks are part of every QA check (qualidade/checks.py)."],
}
