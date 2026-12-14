import os
from typing import Literal

from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain.agents.structured_output import ToolStrategy
from langchain.chat_models import init_chat_model
from langchain.tools import tool
from langchain_core.rate_limiters import InMemoryRateLimiter
from langgraph.checkpoint.memory import InMemorySaver
from pydantic import BaseModel, Field

load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".env"))

# Três processos dividem a cota de 15 chamadas por minuto do nível gratuito: cada um fica com cerca de 4
LIMITADOR = InMemoryRateLimiter(requests_per_second=0.07, check_every_n_seconds=0.5, max_bucket_size=1)
# Os labs 5 e 6 usaram o gemini-3.5-flash-lite e gastaram a cota diária dele (500 chamadas por modelo)
model = init_chat_model("google_genai:gemini-3.1-flash-lite", temperature=0,
                        max_retries=4, timeout=90, rate_limiter=LIMITADOR)


class Parecer(BaseModel):
    justificativa: str = Field(description="Os fatos da sua área e dos colegas que levam ao veredito, com os números")
    veredito: Literal["aprovar", "reprovar"]


# ---------- engenharia: consumo medido na bancada ----------
CONSUMO_MA = {"esp32 devkitc": 240, "servo sg90": 650, "display ssd1306": 20, "sensor dht22": 2, "sensor hc-sr04": 15,
              "fita ws2812 30 leds": 1800, "rele 5v": 80, "mpu6050": 4}
FONTE_MA = 1000


@tool
def consumo_medido(componentes: list[str]) -> dict:
    """Soma o pico de consumo medido na bancada (mA) dos componentes de UMA placa e compara com a fonte de 1000 mA.
    Nomes: esp32 devkitc, servo sg90, display ssd1306, sensor dht22, sensor hc-sr04, fita ws2812 30 leds, rele 5v, mpu6050."""
    desconhecidos = [c for c in componentes if c not in CONSUMO_MA]
    total = sum(CONSUMO_MA.get(c, 0) for c in componentes)
    return {"por_componente": {c: CONSUMO_MA.get(c) for c in componentes}, "total_ma": total, "fonte_ma": FONTE_MA,
            "cabe": total <= FONTE_MA, "margem_ma": FONTE_MA - total, "sem_medicao": desconhecidos}


# ---------- fabricacao: regras e prazo da PlacaJá ----------
@tool
def regras_fabrica() -> dict:
    """Regras da fábrica PlacaJá: trilha e furo mínimos e prazo de fabricação em dias úteis, contado depois que as peças chegam."""
    return {"trilha_minima_mm": 0.15, "furo_minimo_mm": 0.3, "prazo_fabricacao_dias_uteis": 6, "camadas": [1, 2, 4]}


# ---------- compras: estoque e reposição ----------
ESTOQUE = {"esp32 devkitc": (12, 3), "servo sg90": (5, 5), "display ssd1306": (30, 3), "sensor dht22": (8, 5),
           "sensor hc-sr04": (0, 12), "fita ws2812 30 leds": (2, 7), "rele 5v": (40, 3), "mpu6050": (0, 4)}


@tool
def estoque(componente: str, quantidade: int) -> dict:
    """Estoque de uma peça e, se faltar, o prazo de reposição em dias úteis.
    Nomes: esp32 devkitc, servo sg90, display ssd1306, sensor dht22, sensor hc-sr04, fita ws2812 30 leds, rele 5v, mpu6050."""
    if componente not in ESTOQUE:
        return {"componente": componente, "erro": "peça fora do cadastro"}
    disponivel, reposicao = ESTOQUE[componente]
    falta = max(0, quantidade - disponivel)
    return {"componente": componente, "em_estoque": disponivel, "falta": falta,
            "dias_ate_ter_tudo": reposicao if falta else 0}


REGRA_DEBATE = (
    "Na primeira mensagem você recebe o projeto. Use a sua ferramenta e dê o seu parecer pela sua área. "
    "Nas rodadas seguintes você recebe os pareceres dos colegas: leve em conta os fatos que eles trouxeram e que você "
    "não tinha, mude o veredito só por um fato novo, nunca só porque a maioria pensa diferente, e diga qual fato usou. "
    "Escreva a justificativa com os números. Responda em português.")

PERFIS = {
    "engenharia": {
        "nome": "Engenharia elétrica", "ferramentas": [consumo_medido],
        "descricao": "Avalia se o consumo de cada placa cabe na fonte da bancada, a partir de medições próprias.",
        "sistema": "Você é a engenharia elétrica da bancada. Sua área: o consumo de uma placa precisa caber na fonte. "
                   "Some o consumo com consumo_medido. "},
    "fabricacao": {
        "nome": "Fabricação de placas", "ferramentas": [regras_fabrica],
        "descricao": "Avalia se o projeto respeita as regras da fábrica e quanto tempo a fabricação leva.",
        "sistema": "Você é a fabricação de placas. Sua área: trilhas e furos dentro das regras da fábrica e a placa pronta no "
                   "prazo do cliente, contando que a fabricação só começa quando todas as peças chegaram. "
                   "Consulte regras_fabrica. "},
    "compras": {
        "nome": "Compras", "ferramentas": [estoque],
        "descricao": "Avalia se todas as peças estão disponíveis, e em quanto tempo, para a quantidade pedida.",
        "sistema": "Você é compras. Sua área: ter todas as peças na quantidade pedida a tempo. Consulte estoque para cada "
                   "peça, multiplicando pela quantidade de placas. "},
}


# Com o gemini-3.1-flash-lite, ProviderStrategy junto com ferramentas fazia o agente repetir a consulta sem nunca
# responder. Com ToolStrategy, o parecer vira uma ferramenta a mais, e o agente termina ao chamá-la.
def criar_agente(perfil):
    p = PERFIS[perfil]
    return create_agent(model, tools=p["ferramentas"], system_prompt=p["sistema"] + REGRA_DEBATE,
                        response_format=ToolStrategy(Parecer), checkpointer=InMemorySaver())


PERFIL = os.environ.get("PERFIL", "engenharia")
agente = criar_agente(PERFIL)


async def reply(text: str, thread_id: str) -> dict:
    """Responde uma rodada do debate e devolve o parecer, com justificativa e veredito."""
    config = {"configurable": {"thread_id": thread_id}, "recursion_limit": 12}
    result = await agente.ainvoke({"messages": [{"role": "user", "content": text}]}, config)
    return result["structured_response"].model_dump()
