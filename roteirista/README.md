# Roteirista (agente #2)

Pega as 5 pautas do dia do Caçador de Tendências e escreve 5 roteiros de narração em inglês, de 60 a 90 segundos (nunca menos de 60).

## Como funciona (sem API do Claude)
Quem escreve é uma sessão do Claude na sua assinatura (Claude Code ou sessão agendada), seguindo `SCRIPTWRITER.md`. O código Python não usa IA: só mostra o contexto, valida e salva.
1. `python cli.py context` mostra as regras, a próxima pauta do Caçador e o que evitar (hooks, estruturas e CTAs recentes).
2. A sessão pode perguntar ao Caçador (`ask-hunter`, até 3 por roteiro) ou pedir outra pauta (`replace`, até 2 por dia).
3. Escreve o roteiro em JSON, roda `check` (conta palavras, mede duração e similaridade) e corrige até passar.
4. `add` grava em `data/scripts/AAAA-MM-DD.json` (formato `DailyScripts` em `schema.py`) para o Narrador e o Criador de Vídeos, e atualiza `data/memory.json`.

`writer.py` é um modo alternativo com a API do Claude, que não está em uso.

## Regras implementadas
- **Duração:** 179 a 231 palavras (~64 a 83 s a 2,8 palavras/s). Margem de 4 s acima de 60 s.
- **Hook:** primeira frase de 1 a 3 s; 12 tipos de hook para alternar.
- **Retenção:** stakes logo após o hook, loop aberto que só fecha no final, re-hook a cada 12 a 20 s, payoff com uma lição prática.
- **Nunca repetir:** similaridade com roteiros antigos (texto ≥ 0,42 ou hook ≥ 0,35 = rejeitado), e no mesmo dia nenhum tipo de hook ou estrutura se repete. O prompt também mostra o que foi usado nos últimos 7 dias.
- **Estilo de história animada:** narração em forma de história ("This guy...", "Then..."), 1 a 3 personagens com visual fixo (`characters`), e cada parte descreve uma cena animada concreta para o Criador de Vídeos (quem, onde, fazendo o quê, com que emoção). Combinado com o agente 3.
- **CTA:** só quando faz sentido; comentário, seguir para parte 2, salvar, compartilhar ou nenhum. Nada de "like and subscribe".
- **Segurança para monetização:** sem promessa de dinheiro fácil, aviso "Not financial advice." quando o tema for investimento, dívida, impostos ou cripto, e lista de números para checar.

## Palpites para ajustar
- 2,8 palavras/s é palpite. Quando o Narrador gravar `../narrador/data/calibration.json`, o valor medido é usado automaticamente.
- Limites de similaridade (0,42 e 0,35) e a janela de 120 dias.

## Rodar
```
pip install pydantic
python cli.py status --date AAAA-MM-DD   # data de PUBLICAÇÃO (3 dias à frente)
python cli.py context --date AAAA-MM-DD  # próxima pauta + regras
python test_offline.py          # testes
```

`fixtures/example_script.json` é um exemplo de roteiro completo escrito à mão no padrão esperado.
