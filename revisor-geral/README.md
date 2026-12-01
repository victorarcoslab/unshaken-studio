# Revisor Geral — canal estoico (Unshaken Tales)

Agente 13. Revisa **todos** os vídeos do canal estoico depois do QA 1 / QA 2 e antes de irem ao ar: olha cada vídeo
no meio dos outros do dia e da semana (repetição de título, gancho, estilo, música, capa) e com olhos de
espectador. Pode reprovar: o vídeo volta ao QA para ser refeito e, se já estava agendado, sai do agendamento.

- Instruções da sessão: `REVISOR.md`. Código: `revisor.py` (usa os módulos do QA em `../qualidade/`).
- Saída: `data/reviews/<data>.json` (lido pelo Publicador: `final_gate` em `publicador/publisher.py`)
  e `data/reviews/<data>/strip.jpg` (o dia lado a lado).
- Reprovação: entra como `final_review` no item do QA (`qualidade/data/qa/<data>.json`); `qa.py decide()` trata
  como falha -> `qa.py fix` manda refazer. Agendado no YouTube -> `publisher.py pull`.
- Quando roda: tarefa agendada na nuvem a cada 2 h (minuto 26) + passo 5.7 do `PIPELINE.md`.
- Escritório: mesa T-08 (`revisor` em `escritorio/status.py` e `artifact.html`).
- Backups dos arquivos alterados: `qualidade/data/qa.pre-revisor.py.bak`, `publicador/data/*.pre-revisor.py.bak`,
  `revisor-geral/data/buffer.pre-revisor.py.bak`.
