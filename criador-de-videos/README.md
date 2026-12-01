# Criador de Vídeos (agente 3)

Recebe a narração do **Narrador** (áudio ElevenLabs + tempo de cada palavra) e o roteiro do **Roteirista**, e
entrega um MP4 vertical 1080x1920 pronto para postar, com a voz, os cortes e as legendas alinhados.
Estilo: ver [GUIA_DE_ESTILO.md](GUIA_DE_ESTILO.md).

## Pipeline
1. **Entrada** (`inputs.py`): `narrador/data/audio/AAAA-MM-DD/manifest.json` + roteiro do dia. Usa `words[]` e
   `beats[]` do Narrador (ou converte o alinhamento cru por caractere). Ignora itens `too_short` / `failed`.
2. **Tomadas** (`planner.py`): corta a fala em tomadas de 1,6–3,6 s no começo de palavras. A cena, o movimento
   de câmera e a transição de cada tomada vêm, nesta ordem: do `slot-N.plan.json` preenchido pela sessão agendada
   (`--plan-only` gera o arquivo), da API do Claude (se houver `ANTHROPIC_API_KEY`) ou de um plano simples.
3. **Cenas** (`visuals/`), grátis e feitas pelo próprio Claude como código: cada tomada tem uma `spec`
   (ambiente, personagens com expressão e pose, objetos com rótulos, enquadramento). `blender_scene.py` monta o
   cenário 3D (8 ambientes, 24 objetos) e o Blender (pacote `bpy`, Cycles na CPU) renderiza; `cartoon.py` desenha
   os personagens 2D (12 expressões, 10 poses) a partir do campo `look` do roteiro. ~40 s por cena, com cache.
   Outros provedores: `placeholder` (teste rápido) e `openai` (pago, travado por ALLOW_PAID).
4. **Legendas** (`captions.py`): blocos de 1-2 palavras → arquivo ASS queimado pelo libass.
5. **Áudio** (`audio.py`): voz + trilha com ducking + whooshes, loudnorm em 2 passadas para -14 LUFS.
6. **Render** (`render.py`): câmera suave subpixel sobre cada imagem, transições (corte, whip com desfoque,
   flash, dissolve), H.264 CRF 14.
7. **Saída**: `data/videos/AAAA-MM-DD/slot-N.mp4`, `slot-N.cover.jpg`, `slot-N.ass`, `slot-N.json` (lista de
   tomadas, prompts, texto do post) e `manifest.json` do dia, para o futuro agente que posta.

## Rodar
```
pip install -r requirements.txt      # e ffmpeg com libass/libx264
python video_creator.py --date 2026-11-27 --plan-only  # escreve os planos de tomadas para preencher
python video_creator.py --date 2026-11-27            # todos os slots do dia
python video_creator.py --date 2026-11-27 --slot 1 --no-claude
python fixtures/make_demo.py && python video_creator.py --demo   # teste offline com voz espeak
```
Variáveis: `ANTHROPIC_API_KEY` (planejador), `IMAGE_PROVIDER=openai` + `ALLOW_PAID=1` + `OPENAI_API_KEY` (imagens).

- **Capas**: `python covers.py --date <dia>` aplica o `cover_text` do Rei do SEO em `slot-N.cover.jpg`.

## Limites conhecidos
- Os cenários 3D são simples perto da referência (feita por animadores). Melhorias naturais: mais ambientes e
  objetos, personagens animados (piscar, mexer a boca) e movimento de câmera 3D real em vez de 2D.
- Trilhas: `assets/gen_music.py` sintetiza 8 trilhas próprias (sem direitos de terceiros). Trilhas melhores
  podem ser postas em `assets/music/` e entram no rodízio automaticamente.
- Opcional, para chegar mais perto da referência: imagem→vídeo por IA nas tomadas principais (bem mais caro)
  e um upscaler por IA (as imagens de 1024x1536 são ampliadas ~1,6x).

Tempo de render: ~25 min por vídeo (cenas ~40 s cada + ~5 min de montagem) num servidor de 4 núcleos, ≈2 h para os 5.
