"""O estilo visual da referência, em texto, para o gerador de imagens e para o planejador.

Resumo da referência (reference_short.mp4, 55 s, 1080x1920, 30 fps):
cenários 3D estilizados e bem iluminados (cara de jogo/render cartoon, luz quente,
raios de sol, sombras macias) + personagens cartoon 2D por cima: cabeça redonda branca
com contorno escuro, rosto muito expressivo, corpo em cápsula colorida, braços e pernas
de palito. Câmera sempre se movendo; troca de enquadramento a cada 2-3 s.
"""

STYLE_PROMPT = (
    "Vertical 9:16 frame from a polished animated explainer short. "
    "Stylized, colorful 3D-rendered environment (clean game-like render, soft global illumination, "
    "warm sunlight, volumetric light rays, soft shadows, slightly saturated colors, lots of small props and detail). "
    "Characters are flat 2D cartoon figures composited into the 3D scene: big perfectly round white head with a "
    "thick dark brown outline, very expressive simple face (dot eyes, bold eyebrows, wide mouth), small capsule-shaped "
    "colored body, thin stick arms and legs, simple hair shapes. "
    "Cinematic composition with depth, main subject in the upper two thirds, lower third kept readable "
    "(no important detail where captions go). No text, no letters, no logos, no watermark, no real people, no brands."
)

NEGATIVE = "photorealistic people, anime, 3D characters, text, captions, subtitles, logos, watermark, blurry, low detail"

# Paleta medida nos quadros da referência (aproximada)
PALETTE = {
    "cell_blue": (88, 120, 170), "wall_white": (232, 236, 240), "floor_maroon": (110, 45, 60),
    "prison_orange": (236, 140, 50), "vault_gold": (214, 170, 70), "night_navy": (35, 40, 95),
    "sky": (150, 195, 235), "sand": (238, 200, 140), "outline": (60, 38, 28),
}


def character_block(characters: list[dict]) -> str:
    if not characters:
        return ""
    parts = [f"{c.get('name','')}: {c.get('look','')}" for c in characters]
    return "Recurring characters (keep their look identical): " + "; ".join(parts) + ". "


def image_prompt(scene: str, characters: list[dict]) -> str:
    return f"{STYLE_PROMPT} {character_block(characters)}Scene: {scene}"
