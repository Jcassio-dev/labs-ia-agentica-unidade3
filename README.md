# Laboratórios da Unidade III

**Dupla:** José Cássio e Felipe Baraúna

Os três laboratórios avaliados da Unidade III da disciplina de IA Agêntica, feitos sobre os notebooks de [silvaan/agentic-ai](https://github.com/silvaan/agentic-ai/tree/main/labs). Como na unidade anterior, o domínio é o do nosso projeto, o [Assistente de Bancada](https://github.com/Jcassio-dev/assistente-bancada): montar circuitos com ESP32 e levá-los para uma placa.

| pasta | laboratório | o que tem |
|---|---|---|
| `lab05-supervisor/` | 05 - Supervisor ou Agente Único | assistente de ligação no ESP32 feito como agente único e como supervisor com pesquisador, projetista e revisor, comparados em 12 casos |
| `lab06-swarm/` | 06 - Swarm | balcão de uma loja com suporte, vendas e fabricação de placas, que transferem a conversa entre si, testado em 9 conversas |
| `lab07-debate-a2a/` | 07 - Debate A2A | engenharia, fabricação e compras, cada uma no próprio servidor A2A, debatendo se um projeto de placa vai para produção, em 7 casos |

Cada notebook está executado e tem a análise dos resultados no fim.

## Como rodar

Requisito: Python 3.12.

```bash
python3.12 -m venv .venv
.venv/bin/pip install langchain langgraph langgraph-swarm langchain-google-genai "a2a-sdk[http-server]" uvicorn \
    requests pandas python-dotenv chromadb==1.5.9 fastembed==0.9.1 jupyter
```

Crie um `.env` nesta pasta (ele fica fora do git):

```
MODELO=google_genai:gemini-3.5-flash-lite
GOOGLE_API_KEY=<sua chave>
```

Os notebooks rodam pelo Jupyter ou pelo `rodar.sh`, que executa um notebook no lugar e grava o log em `logs/`:

```bash
./rodar.sh lab05-supervisor "05 - Supervisor or Single Agent.ipynb"
```

O laboratório 05 usa o índice de datasheets do laboratório 01 da [Unidade II](https://github.com/Jcassio-dev/labs-ia-agentica-unidade2). Copie `lab01-rag/indice/` de lá para `lab05-supervisor/indice/`. O modelo de embedding (`intfloat/multilingual-e5-small`, cerca de 470 MB) é baixado para `lab05-supervisor/modelos/` na primeira execução. Nenhum dos dois está no repositório.

O laboratório 07 sobe os três servidores A2A sozinho, como subprocessos, nas portas 9201 a 9203, e os encerra na última célula.

## Modelo usado

Os laboratórios 05 e 06 foram executados com o `gemini-3.5-flash-lite`, no nível gratuito da API do Gemini. O nível gratuito limita cada modelo a 15 chamadas por minuto e 500 por dia. Por isso, todos os notebooks usam um `InMemoryRateLimiter`. Os dois laboratórios juntos gastaram a cota do dia, e o 07 foi executado com o `gemini-3.1-flash-lite`, que tem cota separada. Com esse modelo, a resposta estruturada via `ProviderStrategy` junto com ferramentas fazia o agente repetir a consulta sem nunca responder, então o 07 usa `ToolStrategy`. Rodar os três de novo leva cerca de uma hora e gasta perto de 500 chamadas.

## Resultados

### 05 - Supervisor ou Agente Único

| versão | acerto | chamadas ao modelo por caso | tokens por caso | segundos por caso |
|---|---|---|---|---|
| agente único | 11/12 | 2,6 | 3.678 | 17,7 |
| supervisor | 11/12 | 14,5 | 26.227 | 91,9 |

Na nota automática (checagem dos valores mais um modelo juiz), o resultado foi 12/12 contra 11/12. Na conferência à mão, duas notas foram corrigidas. O juiz aprovou uma resposta do supervisor que recomendava 33 Ω, quando o certo é 68 Ω, e reprovou outra que estava melhor que a nossa referência: o divisor que propusemos saturaria o ADC, e o pesquisador trouxe essa faixa do datasheet. O revisor nunca reprovou nada na avaliação, porque o projetista já desviava dos pinos proibidos mais conhecidos. Ele só mostrou valor num caso extra, ao reprovar o GPIO 4 (ADC2 com Wi-Fi), que o próprio pesquisador tinha classificado errado. Para produção, escolhemos o agente único: acerta o mesmo número de casos por um sétimo dos tokens.

### 06 - Swarm

Agente final certo e resultado certo em 8 das 9 conversas, com 0,89 handoff por conversa. As trocas de área entre turnos funcionaram em todas as conversas. A falha foi um pedido duplo no mesmo turno ("qual resistor e quero comprar 10"): o suporte respondeu a parte dele, escreveu que ia transferir e não chamou o handoff. A comparação de propagação de contexto mostrou que um handoff com resumo não reduz o que o destino recebe no `langgraph-swarm`, porque o canal de mensagens é um só para todos os agentes. Vendas recebeu 9 mensagens nas duas versões.

### 07 - Debate A2A

| decisão | acerto (6 casos com resposta) |
|---|---|
| votação da primeira rodada | 3/6 |
| debate até o consenso (máximo de 3 rodadas) | 6/6 |

O debate chegou ao consenso nos 7 casos, em 1 ou 2 rodadas (6 a 9 mensagens A2A). Nos casos em que só uma área tinha o fato decisivo (trilha abaixo do mínimo da fábrica, consumo da fita de LED), as outras mudaram de voto citando esse fato. Mas no caso em que o fato estava dividido entre compras e fabricação, o debate acertou pelo motivo errado. A engenharia somou o consumo das 5 placas, sendo que a regra é por placa, e as outras áreas aceitaram o argumento sem conferir. Em todas as divergências, quem reprovava manteve o voto, e o debate funcionou como "um veto basta".
