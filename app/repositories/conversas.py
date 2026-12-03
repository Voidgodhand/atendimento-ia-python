import asyncio
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Protocol
from uuid import UUID

from pymongo import DESCENDING, AsyncMongoClient
from pymongo.errors import PyMongoError

from app.services.erros import ErroAtendimento


@dataclass(frozen=True)
class ParConversa:
    pergunta: str
    resposta: str


class RepositorioMemoria(Protocol):
    def obter_lock(self, nome: str) -> asyncio.Lock: ...

    async def existe_conversa(self, nome: str, conversa_id: UUID) -> bool: ...

    async def obter_historico(self, nome: str) -> list[ParConversa]: ...

    async def adicionar(
        self,
        nome: str,
        conversa_id: UUID,
        par: ParConversa,
    ) -> None: ...

    async def fechar(self) -> None: ...


class RepositorioConversas:
    def __init__(
        self,
        url: str,
        banco: str,
        colecao: str,
    ) -> None:
        self._cliente = AsyncMongoClient(
            url,
            serverSelectionTimeoutMS=5_000,
            connectTimeoutMS=5_000,
        )
        self._colecao = self._cliente[banco][colecao]
        self._locks: dict[str, asyncio.Lock] = {}
        self._lock_indices = asyncio.Lock()
        self._indices_prontos = False

    def obter_lock(self, nome: str) -> asyncio.Lock:
        if nome not in self._locks:
            self._locks[nome] = asyncio.Lock()
        return self._locks[nome]

    async def inicializar(self) -> None:
        if self._indices_prontos:
            return

        async with self._lock_indices:
            if self._indices_prontos:
                return
            try:
                await self._colecao.create_index(
                    [("nome", 1), ("criada_em", DESCENDING), ("_id", DESCENDING)],
                    name="nome_data_id",
                )
                await self._colecao.create_index(
                    [("conversa_id", 1), ("nome", 1)],
                    name="conversa_nome",
                )
            except PyMongoError as exc:
                raise ErroAtendimento(
                    "não foi possível inicializar a memória MongoDB"
                ) from exc
            self._indices_prontos = True

    async def existe_conversa(self, nome: str, conversa_id: UUID) -> bool:
        await self.inicializar()
        try:
            documento = await self._colecao.find_one(
                {
                    "nome": nome,
                    "conversa_id": str(conversa_id),
                },
                projection={"_id": 1},
            )
        except PyMongoError as exc:
            raise ErroAtendimento(
                "não foi possível consultar a conversa no MongoDB"
            ) from exc
        return documento is not None

    async def obter_historico(self, nome: str) -> list[ParConversa]:
        await self.inicializar()
        try:
            cursor = (
                self._colecao.find(
                    {"nome": nome},
                    projection={"pergunta": 1, "resposta": 1},
                )
                .sort(
                    [
                        ("criada_em", DESCENDING),
                        ("_id", DESCENDING),
                    ]
                )
                .limit(5)
            )
            documentos = await cursor.to_list(length=5)
        except PyMongoError as exc:
            raise ErroAtendimento(
                "não foi possível recuperar a memória no MongoDB"
            ) from exc

        documentos.reverse()
        historico: list[ParConversa] = []
        for documento in documentos:
            pergunta = documento.get("pergunta")
            resposta = documento.get("resposta")
            if not isinstance(pergunta, str) or not isinstance(resposta, str):
                raise ErroAtendimento(
                    "interação inválida armazenada no MongoDB"
                )
            historico.append(ParConversa(pergunta, resposta))
        return historico

    async def adicionar(
        self,
        nome: str,
        conversa_id: UUID,
        par: ParConversa,
    ) -> None:
        await self.inicializar()
        documento: dict[str, Any] = {
            "nome": nome,
            "conversa_id": str(conversa_id),
            "pergunta": par.pergunta,
            "resposta": par.resposta,
            "criada_em": datetime.now(timezone.utc),
        }
        try:
            await self._colecao.insert_one(documento)
        except PyMongoError as exc:
            raise ErroAtendimento(
                "não foi possível persistir a interação no MongoDB"
            ) from exc

    async def fechar(self) -> None:
        await self._cliente.close()
