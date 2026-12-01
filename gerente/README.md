# Gerente do escritório (agente #9)

Confere todo dia se a rodada do pipeline terminou, reinicia o que travou (máx. 2 tentativas por etapa por dia),
escala só o que exige as contas do the owner e prepara o relatório diário em português.

- `manager.py check` — situação de cada etapa (ok / !! bloqueante / -- opcional) e o conserto de cada uma.
- `manager.py report` — relatório do dia em `relatorios/<data>.md`.
- `manager.py retry|escalate|mark-delivered|office` — controle das tentativas, escalonamentos, entrega e status no escritório.
- Estado do dia: `data/state/<data>.json`.
- Instruções da sessão agendada: `GERENTE.md`.

Horários (UTC; Brasília = UTC-3):
- 14:41 — 1ª passada do Gerente (11:41 Brasília). Se ainda está rodando, reconfere a cada 45 min.
- 17:53 — 2ª passada (14:53 Brasília), conserta o que faltou.
- 18:11 — relatório entregue no chat do projeto (15:11 Brasília).
