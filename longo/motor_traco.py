"""Motor visual "traco" (ilustrações paradas de bonecos, desenho vetorial em CPU) para o vídeo longo.
Usa o mesmo pacote dos Shorts, em criador-de-videos/traco."""
import sys, pathlib; sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "criador-de-videos"))
from traco.motor_traco import *          # noqa: F401,F403  NAME, DRAWS_LABELS, prepare, render_still, render_thumb
