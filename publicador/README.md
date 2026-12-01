# Publicador (agente 6)

Pega cada vídeo pronto do **Criador de Vídeos** com o pacote do **Rei do SEO** e posta no **YouTube Shorts** e no
**TikTok** nos melhores horários, que ele mesmo descobre testando.

## Como escolhe os horários
- Candidatos: 7h às 23h no horário de Nova York (público dos EUA), no máximo 1 post por hora por plataforma.
- Cada post é um teste: mede as visualizações perto de 24 h depois e compara com a mediana dos 15 posts anteriores
  do canal (assim um tema bom ou o canal crescendo não enganam o teste).
- Thompson sampling: horários pouco testados ainda são sorteados de vez em quando; os que vão bem passam a ser
  escolhidos quase sempre. Horas vizinhas se ajudam (±1 h conta meio). Com dados suficientes, separa fim de semana.
- YouTube e TikTok aprendem separados. Palpite inicial fraco (almoço e 19h-21h), que os dados substituem.
- Retenção (YouTube Analytics) é guardada e aparece no status, mas o horário é escolhido por visualizações.
- Simulação (`python publisher.py simulate --days 90`): com ruído realista, depois de ~2-3 meses ele posta perto
  do melhor possível; no primeiro mês ainda está explorando bastante.

## Segurança
Nunca posta sem o "pass" do **Agente de Qualidade** (`qualidade/`) para aquele arquivo exato, nunca posta vídeo ou SEO `needs_review`, nunca posta o mesmo arquivo duas vezes, nunca posta se o SEO não bate com
o vídeo (título do roteiro diferente) ou se a duração está fora do limite de Shorts. Tudo fica em `data/posts.json`.

## Rodar
```
python publisher.py run --date 2026-11-27   # passo 6 do PIPELINE.md
python publisher.py tick                    # a cada 4 h (TikTok na hora + medições)
python publisher.py status --date 2026-11-27
python test_offline.py                      # nada sai para a internet
```

## Autorizar o YouTube (uma vez, feito pelo the owner)
Projeto separado do Caçador de Tendências de propósito (cotas independentes). Uploads usam um balde próprio de
100 por dia (1 unidade cada), segundo o YouTube em 27/11/2026.
1. https://console.cloud.google.com/projectcreate → nome `publisher-project` → Criar.
2. Com esse projeto selecionado, ativar as duas APIs:
   https://console.cloud.google.com/apis/library/youtube.googleapis.com e
   https://console.cloud.google.com/apis/library/youtubeanalytics.googleapis.com
3. https://console.cloud.google.com/auth/overview → Começar: nome do app `the publisher app`, seu e-mail, público
   **Externo**, seu e-mail de contato → Criar. Depois em **Público**, clicar **Publicar app** (em produção). Sem isso
   a autorização vence a cada 7 dias.
4. https://console.cloud.google.com/auth/clients → Criar cliente → tipo **App para computador** → Criar →
   **Baixar JSON** e mandar o arquivo na conversa.
5. O agente devolve um link. Abrir logado na conta Google do canal, clicar "Avançado" → "Acessar the publisher app"
   → marcar tudo → Continuar. A página final vai dar erro "localhost recusou a conexão": é normal. Copiar o endereço
   inteiro da barra e colar na conversa. (`python publisher.py auth youtube-code "<endereço>"`)
6. **Auditoria do YouTube**: o YouTube respondeu (27/11/2026) que não é necessária para uploads públicos, e um
   upload de teste não listado ficou não listado depois do processamento (não travou). Formulário: https://support.google.com/youtube/contact/yt_api_form
   (texto pronto em `AUDITORIA.md`). Até aprovar, o agente sobe e agenda, mas o vídeo fica privado; o status avisa.

## TikTok (pronto, desligado até existir a conta)
1. Criar a conta TikTok (de preferência Business) e um app em https://developers.tiktok.com/ com os produtos
   **Login Kit** e **Content Posting API** (Direct Post ligado), escopos `user.info.basic,video.publish,video.list`,
   e um redirect URI (qualquer página sua; padrão `https://www.example.com/tiktok-callback`, ou `TIKTOK_REDIRECT_URI`).
2. Pôr `TIKTOK_CLIENT_KEY` e `TIKTOK_CLIENT_SECRET` em `publicador/.env`.
3. `python publisher.py auth tiktok-url` → abrir, aprovar, colar o endereço final em `auth tiktok-code "<endereço>"`.
4. Enquanto o TikTok não auditar o app, a API só deixa postar como privado (SELF_ONLY): o agente posta assim e avisa.
   Pedir a auditoria do Direct Post no portal do app.
O TikTok não agenda pela API: o post sai no primeiro `tick` depois do horário escolhido (hoje a cada 4 h). Quando o
TikTok for ligado, passar o `tick` para a cada hora para o teste de horário ficar preciso.

## Arquivos
`publisher.py` (comandos), `scheduler.py` (aprendizado), `platforms/youtube.py`, `platforms/tiktok.py`,
`config.py` (todos os ajustes), `.env` (credenciais, nunca compartilhar), `data/posts.json` (histórico e medições).
