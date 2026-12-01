# Criador de Séries (agente 11)

Quando um vídeo vai bem, ele vira série: o Criador de Séries escreve a demanda da Parte 2 (depois 3 e 4, se
cada parte também for bem) e entrega ao Roteirista pela gaveta.

- **Com o Analista de Desempenho:** usa as mesmas medições (publicador/data/posts.json, analista-de-desempenho/data/
  metrics.json e dataset.json quando houver retenção). "Foi bem" é relativo ao próprio canal (canal novo):
  2x a mediana de views em 24 h (mín. 50), ou 1,5x + engajamento/retenção fortes, ou 1,3x se o vídeo prometeu
  "Parte 2" no CTA. Sem 3 vídeos medidos ainda: 100+ views em 24 h.
- **Com o Roteirista:** a pauta da Parte N entra no handoff de uma data de hoje+4 a hoje+10 (fora do buffer de 3 dias,
  então nada em produção é mexido), no lugar do tema mais fraco, com o campo `series`. O roteiro que saiu fica
  guardado em data/displaced/. O `cli.py context` do Roteirista mostra o bloco `<series_sequel>` com a Parte 1 inteira;
  o checker deixa reaproveitar os personagens da série e exige "Part N" no título.
- **Anti-duplicado:** `topic_dedup.py` aceita o mesmo assunto só para partes da mesma série, e mesmo assim recusa
  se o ângulo repetir a parte anterior. Para todo o resto, o tema da série conta como já usado.
- Limites para não parecer repetitivo: até Parte 4, 2 sequências abertas, 1 nova por dia, 1 por data.

Rodar: `python series.py run` (de hora em hora, junto com a gaveta) · `status` · `context` · `add-brief` · `place`.
Instruções da sessão: SERIES.md. Registro: data/series.json.
