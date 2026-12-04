"""Versão do Short só para o TikTok (lá o público some em ~8 s de 70 s).

O mesmo vídeo do YouTube ganha três coisas que os canais de história que crescem no TikTok usam:
- ritmo 1,08x (fala mais rápida, sem mudar o tom), sem nunca ficar abaixo de 61 s (Creator Rewards pede > 1 min);
- gancho escrito gigante no topo nos 3,5 s iniciais (a pergunta/título), para quem rola sem som;
- barra de progresso fina embaixo, que segura até o fim.
Se algo falhar, devolve o vídeo original: postar nunca depende disto."""
from __future__ import annotations
import json, subprocess, textwrap
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent


def _fonte() -> Path | None:
    for p in ROOT.rglob("Anton-Regular.ttf"):
        return p
    return None


def _dur(v: Path) -> float:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", str(v)],
                       capture_output=True, text=True, check=True)
    return float(json.loads(r.stdout)["format"]["duration"])


def _tamanho(v: Path) -> tuple[int, int]:
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
                        "-of", "json", str(v)], capture_output=True, text=True, check=True)
    s = json.loads(r.stdout)["streams"][0]
    return int(s["width"]), int(s["height"])


def _gancho_png(texto: str, w: int, out: Path) -> Path:
    f = _fonte()
    linhas = textwrap.wrap(texto.upper(), 18)[:3]
    size = int(w * 0.085)
    font = ImageFont.truetype(str(f), size) if f else ImageFont.load_default()
    lh = int(size * 1.12)
    h = lh * len(linhas) + 60
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([int(w * 0.04), 0, int(w * 0.96), h], radius=28, fill=(255, 214, 0, 245))
    y = 30
    for l in linhas:
        tw = d.textlength(l, font=font)
        d.text(((w - tw) / 2, y), l, font=font, fill=(15, 15, 15))
        y += lh
    im.save(out)
    return out


def preparar(video: Path, gancho: str, ritmo: float = 1.08) -> Path:
    video = Path(video)
    out = video.with_name(video.stem + ".tiktok.mp4")
    try:
        if out.exists() and out.stat().st_mtime >= video.stat().st_mtime:
            return out
        dur = _dur(video)
        r = max(1.0, min(ritmo, dur / 61.0))
        nd = dur / r
        w, h = _tamanho(video)
        png = _gancho_png(gancho or "", w, video.with_name(video.stem + ".gancho.png"))
        bar = max(8, h // 160)
        fc = (f"[0:v]setpts=PTS/{r:.4f}[v0];"
              f"[v0][1:v]overlay=x=0:y={int(h * 0.12)}:enable='lt(t,3.5)'[v1];"
              f"color=c=0xFFD600:s={w}x{bar}:d={nd:.2f}[b];"
              f"[v1][b]overlay=x='-{w}+{w}*t/{nd:.2f}':y={h - bar}:shortest=1[v];"
              f"[0:a]atempo={r:.4f}[a]")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(video), "-i", str(png), "-filter_complex", fc,
                        "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
                        "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(out)],
                       check=True, timeout=600)
        return out
    except Exception as e:  # noqa: BLE001
        print("tiktok_variante: usando o original:", type(e).__name__, str(e)[:200])
        return video
