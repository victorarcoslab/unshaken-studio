# Guia de estilo: Criador de Vídeos (agente 3)

## 0. PADRÃO NOVO (2026-11-29, the owner: "vídeos pouco explicativos, visualmente fracos") — vale acima do resto
Motor: `anim/` (2D animado, skia, grátis). Referência do the owner: curta de boneco de palito fugindo da polícia
(mundo plano colorido, personagem que FAZ a história, reações exageradas). Nosso estilo é próprio: bonecos de palito
com cabeça branca redonda e "camisa" colorida + gráficos explicativos grandes. Amostra aprovada pelo QA + Revisor:
`data/videos/amostra-anim/2026-12-02/slot-1.mp4` (plano em `slot-1.plan.json` = exemplo de como preencher `anim`).
Regras (o QA reprova a partir de 2026-12-03, `qualidade/checks.py: check_anim_standard`):
1. **Gancho visual 0-2 s:** a 1a tomada é a imagem mais forte do vídeo (ação + número ou carimbo), câmera `punch`.
2. **Explica sem som:** todo número/preço/%/ano falado aparece como gráfico animado NAQUELA tomada (counter, equation,
   bars, line, compare, icons, progress, pie, timeline); passos viram `checklist`; veredito vira `stamp`.
   Mínimo: 20% das tomadas com gráfico (≥3), 75% das tomadas com número mostram o número.
3. **Nada parado:** personagem sempre age (anda/corre com `to`, aponta, conta dinheiro, comemora, entra em pânico,
   facepalm). No máx. 30% das tomadas sem ação, gráfico ou efeito.
4. **Ritmo:** algo muda na tela a cada 1-3 s (tomadas de 1,6-3,6 s, gráficos entram em etapas, whips nas mudanças de lugar).
5. **Variedade:** 4+ cenários por vídeo, nunca o mesmo 3 vezes seguidas; paleta por vídeo (8 paletas, sem repetir no dia).
6. **Payoff:** a lição final aparece como checklist/equation/stamp que o espectador pode printar.
7. Rótulos de 1-3 palavras; nunca logos/marcas desenhadas; extras com `look` próprio.

Baseado no short de referência que o the owner enviou (55 s, 1080x1920, 30 fps, H.264 ~4 Mbps, AAC 128 kbps).
**PALPITE** marca o que eu deduzi a olho e ainda precisa ser confirmado.

## 1. O visual
- **Mundo:** cenários 3D estilizados e bem acabados (cara de jogo/render cartoon): luz quente do sol, raios de luz
  volumétricos, sombras suaves, muitos objetos pequenos de cenário. Cores saturadas, mas nunca neon.
- **Personagens:** cartoon 2D por cima do 3D. Cabeça redonda e branca com contorno marrom-escuro grosso, rosto
  simples e MUITO expressivo (olhos de bolinha, sobrancelha forte, boca grande), corpo em cápsula colorida,
  braços e pernas de palito. Cada personagem tem um visual fixo (cabelo, acessório, cor do corpo) do início ao fim.
- **Composição:** assunto principal nos 2/3 de cima; o terço de baixo fica "limpo" porque é onde fica a legenda.
- **Metáforas visuais literais:** a imagem sempre mostra exatamente o que a frase diz (na referência: "tunnel" =
  buraco no chão da cela, "vault" = cofre do banco, "the guards" = guardas na porta).
- **Sem texto dentro da imagem**, sem logos, marcas ou pessoas reais.

## 2. Ritmo e câmera
- Troca de enquadramento a cada **2 a 3 s** (variação 1,6–3,6 s), sempre cortando no início de uma palavra,
  de preferência depois de vírgula ou ponto.
- **A câmera nunca para:** cada tomada tem um movimento lento (aproximar, afastar, panorâmica, subir/descer).
- Transições: quase tudo é **corte seco**. Mudança de lugar ou tempo = **whip** (deslize rápido com desfoque de
  movimento). Revelação ou punchline = **flash** branco curto. Passagem de tempo = **dissolve** (raro).
- Na referência as transições parecem movimentos contínuos de uma câmera 3D (PALPITE: animação de verdade, ou
  imagem→vídeo por IA). A versão 1 imita isso com movimento sobre imagens paradas.

## 3. Legendas
- **1 a 2 palavras por vez**, exatamente no tempo da fala, centralizadas a ~70% da altura (y ≈ 1350 de 1920).
- Branco, sans geométrica bem pesada (usamos Montserrat ExtraBold, PALPITE), contorno preto de 6 px e sombra suave.
- Mantém a pontuação da fala ("freedom.", "why?", "apart,") como na referência.
- Nunca termina um bloco em "the / a / to / of..." e nunca separa um número falado.
- "Dinâmicas sem forçar": entrada com leve crescimento (94%→100% em 90 ms). Nada de quique, emoji ou cor em toda
  palavra. Só números e palavras-chave do roteiro ganham **amarelo quente (#FFD84D)**.

## 4. Áudio
- **Voz:** narrador masculino, americano, ritmo rápido e contínuo de "contador de história" (~3 palavras/s na
  referência), sem pausas longas. Narração em 3ª pessoa: "This guy...", "Then...", "But...".
- **Trilha:** instrumental leve por baixo, que abaixa sozinha quando a voz fala (ducking). PALPITE: a referência
  tem trilha bem baixa; precisamos de músicas livres de direitos em `assets/music/`.
- **Efeitos:** whoosh curto e baixo nos whips.
- **Volume final:** -14 LUFS, pico -1,5 dBTP (padrão de TikTok e YouTube).

## 5. Formato de saída (maior qualidade possível)
- 1080x1920, 30 fps, H.264 High 4.2, CRF 14 preset slow (bem acima da referência, que tem ~4 Mbps), BT.709,
  AAC 320 kbps 48 kHz, `+faststart`.
- Duração = fala + 0,35 s. **Nunca abaixo de 60 s** (o vídeo não é renderizado) e alerta acima de 90 s.
