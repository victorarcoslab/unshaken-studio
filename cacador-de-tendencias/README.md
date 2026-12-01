# Caçador de Tendências (agente #1), v1

Fica de olho no que está bombando em **empreendedorismo e finanças, em inglês**, no TikTok e no YouTube Shorts, e entrega todo dia **5 pautas de vídeo** prontas para o Roteirista (agente #2).

## Como funciona

1. **`collect`** tira uma "foto" das tendências naquele momento e salva em `data/snapshots/`. A ideia é rodar várias vezes ao dia (sugestão: a cada 3 horas) para ele "ficar o dia inteiro vendo".
2. **`context`** junta as fotos das últimas 24h, faz o ranking das hashtags e vídeos e monta um briefing. Uma **sessão do Claude na sua assinatura** (sem API) lê o briefing seguindo `TREND_HUNTER.md`, escolhe as 5 pautas e grava com **`save`**, que valida tudo. Sai em `data/handoff/AAAA-MM-DD.json`.
3. O Roteirista lê esse arquivo e pode **conversar** com o caçador por `hunter_api.py`:
   - `answer_question(date, slot, question)`: tira dúvidas sobre uma pauta usando os dados coletados.
   - `replacement_topic(date, slot, reason, exclude)`: troca uma pauta fraca ou repetida por outra, e atualiza o arquivo do dia.

## Fontes de dados

| Fonte | Como | Status |
|---|---|---|
| YouTube Shorts | YouTube Data API v3 oficial: 10 buscas-semente do nicho, Shorts das últimas 48h nos EUA em inglês, ordenados por views. Mede views por hora e engajamento, extrai as hashtags. | **Funcionando** com dados reais desde 2026-11-27 (chave em `.env`, 10.000 unidades/dia ≈ 9 coletas/dia) |
| TikTok hashtags | TikTok Creative Center (página pública), lido por navegador headless. | **Desligado na nuvem** (decisão de 2026-11-27): a nuvem bloqueia ads.tiktok.com, sem login só aparecem 3 hashtags, e o Creative Center não tem categoria de finanças (a lista geral quase nunca traz o nicho). O código fica pronto caso um dia valha a pena |
| TikTok vídeos | Aba "Video" do Creative Center | Ainda não mapeada (próxima versão) |

## Como ele escolhe

- Hashtags ganham pontos por views por hora dos vídeos que as usam, pela posição no ranking do TikTok, e **1,5x de bônus se estão em alta nas duas plataformas**. Hashtags genéricas (#fyp, #viral, #shorts) são ignoradas.
- A sessão do Claude recebe as 40 melhores hashtags, os 30 melhores vídeos e o histórico dos últimos 14 dias (mais os roteiros já feitos pelo Roteirista), e devolve 5 pautas no formato fixo. As regras estão em `prompt.py`.
- Regras do prompt: só o nicho, só inglês, vídeos de **60 a 90 segundos** sem rosto (stock + texto + narração), 5 pautas diferentes entre si, sem repetir o histórico, nada de "fique rico rápido" nem dica de ação específica, e marcar quando precisa de aviso "not financial advice".
- Plano B: `select` faz uma **seleção heurística** (as 5 hashtags mais fortes) para não travar a produção. Ela é bem mais pobre e vem marcada `method: "heuristic"`.

## Formato de saída (handoff)

Um JSON por dia, validado por `schema.py` (`DailyHandoff`). Cada uma das 5 pautas tem:

`slot`, `working_title`, `angle`, `summary`, `why_now`, `format` (listicle, explainer, story, myth_vs_fact, how_to, news_reaction, comparison, challenge), `target_length_sec` (60-90), `hook_options` (3), `key_points` (4-6), `hashtags` (5-8), `sources` (as evidências: link do vídeo ou hashtag + métrica), `trend_score` (0-100), `confidence`, `risk_flags`.

## Rodar

```bash
pip install -r requirements.txt
python -m playwright install chromium

python trend_hunter.py demo --no-claude     # teste com dados de exemplo, sem chaves
# a chave do YouTube fica em .env nesta pasta (YOUTUBE_API_KEY=...)
python -m sources.tiktok login              # uma vez: você faz login, a sessão fica salva
python trend_hunter.py collect              # várias vezes ao dia
python trend_hunter.py context              # de manhã: briefing para a sessão do Claude
python trend_hunter.py save picks.json      # a sessão grava as 5 pautas (validadas)
python trend_hunter.py select               # plano B sem LLM
```

## Palpites a validar com dados reais

- Mercado EUA (`REGION = "US"`), as 10 buscas-semente e a lista de palavras do nicho em `config.py`.
- Pesos do ranking (log de views/hora, bônus 1,5x de duas plataformas).
- Os dados em `fixtures/sample_snapshot.json` são **inventados**, só para teste.
