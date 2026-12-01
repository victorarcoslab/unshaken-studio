# Analista de Desempenho (agente 7)

Mede cada vídeo postado e diz ao **Roteirista**, ao **Rei do SEO**, ao **Caçador de Tendências** (e ao Criador de
Vídeos) o que funcionou e o que não funcionou. Roda na nuvem, sem API do Claude e sem credencial nova: usa a
autorização do YouTube que o Publicador já tem.

## O que ele mede (por vídeo)
- **Views em 24 h** comparadas com a média recente do canal (mesma régua do Publicador, então crescimento do canal não engana).
- **% médio assistido**, **curva de retenção** segundo a segundo, **quantos ainda assistem aos 3 s** (força do gancho).
- **Views engajadas / views** (o YouTube conta toda abertura como view; as engajadas são as que não arrastaram logo):
  é o melhor sinal de "arrastou pra cima" que a API oferece.
- Likes, comentários, compartilhamentos, inscritos ganhos por 1.000 views, e **% das views que veio da busca**.
- TikTok (via Zernio, medido pelo Publicador): views, likes, comentários, compartilhamentos, segundos assistidos em média
  (vira % assistido) e % que viu até o fim.
- Vídeo com 5 views ou menos em 24 h conta como "não entregue" (problema de distribuição, não de conteúdo): aparece no
  relatório mas fica fora do aprendizado.

## O que ele cruza
Tipo de gancho, estrutura, CTA, duração, tamanho do gancho, número no gancho, tema (categoria), formato, nota da
tendência, fonte da tendência, título (tamanho, número, $, pergunta, "you"), palavra-chave, quantidade de tags,
cada hashtag, texto da capa, ritmo de cortes, música, horário.

## Como decide
Uma regressão (ridge bayesiana) mede **todas as escolhas ao mesmo tempo**, para que um tema forte não faça um
gancho fraco parecer bom. Só diz "funciona"/"não funciona" com 8+ vídeos daquele valor e 95% de certeza; abaixo
disso é "pista" ou "testar mais". Simulação (`python analyst.py simulate --n 150`): com ~150 posts acerta ~92% dos
veredictos; com menos de ~40 posts não dá veredicto (de propósito, para não ensinar coisa errada aos agentes).
Views mandam (é o que paga); retenção e engajamento desempatam.

Ele também acha **onde as pessoas saíram**: quedas anormais da curva, com as palavras que estavam sendo ditas
naquele segundo e o trecho do roteiro (gancho, setup, re-hook, corpo, payoff, CTA).

Por cima dos números, uma sessão do Claude lê o dossiê e escreve notas com "por quê" e "o que mudar" (ANALYST.md).

## O que os outros agentes recebem
`data/learnings.json` (formato fixo, versão 1.0), uma seção por agente:
`prefer`, `avoid`, `explore` (pouco testado: testar de propósito), `findings` (efeitos medidos), `leaning`,
`tradeoffs`, `notes` (da sessão), e extras: retenção por trecho e quedas com as palavras (Roteirista),
hashtags fortes/fracas e % de busca (Rei do SEO), `category_weights` e se a nota de tendência prevê views (Caçador).
Cada agente imprime o resumo no seu `context`: `python ../analista-de-desempenho/analyst.py brief --for scriptwriter`
(ou `seo_king`, `trend_hunter`, `video_creator`). Perguntas diretas: `analyst.py lookup hook_type contrarian`,
`analyst.py video 2026-12-03/slot-2/youtube`.

## Rodar
```
python analyst.py run            # passo 0 do PIPELINE.md
python analyst.py context        # dossiê para a sessão
python analyst.py status
python test_offline.py           # teste ponta a ponta sem internet
```
Relatório em português para o the owner: `data/reports/AAAA-MM-DD.md`.
