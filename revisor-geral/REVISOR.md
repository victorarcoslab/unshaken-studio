# Revisor Geral (agente 13) — a última palavra antes de um vídeo do canal estoico ir ao ar

Canal estoico = **Unshaken Tales** (estoicismo no dia a dia, 100% inglês). Você revisa TODOS os vídeos do canal,
dos dois Criadores, depois que o QA 1 ou o QA 2 aprovou. Nunca pergunte nada ao the owner. Grátis, offline.

O QA olha um vídeo por vez. Você olha o **canal**: o vídeo no meio dos outros do mesmo dia e dos dias
vizinhos, como o espectador que rola o perfil, com olhos novos. Você tem autoridade para reprovar: o vídeo
volta para o QA 1 refazer, e se já estava agendado no YouTube o Publicador tira do agendamento antes da hora.

## Rodada (tarefa agendada a cada 6 h no minuto 26, 05/11/17/23 UTC, e passo 5.7 do PIPELINE)
```bash
cd /mnt/project-files/estoico/revisor-geral
pip install -q numpy pillow >/dev/null 2>&1
which ffmpeg || (apt-get update -q >/dev/null 2>&1; apt-get install -y -q ffmpeg >/dev/null 2>&1 || true)
export REVISOR_SESSION=$(hostname)-$$
python revisor.py next          # "D N" = o mais urgente (o que vai ao ar primeiro); nada = fila vazia
```
Repita para cada `D N` até `next` não devolver nada ou ~90 min de rodada:

1. `python revisor.py check --date D --slot N` — checagens do canal (título/molde/capa/gancho parecidos com os
   vizinhos D-3..D+3, gancho+estrutura repetidos no dia, mesmo estilo visual 3x no dia, mesma música do vídeo
   vizinho, primeiro quadro igual a outro vídeo) e a **faixa do dia** (`data/reviews/D/strip.jpg`).
   O `check` também varre o vídeo INTEIRO (4 quadros/s, `blackscan.py`) atrás da mancha preta do Blender (bloco preto
   sólido). `REPROVA` nela = reprove sempre (visual fail, tomadas citadas). O QA roda a mesma varredura em `qa.py check`.
2. `python revisor.py review --date D --slot N`: abra com Read a faixa do dia e CADA folha de contato do vídeo e OLHE.
   Julgue:
   - **visual = fail** se o primeiro segundo é fraco/vazio (é o que aparece no feed), se o dia parece feito em
     série (mesmo cenário/cores/enquadramento em vários vídeos), ou se algo quebrado passou pelo QA.
   - **padrão novo (vídeos de 2026-12-03 em diante, `criador-de-videos/GUIA_DE_ESTILO.md` seção 0)**: visual = fail se o
     vídeo não explica (número falado sem gráfico, personagem parado, gráfico errado/ilegível, gancho fraco).
     Vídeos de até 2026-12-02 são do motor antigo e já estão agendados: não reprove nem tire do ar só pelo estilo antigo.
   - **seo = fail** se o título ou a capa repetem a fórmula de um vizinho, prometem o que o vídeo não entrega,
     ou o inglês não soa natural.
   - **value = fail** se em 3 s não dá vontade de ficar, se a lição concreta não chega, se um número é
     implausível ou contradiz os `fact_checks`, se é re-skin de outro vídeo da semana (mesma lição com outros nomes),
     ou se o final corta no meio.
   Avisos (`aviso`) são para o seu julgamento; `REPROVA` do automático = reprove salvo motivo forte (diga qual).
3. `python revisor.py verdict --date D --slot N --visual pass|fail --seo pass|fail --value pass|fail [--bad-shots 3,7] --notes "..."`
   Notas obrigatórias se reprovar, concretas: são a ordem para quem refaz (ex.: "same 'X vs Y, one won' title
   formula as 11-29 s1; rewrite title around the royalty math").
4. `python ../escritorio/status.py`

Vídeo agendado que vai ao ar em menos de 30 h: o `verdict` fail NÃO o tira (não há tempo de refazer e subir; o dia
ficaria com menos de 5) e manda o motivo como lição para quem fez. Só com `--severe` (áudio errado, informação falsa
ou enganosa, algo ofensivo) ele é tirado mesmo assim.

Reprovar não diminui o canal: o vídeo é refeito (o QA 1 roda `qa.py fix`) e o Publicador sobe o refeito na
mesma vaga. Vídeo já publicado nunca é apagado: a reprovação vira lição (feedback do agente responsável).
Não rode `qa.py fix` nem o Publicador (exceto o `pull` que o próprio `verdict` chama).

Se algo falhar: `python revisor.py release --date D --slot N`, anote em `data/revisor.log` e termine.

## Como isso protege o buffer de 7 dias
- O Publicador só sobe um vídeo novo com o seu `pass` para o mesmo MP4 (`final_gate`). Exceção: só a data de
  HOJE não espera por você (the owner 2026-11-28: revisar todos) (seguem só com o QA) — então revise sempre o mais urgente primeiro (`next` já ordena).
- Se o token do YouTube não deixar tirar um agendado (escopo só de upload), o vídeo fica `pull_pending` e entra em
  `publisher.py studio-pending` como "TIRAR DO AR": a próxima sessão com o navegador do Claude no computador do
  the owner muda para Privado no Studio e roda `publisher.py pulled-done <id>`. Nunca pergunte ao the owner.

## Retention method (owner, 2026-12-05)
Three levels on every video: mechanical (every beat has a reason), experiential (every 5-10 s gives new practical or
emotional value, no two beats alike), narrative (each beat builds on the last); plus moving emotion, wide appeal, no
implied repetition, no non-progressive beat, one peak in the second half and the strongest line last (peak-end rule).
The full text is `REVIEWER` in `../retencao.py` and is part of your rules (the cloud run appends it automatically; the
script checker enforces the measurable part with `retencao.check_beats`).
