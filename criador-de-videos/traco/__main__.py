"""python -m traco demo OUT | render BEATS.json OUT | selftest"""
import json
import os
import sys
import time

from . import SIZES, cenas, objetos, render, render_beat
from .boneco import EXPR, POSES


def demo(out):
    names = ["Marco", "Lena", "Dave"]
    poses, exprs = list(POSES), list(EXPR)
    for i, sc in enumerate(sorted(cenas.SCENES)):
        beat = {"scene": sc, "time": ["day", "sunset", "night"][i % 3], "framing": ["wide", "medium"][i % 2],
                "actors": [{"name": names[i % 3], "pose": poses[(i * 3) % len(poses)], "expr": exprs[i % len(exprs)]},
                           {"name": names[(i + 1) % 3], "pose": poses[(i * 5 + 1) % len(poses)],
                            "expr": exprs[(i * 3 + 2) % len(exprs)]}]}
        print(render_beat(beat, os.path.join(out, sc)))


def selftest():
    """Every scene x time, every pose, expression, item, prop and fx renders in both formats."""
    t, n = time.time(), 0
    poses, exprs, items, props = list(POSES), list(EXPR), list(objetos.ITEMS), list(objetos.PROPS)
    from . import FX
    fxs = list(FX)
    scenes = sorted(cenas.SCENES)
    for i in range(max(len(poses), len(scenes) * 3)):
        beat = {"scene": scenes[i % len(scenes)], "time": ["day", "sunset", "night"][(i // len(scenes)) % 3],
                "framing": ["wide", "medium", "close"][i % 3],
                "actors": [{"name": "A%d" % (i % 7), "pose": poses[i % len(poses)], "expr": exprs[i % len(exprs)],
                            "item": items[i % len(items)]},
                           {"name": "B%d" % (i % 5), "pose": poses[(i + 7) % len(poses)]}][: 1 + i % 2],
                "props": [{"type": props[i % len(props)]}], "fx": [fxs[i % len(fxs)]],
                "label": "$%d,000" % i if i % 2 else None}
        for _, W, H in SIZES:
            img = render(beat, W // 2, H // 2)
            assert img.width() == W // 2 and img.height() == H // 2
            n += 1
    render({}, 320, 180)
    render({"scene": "nope", "actors": [{"pose": "nope", "expr": "nope", "item": "nope"}], "props": ["nope"],
            "fx": ["nope"], "label": {"text": ""}}, 320, 180)
    print("selftest ok: %d stills in %.1fs" % (n, time.time() - t))


def main(argv):
    cmd = argv[1] if len(argv) > 1 else "selftest"
    if cmd == "demo":
        demo(argv[2] if len(argv) > 2 else "traco_demo")
    elif cmd == "render":
        data = json.load(open(argv[2]))
        beats = data["beats"] if isinstance(data, dict) else data
        cast = data.get("characters") if isinstance(data, dict) else None
        out = argv[3] if len(argv) > 3 else "traco_out"
        t = time.time()
        for i, b in enumerate(beats):
            render_beat(b, os.path.join(out, "%03d" % i), cast, seed=i)
        print("%d beats in %.1fs -> %s" % (len(beats), time.time() - t, out))
    else:
        selftest()


if __name__ == "__main__":
    main(sys.argv)
