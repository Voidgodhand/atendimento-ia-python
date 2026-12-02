import asyncio
from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True)
class ParConversa:
    pergunta: str
    resposta: str


class RepositorioConversas:
    def __init__(self) -> None:
        self._conversas: dict[UUID, list[ParConversa]] = {}
        self._locks: dict[UUID, asyncio.Lock] = {}

    def existe(self, conversa_id: UUID) -> bool:
        return conversa_id in self._conversas

    def obter_lock(self, conversa_id: UUID) -> asyncio.Lock:
        if conversa_id not in self._locks:
            self._locks[conversa_id] = asyncio.Lock()
        return self._locks[conversa_id]

    def obter_historico(self, conversa_id: UUID) -> list[ParConversa]:
        pares = self._conversas.get(conversa_id, [])
        return list(pares[-5:])

    def adicionar(
        self,
        conversa_id: UUID,
        par: ParConversa,
    ) -> None:
        pares = self._conversas.setdefault(conversa_id, [])
        pares.append(par)
        if len(pares) > 5:
            del pares[:-5]
