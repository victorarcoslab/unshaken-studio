"""Testes offline do Rei do SEO: honestidade, limites das plataformas e números por extenso."""
import copy, json
from pathlib import Path
import validate as V

NARR = "Two people lose their jobs on the same day. Who's still okay in ninety days? Same salary. Same rent. Same layoff. One small difference decides everything, and you'll see it in the first thirty days. Days one to thirty. Sam has three months of expenses saved. Rent gets paid, nothing changes. Alex has nothing saved, so rent, groceries and gas all go on a credit card. Every swipe feels small. Days thirty-one to sixty. Alex's card is charging over twenty percent interest, so the balance keeps growing even when Alex stops spending. Sam's weekend tutoring side gig, nothing fancy, about four hundred a month, covers groceries, so the savings last even longer. But the real gap shows up in month three, when the pressure kicks in. Alex is desperate and takes the first job offered, even at lower pay. Sam can wait for the right one, and negotiates. Same layoff, totally different outcome. One was stressed and in debt. The other had options. The difference was three months of savings and one small extra income stream. Follow for part two: how to build those three months, even on a tight budget."
GOOD = json.loads((Path(__file__).parent / "fixtures" / "example_seo.json").read_text())


def run(d, disclaimer="Not financial advice."):
    return V.check(d, approved=NARR + " Both lose their jobs. Only one is okay.", transcript=NARR, disclaimer=disclaimer, past=[], today_others=[])


def test_numbers():
    assert V.spoken_numbers("twenty-seven million and two point six billion") == [27e6, 2.6e9]
    assert V.spoken_numbers("thirty-three hundred, nine ninety-nine, over a thousand") == [3300, 999, 1000]
    assert V.digit_numbers("$27M to $2.6B, $2,200 and 7%") == [27e6, 2.6e9, 2200, 7]


def test_good_passes():
    E, W, _ = run(GOOD)
    assert not E, E


def test_lie_number_rejected():
    d = copy.deepcopy(GOOD); d["youtube"]["title"] = "He Lost $50,000 in 90 Days After a Layoff"
    E, _, _ = run(d)
    assert any("50000" in e for e in E), E


def test_clickbait_rejected():
    d = copy.deepcopy(GOOD); d["tiktok"]["cover_text"] = "Guaranteed to save you"
    assert any("guarantee" in e for e in run(d)[0])
    d = copy.deepcopy(GOOD); d["youtube"]["title"] = "The Secret Banks Use on Laid Off Workers"
    assert any("secret" in e for e in run(d)[0])


def test_fake_evidence_rejected():
    d = copy.deepcopy(GOOD); d["claims"] = [{"claim": "x", "evidence": "Sam became a millionaire in a week"}]
    assert any("evidence not found" in e for e in run(d)[0])


def test_disclaimer_required():
    d = copy.deepcopy(GOOD); d["tiktok"]["caption"] = d["tiktok"]["caption"].replace("Not financial advice.", "")
    assert any("disclaimer" in e for e in run(d)[0])


def test_repetition_rejected():
    past = [{"date": "2026-11-01", "slot": 1, "yt_title": GOOD["youtube"]["title"], "cover_text": "x"}]
    E, _, _ = V.check(GOOD, approved=NARR, transcript=NARR, disclaimer="Not financial advice.", past=past, today_others=[])
    assert any("too similar" in e for e in E)


def test_title_formula_rejected():
    d = copy.deepcopy(GOOD); d["_date"] = "2026-11-27"
    past = [{"date": "2026-11-20", "slot": 2, "yt_title": "Both Got Fired. Only One Was Fine 60 Days Later", "cover_text": "x"}]
    E, _, _ = V.check(d, approved=NARR, transcript=NARR, disclaimer="Not financial advice.", past=past, today_others=[])
    assert any("same formula" in e for e in E), E


if __name__ == "__main__":
    for name, f in list(globals().items()):
        if name.startswith("test_"):
            f(); print("ok", name)
