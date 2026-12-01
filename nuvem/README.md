# CANAL ESTOICO (Unshaken Tales): cópia de nuvem/ do canal 1, ver ../ESTOICO.md

# nuvem/ — o estúdio rodando sem o limite do Claude (desde 2026-11-30)

- Onde roda: GitHub Actions, repositório privado `the private repository` (grátis: 2.000 min/mês).
- Quem pensa: Gemini free tier (`llm.py`; Groq como reserva só de texto). Nunca a API do Claude.
- O que faz: `run.py` segue o PIPELINE.md (daily / drawer / tick / revisor) e `agent.py` faz o papel da
  sessão em cada agente: `context` -> rascunho do Gemini -> `check` do próprio agente -> corrige até 3x -> `add`.
  QA e Revisor Geral continuam sendo o portão: o Gemini olha as folhas de contato e dá o `verdict`;
  aprovação com confiança < 0.6 não é dada, vira alerta.
- Estado: JSONs no git (cada rodada faz commit). Mídia pesada (mp4/mp3/jpg) fica fora do git, no cache do Actions
  (`media.py`), só de ontem em diante.
- Segredos do repositório: `GEMINI_API_KEY`, `ENV_FILES` (saída de `pack_env.sh`), opcional `GROQ_API_KEY`.
  Variável `DRY_RUN=1` = não publica.

## Alertas para o Claude
Tudo que o Gemini não resolveu vai para `nuvem/data/alertas.jsonl` (`resolved: false`). Uma tarefa curta do Claude,
1x por dia, clona o repo, lê só os alertas abertos, conserta (como faria a sessão do agente), marca `resolved: true`
e faz push. Sem alertas = termina em segundos.

## Atualizar o código do repositório
`bash nuvem/export.sh <clone>` copia as pastas do projeto para o clone (sem mídia, sem .env). Depois da virada o
repositório é a fonte da verdade: mudanças de código vão direto nele.
