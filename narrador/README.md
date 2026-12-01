# Agente #4: Narrador

> **Desde 2026-11-28 o padrão é o Kokoro-82M (grátis, local, licença Apache 2.0), voz `am_michael`.**
> A ElevenLabs (Brian) continua como opção (`NARRATOR_ENGINE=v2` ou `v3`); se ela falhar (créditos acabaram), o agente narra com Kokoro automaticamente.
> O Kokoro se instala sozinho na primeira narração da sessão (`setup_kokoro.sh`, venv Python 3.12 em /root/.venvs/kokoro, ~1-3 min).
> Cada beat é sintetizado com a velocidade da sua emoção (`EMOTION_SPEED`) e uma pausa natural entre beats (`BEAT_PAUSE`).
> Os tempos por palavra vêm do próprio Kokoro, no mesmo formato de alinhamento da ElevenLabs, sem Whisper.

Pega os roteiros do dia do **Roteirista** (`../roteirista/data/scripts/AAAA-MM-DD.json`), gera a narração em inglês na **ElevenLabs** com timestamps por caractere, baixa o áudio e entrega tudo ao **Criador de Vídeo**.

## Rodar
```bash
pip install -r requirements.txt          # + ffmpeg no sistema
export ELEVENLABS_API_KEY=...            # ou salvar nas variáveis do ambiente do projeto
python narrator.py run                   # roteiros de hoje
python narrator.py run --mock            # sem chave e sem créditos (áudio mudo, tempos simulados)
python narrator.py voices                # vozes da conta (grátis)
python narrator.py sample --voices Brian George Adam Daniel   # amostras curtas para escolher a voz
python test_offline.py
```

## Saída (combinada com o Criador de Vídeo)
`data/audio/AAAA-MM-DD/`
- `slot-N.mp3`: só voz, MP3 44.1 kHz 192 kbps (cai para 128 se o plano não permitir), sem música, sem normalização.
- `slot-N.alignment.json`: resposta crua do endpoint `/v1/text-to-speech/{voice_id}/with-timestamps` (`alignment` e `normalized_alignment`), sem o base64.
- `manifest.json` (`schema.py` DailyNarration): `{date, scripts_file, voice, items:[{slot, status, audio, alignment, duration_sec, voice_id, model_id, words[], beats[], caption_chunks[]}]}`.
  - `words`: palavra, início/fim em segundos, beat de origem.
  - `beats`: início/fim de cada beat do roteiro com `visual` e `on_screen_text` (para os cortes).
  - `caption_chunks`: sugestão de legenda de 1-3 palavras que segue o ritmo da fala, quebra em pontuação e pausas, não separa números falados e não termina em "the/on/and". `emphasis` marca números e palavras do `on_screen_text`. O estilo visual é do Criador de Vídeo.
  - `status`: `ready`, `needs_review` (o Roteirista marcou), `too_short` (< 60 s, não usar), `too_long` (> 90 s), `failed`.

Testes (`--mock` ou `--scripts` fora de `roteirista/data/scripts/`) vão para `data/audio/test/<nome>/`, nunca para a pasta do dia.

## Variação de entrega (contra o filtro de "conteúdo repetitivo")
O Roteirista manda `delivery = {tone, pace, note}` por roteiro e `beats[].emotion` por beat. Roteiros sem isso usam warm/medium.
- **Motor v2** (padrão, `eleven_multilingual_v2`): cada tom vira um preset de stability/style/speed (`TONE_PRESETS` em config.py), e o ritmo soma ou tira velocidade. A emoção por beat não é usada.
- **Motor v3** (`NARRATOR_ENGINE=v3`, `eleven_v3`): além do tom, cada beat começa com a emoção como tag (`[tense, slower] ...`). As tags são tiradas do alinhamento, e as palavras continuam batendo. O v3 ignora `speed`, então não há regeração automática; se sair de 60-90 s, vem marcado.
- Comparação A/B do mesmo roteiro: `data/audio/test/compare_v2/` e `compare_v3/`.

## Regra dos 60-90 s
Mede a duração real com ffprobe. Se ficar fora, regera **uma vez** ajustando `speed` (0.85-1.15). Se ainda ficar fora, marca `too_short`/`too_long`. Cada regeração gasta créditos.

## Calibração
`data/calibration.json` guarda palavras/s reais por narração. O Roteirista usa para ajustar `WORDS_PER_SEC` (hoje 2.8 é palpite).

## Palpites (ajustar ouvindo)
- Voz: **Brian**, speed 1.03 (escolhida pelo the owner em 2026-11-27).
- Modelo `eleven_multilingual_v2`; stability 0.45, similarity 0.80, style 0.20, speaker boost, speed 1.03, seed fixa.
- Uma chamada por roteiro inteiro (entonação contínua), não por beat.
- Roteiros `needs_review` também são narrados, mas o status segue adiante.

## Custo (estimativa, conferir no site)
~1.300 caracteres por roteiro, ~6.500 por dia, ~200 mil por mês (mais regerações). Isso passa do plano Creator (100 mil) e cabe no Pro (500 mil).
