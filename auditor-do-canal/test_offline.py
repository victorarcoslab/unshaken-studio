"""Offline tests for the Channel Auditor (no network, no real data touched). Run: python test_offline.py"""
import auditor as AU
import policy as P


class FakeVideo:
    def __init__(self, title="How a 1% Fee Eats $100K", desc="Line.\n\nNot financial advice.\n\n#investing #shorts",
                 caption="Fees add up.\nNot financial advice.", hook="Rosa pays a fee she never sees.", dur=68.0,
                 voice="She learns the math.", cover="The 1% fee"):
        self.day, self.slot = "2099-01-01", 1
        self.script = {"title": title, "hook": hook, "beats": [{"voiceover": voice}], "takeaway": "check fees",
                       "est_duration_sec": dur}
        self.seo = {"youtube": {"title": title, "description": desc, "tags": ["investing"]},
                    "tiktok": {"caption": caption, "cover_text": cover}}
        self.vitem = None
        self.narr = {"duration_sec": dur}
        self.exists = True

    voiceover = AU.Video.voiceover
    hook = AU.Video.hook
    duration = AU.Video.duration


def run(**kw):
    orig = AU.Video
    AU.Video = lambda d, s: FakeVideo(**kw)  # noqa: E731
    try:
        return AU.video_findings("2099-01-01", 1)
    finally:
        AU.Video = orig


def rules(fs, sev=None):
    return {f["rule"] for f in fs if sev is None or f["severity"] == sev}


def test_clean_video_passes():
    assert not rules(run(), "block"), run()


def test_short_video_blocks():
    assert any("60 s" in r for r in rules(run(dur=59.5), "block"))
    assert any("margem" in r for r in rules(run(dur=61.5), "warn"))


def test_disclaimer_required():
    assert any("YouTube" in r for r in rules(run(desc="No disclaimer #shorts"), "block"))
    assert any("TikTok" in r for r in rules(run(caption="Nothing here"), "block"))


def test_ad_unfriendly_title_blocks_but_safe_phrase_ok():
    assert any("violence" in r for r in rules(run(title="He Killed His Savings With One Bet"), "block"))
    assert not any("violence" in r for r in rules(run(title="She Is Killing It With a $5 Side Hustle")))


def test_sure_money_blocks_but_debunk_warns():
    assert "sem promessa de dinheiro garantido" in rules(run(title="Guaranteed Returns With This Trick"), "block")
    fs = run(title="Free Money Apps Aren't Free", voice="Free money apps aren't free.")
    assert "sem promessa de dinheiro garantido" in rules(fs, "warn") and not rules(fs, "block")


def test_hashtags_and_caps():
    many = "Not financial advice. " + " ".join(f"#t{i}" for i in range(16))
    assert "hashtags ≤ 15 (YouTube)" in rules(run(desc=many), "block")
    assert "título sem CAIXA ALTA" in rules(run(title="THIS FEE IS STEALING YOUR MONEY"), "block")


def test_qa_shape():
    orig = AU.Video
    AU.Video = lambda d, s: FakeVideo(dur=55)  # noqa: E731
    try:
        r = AU.qa_results("2099-01-01", 1)
    finally:
        AU.Video = orig
    assert r and r[0]["severity"] == "fail" and r[0]["fix"] == "script" and r[0]["agent"] == "scriptwriter"


def test_eta_and_shares():
    assert AU.eta(100, 50, 1) == "atingido" and "dias" in AU.eta(0, 100, 10)
    k, sh, n = AU.shares(["a", "a", "b", None])
    assert k == "a" and abs(sh - 2 / 3) < 1e-9 and n == 3
    assert AU.title_shape("Why Your $500 Haul Costs $7,000") == "why your N"


def test_thresholds_sane():
    assert P.YPP["ads"]["subs"] == 1000 and P.YPP["ads"]["shorts_views_90d"] == 10_000_000
    assert P.TIKTOK_REWARDS["followers"] == 10_000 and P.MIN_SEC_TIKTOK > 60


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
