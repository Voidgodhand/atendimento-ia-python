from uuid import UUID, uuid4

from app.knowledge.modelos import TrechoConhecimento
from app.repositories.conversas import ParConversa, RepositorioMemoria
from app.services.conhecimento import RecuperadorConhecimento
from app.services.embeddings import ProvedorEmbedding
from app.services.erros import ErroAtendimento
from app.services.provedores import ProvedorTexto


class ConversaNaoEncontrada(Exception):
    pass


class AtendimentoService:
    def __init__(
        self,
        repositorio: RepositorioMemoria,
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
        nome = nome.strip()
        lock = self.repositorio.obter_lock(nome)
        async with lock:
            if conversa_id is not None and not await (
                self.repositorio.existe_conversa(nome, conversa_id)
            ):
                raise ConversaNaoEncontrada

            historico = await self.repositorio.obter_historico(nome)
            if conversa_id is None:
                conversa_id = uuid4()
            resposta = await self._gerar(nome, mensagem, historico)
            await self.repositorio.adicionar(
                nome,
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
