> CANAL ESTOICO (Unshaken Tales): cópia de `longo/` do ramo claude/project-thread-vyitig do private-studio (commit 02d7ad8, 2026-12-01; motor_traco.py aqui é próprio: usa criador-de-videos/traco e tem reserva por regras).
> Só `canal.json` é deste canal. Para atualizar: copiar a pasta de novo, menos `canal.json`, `modo.json` e `data/`.
> No repositório público roda por `.github/workflows/long.yml` (de `nuvem/workflow.long.public.yml`), com o estado criptografado do canal.

# longo/ — vídeo longo diário do channel 1

1 vídeo horizontal por dia (8 a 10 min, só YouTube), feito para dar horas de exibição: uma história completa em
7 capítulos com gancho de abertura, capítulos no YouTube, capa própria e legendas. Grátis e sem Claude:
Gemini (roteiro, SEO, revisão), Kokoro "Michael" (voz), ffmpeg (montagem). Não mexe em nada dos Shorts.

- `longo.py run` faz tudo; `--teste` faz um vídeo curto que nunca é publicado. Detalhes no topo do arquivo.
- `canal.json`: tudo que é próprio do canal (tom e regras do roteiro, voz, chamada e aviso da descrição). Para outro canal, copie a pasta e troque só este arquivo e os segredos.
- `canal.json`: tudo que é próprio do canal (tom e regras do roteiro, voz, chamada e aviso da descrição). Para outro canal, copie a pasta e troque só este arquivo e os segredos.
- `modo.json`: liga/desliga, publica ou não, motor visual, quantos dias adiantar, hora de estreia (UTC).
- `visual.py`: contrato do motor visual (uma imagem 16:9 por beat). O motor `cartao` é só rascunho e não vai ao ar;
  o visual definitivo entra como `motor_<nome>.py` e precisa estar em `motores_aprovados`.
- `longo.yml`: workflow pronto (copiar para `.github/workflows/`). Usa um segredo só, `LONGO_ENV`.
- Portões: checagem das contas do roteiro antes de narrar; QA automático (duração, preto, congelado, silêncio,
  imagens repetidas, capítulos, capa) + revisor do Gemini com folha de contato. Reprovado = não publica e vira
  linha em `data/alertas.jsonl`; a rodada seguinte escreve outro roteiro.
- Tema nunca repete: compara com os longos anteriores (`data/historico.json`) e com todos os títulos do canal.

Medido em 2026-12-01 (teste local, 4 núcleos): 3,5 min de vídeo montados em 62 s; Gemini ~12 chamadas por vídeo.
