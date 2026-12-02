from uuid import UUID, uuid4

from app.knowledge.modelos import TrechoConhecimento
from app.repositories.conversas import ParConversa, RepositorioConversas
from app.services.conhecimento import RecuperadorConhecimento
from app.services.embeddings import ProvedorEmbedding
from app.services.erros import ErroAtendimento
from app.services.provedores import ProvedorTexto


class ConversaNaoEncontrada(Exception):
    pass


class AtendimentoService:
    def __init__(
        self,
        repositorio: RepositorioConversas,
        provedor: ProvedorTexto,
        embeddings: ProvedorEmbedding,
        conhecimento: RecuperadorConhecimento,
    ) -> None:
        self.repositorio = repositorio
        self.provedor = provedor
        self.embeddings = embeddings
        self.conhecimento = conhecimento

    async def atender(
        self,
        nome: str,
        mensagem: str,
        conversa_id: UUID | None,
    ) -> tuple[UUID, str]:
        if conversa_id is not None:
            if not self.repositorio.existe(conversa_id):
                raise ConversaNaoEncontrada

            lock = self.repositorio.obter_lock(conversa_id)
            async with lock:
                if not self.repositorio.existe(conversa_id):
                    raise ConversaNaoEncontrada
                historico = self.repositorio.obter_historico(conversa_id)
                resposta = await self._gerar(nome, mensagem, historico)
                self.repositorio.adicionar(
                    conversa_id,
                    ParConversa(pergunta=mensagem, resposta=resposta),
                )
                return conversa_id, resposta

        conversa_id = uuid4()
        resposta = await self._gerar(nome, mensagem, [])
        self.repositorio.adicionar(
            conversa_id,
            ParConversa(pergunta=mensagem, resposta=resposta),
        )
        return conversa_id, resposta

    async def _gerar(
        self,
        nome: str,
        mensagem: str,
        historico: list[ParConversa],
    ) -> str:
        embedding = await self.embeddings.gerar(mensagem)
        trechos: list[TrechoConhecimento] = await self.conhecimento.buscar(
            embedding,
            limite=3,
        )

        resposta = await self.provedor.gerar(
            nome,
            mensagem,
            historico,
            trechos,
        )

        if not isinstance(resposta, str) or not resposta.strip():
            raise ErroAtendimento("provedor retornou resposta vazia")
        return resposta.strip()
