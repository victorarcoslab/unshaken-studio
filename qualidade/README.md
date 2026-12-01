# Agente de Qualidade (agente 7)

Último portão antes do **Publicador**: confere cada vídeo do dia e só libera o que está certo. Tem autonomia para
reprovar e mandar o agente responsável refazer (máx. 2 refações por vídeo por dia, para o dia sempre terminar).
Roda depois do Criador de Vídeos + Rei do SEO (passo 5.5 do PIPELINE.md). Instruções da sessão: [QUALITY.md](QUALITY.md).

## O que confere (`checks.py`)
| Checagem | Quem refaz |
|---|---|
| Duração 60-90 s, 1080x1920, H.264/yuv420p, AAC, fps, tamanho | Criador de Vídeos (ou Roteirista se a fala passa do limite) |
| **A voz dentro do MP4 é a narração de hoje** (assinatura acústica x MP3 do Narrador, ~0,05 = outra fala, >0,3 = a mesma) | Criador de Vídeos |
| Vídeo mais novo que a narração, título = roteiro, usa o manifest de hoje (não teste/demo), segue o plano de cenas atual | Criador de Vídeos |
| Narração = texto do roteiro, narração de produção (não mock) | Narrador |
| Legendas = palavras faladas (≥95%), sincronia (mediana ≤150 ms, p95 ≤450 ms), zona segura, blocos curtos | Criador de Vídeos |
| Volume -14 LUFS ±1,5, pico ≤ -0,5 dBTP, sem buraco de silêncio na fala | Criador de Vídeos |
| Sem tela preta, imagem congelada, quadro corrompido, quadro liso | Criador de Vídeos |
| Sem arte provisória (placeholder) | bloqueado até haver cenas finais |
| SEO deste roteiro e deste arquivo, promessas ditas no vídeo, limites de tamanho, "Not financial advice." | Rei do SEO |
| **Anti-repetição** (monetização do YouTube): texto do roteiro, gancho, fórmula do título, combinação gancho+estrutura e imagens recicladas (hash dos quadros) x últimos 45 dias e slots anteriores do dia | Roteirista / Rei do SEO / Criador de Vídeos |
| **Revisão visual** das folhas de contato (1 quadro por tomada) e do SEO, e de **valor** (ensina algo concreto e útil, não é cópia de vídeo recente), feita pela sessão do Claude | Criador de Vídeos / Rei do SEO |

## Saída
- `data/qa/AAAA-MM-DD.json`: por slot `status` (`pass` / `needs_review` / `pending_review`), `sha256` do MP4 aprovado,
  motivos, quem refaz, ordem de refação e histórico. O Publicador só posta `pass` com o mesmo sha256.
- `data/qa/AAAA-MM-DD/slot-N.sheet-K.jpg`: folhas de contato para a revisão visual.
- `data/history.json`: impressão digital de cada vídeo (texto, gancho, molde do título, hashes dos quadros) para a anti-repetição.
- `data/feedback/<agente>.jsonl`: cada reprovação, para o agente corrigir a causa.

## Rodar
```
python qa.py check   --date 2026-11-27
python qa.py review  --date 2026-11-27
python qa.py verdict --date 2026-11-27 --slot 1 --visual fail --seo pass --value pass --bad-shots 0,4 --notes "..."
python qa.py fix     --date 2026-11-27 --run-auto
python qa.py status  --date 2026-11-27
python test_offline.py      # usa o vídeo demo; nada sai para a internet
```
Precisa só de ffmpeg, numpy e pillow (grátis, local). ~20 s por vídeo. Sem transcrição por IA: o download de
modelos de voz é bloqueado na nuvem, e a comparação acústica com o MP3 do Narrador é mais exata para pegar áudio errado.
