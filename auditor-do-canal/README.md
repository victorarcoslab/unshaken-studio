# Auditor do Canal (agente 12) — monetização

Garante que o Unshaken Tales (canal estoico) possa ser monetizado e continue monetizável no YouTube (Programa de Parcerias) e no
TikTok (Creator Rewards). Roda sozinho na nuvem, de graça, sem perguntar nada ao the owner.

## O que ele confere
**Caminho até o dinheiro** (pela API do YouTube, com o token do Publicador):
- YouTube nível 1 (fãs): 500 inscritos + 3 vídeos públicos em 90 dias + 3 milhões de views de Shorts em 90 dias.
- YouTube nível 2 (anúncios): 1.000 inscritos + 10 milhões de views de Shorts em 90 dias.
- TikTok Creator Rewards: 10 mil seguidores + 100 mil views em 30 dias, só vídeos com MAIS de 1 minuto.
  (O TikTok ainda é manual; se quiser, os números podem ir em `data/tiktok_manual.json`.)
- Quando um requisito for atingido, o relatório avisa exatamente onde aplicar (única coisa que precisa da sua conta).

**Cada vídeo** (antes de postar, dentro do QA e no passo 5.6 do pipeline):
- duração acima de 60 s (TikTok não paga vídeo de até 1 minuto); "Not financial advice." no YouTube e no TikTok;
- palavras que limitam anúncios no título/capa/gancho (violência, drogas, sexo, palavrão, suicídio, tragédia);
- promessa de dinheiro garantido ("guaranteed returns", "risk-free", "free money"...) — política de golpes;
- promover cripto/aposta/trading; limite de hashtags (mais de 15 = YouTube ignora todas), tags ≤ 500, CAIXA ALTA.

**O canal inteiro** (semanal):
- repetição = regra de "conteúdo inautêntico" do YouTube (ganchos, estruturas, molde de título, abertura da fala,
  trilha e visual: nenhum em mais de 25-40% dos vídeos de 30 dias);
- vídeos recusados/bloqueados pelo YouTube, canal "feito para crianças", aviso legal do canal, rótulo de IA do
  TikTok, só música própria e fontes livres, intervalo entre posts.

## Como ele manda consertar
- Problema que bloqueia um vídeo → o QA reprova e manda o agente certo refazer (Roteirista, Rei do SEO...).
- Padrão no canal → ordem de serviço em `data/orders.json`, que cada agente lê no próprio contexto
  (`python auditor.py brief --for scriptwriter|seo|video_creator|narrator|publisher|trend_hunter`).
- Causa raiz no código → o auditor corrige (ex.: 28/11 o Rei do SEO passou a exigir o aviso legal sempre, e o
  Narrador desacelera a voz se a narração ficar abaixo de 61 s).

## Comandos
```
python auditor.py run                 # auditoria completa (semanal, segunda 09:23 UTC)
python auditor.py check --date D      # checagem rápida dos vídeos de uma data
python auditor.py summary             # 2-4 linhas que entram no relatório diário do Gerente
python auditor.py orders [--all]      # ordens para os agentes
python test_offline.py                # testes
```
Relatórios: `data/reports/<data>.md`. Regras e números: `policy.py` (conferidos todo mês).
