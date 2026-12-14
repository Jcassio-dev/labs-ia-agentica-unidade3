import os

import uvicorn
from a2a.helpers import new_data_part, new_task_from_user_message, new_text_part
from a2a.server.agent_execution import AgentExecutor, RequestContext
from a2a.server.events import EventQueue
from a2a.server.request_handlers import DefaultRequestHandler
from a2a.server.routes import create_agent_card_routes, create_jsonrpc_routes
from a2a.server.tasks import InMemoryTaskStore, TaskUpdater
from a2a.types import AgentCapabilities, AgentCard, AgentInterface, AgentSkill
from starlette.applications import Starlette

from agentes_debate import PERFIL, PERFIS, reply

PORT = int(os.environ["PORT"])
URL = f"http://127.0.0.1:{PORT}"


class DebateExecutor(AgentExecutor):
    async def execute(self, context: RequestContext, event_queue: EventQueue):
        task = context.current_task
        if task is None:
            task = new_task_from_user_message(context.message)
            await event_queue.enqueue_event(task)
        updater = TaskUpdater(event_queue, task.id, task.context_id)

        texto = context.get_user_input()
        if texto.strip() == "ENCERRAR":
            await updater.complete()
            return

        await updater.start_work()
        try:
            parecer = await reply(texto, thread_id=task.id)
        except Exception as error:
            await updater.failed(updater.new_agent_message([new_text_part(f"Erro no agente: {error}")]))
            return
        resposta = updater.new_agent_message([new_text_part(parecer["justificativa"]),
                                              new_data_part({"veredito": parecer["veredito"]})])
        # A tarefa espera a próxima rodada; só o ENCERRAR do coordenador a conclui
        await updater.requires_input(resposta)

    async def cancel(self, context: RequestContext, event_queue: EventQueue):
        await TaskUpdater(event_queue, context.task_id, context.context_id).cancel()


perfil = PERFIS[PERFIL]
card = AgentCard(
    name=perfil["nome"],
    description=perfil["descricao"] + " Dá parecer aprovar ou reprovar e debate com outros pareceres.",
    version="1.0.0",
    skills=[AgentSkill(id=f"parecer_{PERFIL}", name=f"Parecer de {perfil['nome'].lower()}", description=perfil["descricao"],
                       tags=["parecer", "esp32", PERFIL], examples=["Projeto: 5 placas com esp32 devkitc e mpu6050, prazo de 8 dias úteis."])],
    supported_interfaces=[AgentInterface(protocol_binding="JSONRPC", url=URL, protocol_version="1.0")],
    capabilities=AgentCapabilities(streaming=False),
    default_input_modes=["text/plain"],
    default_output_modes=["text/plain", "application/json"],
)
handler = DefaultRequestHandler(agent_executor=DebateExecutor(), task_store=InMemoryTaskStore(), agent_card=card)
app = Starlette(routes=create_agent_card_routes(card) + create_jsonrpc_routes(handler, "/"))

if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=PORT, log_level="warning")
