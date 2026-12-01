# Rei do SEO (agente #5)

Pega cada vídeo pronto (o que a narração realmente fala, o que aparece na tela, o roteiro) e as tendências do
Caçador, e escreve o pacote de publicação de cada um para **YouTube Shorts** e **TikTok**: título, descrição,
tags, hashtags, legenda e texto da capa. Títulos muito chamativos, mas **nunca mentirosos**.

## Como funciona (sem API do Claude)
Quem escreve é uma sessão do Claude na assinatura, seguindo `SEO_KING.md`. O Python não usa IA:
1. `python seo_king.py context` mostra as regras, a fala do vídeo, as cenas, a pauta do Caçador, as hashtags em
   alta do dia, títulos de vídeos em alta sobre o mesmo assunto e tudo que já foi usado.
2. A sessão escreve o JSON (`SeoDraft` em `schema.py`) e roda `check`, corrige até passar, e `add` salva.
3. Saída: `data/seo/AAAA-MM-DD.json` (`DailySeo`), para o futuro agente que posta, e `AAAA-MM-DD.md` legível.

## O que o verificador garante
- **Nunca mente:** todo número do título, capa, legenda e descrição tem que estar na fala (entende "twenty-seven
  million", "thirty-three hundred", "$2.6B"...). Cada promessa vai em `claims` com a frase exata da narração
  que a sustenta. Clickbait enganoso ("guaranteed", "you won't believe", "risk-free"...) é proibido, e palavras
  fortes (secret, never, rich, quit...) só passam se a narração disser a mesma coisa. O aviso legal do roteiro
  ("Not financial advice.") vai junto na descrição e na legenda.
- **Vídeo certo:** se o áudio do Narrador não bate com o roteiro do dia, o pacote fica `needs_review` e o vídeo
  não deve ser postado.
- **Regras das plataformas:** título do YouTube até 100 (ideal 35-70), descrição com 2-4 hashtags no fim e
  #shorts, 6-15 tags até 500 caracteres; TikTok com palavra-chave na 1ª linha da legenda (o TikTok funciona como
  busca), 3-6 hashtags, capa de até 6 palavras.
- **Nunca repete:** título e capa comparados com os últimos 120 dias e com os outros vídeos do dia.

## Palpites para ajustar com dados reais
Faixas ideais de tamanho, número de hashtags e o limite de similaridade (0,72) em `config.py`. Quando o agente
que posta trouxer visualizações e CTR, dá para ajustar com base no que performou.

## Rodar
```
pip install pydantic
python seo_king.py status --date 2026-11-27
python seo_king.py context --date 2026-11-27
python test_offline.py
```
