import math
from collections.abc import Sequence
from typing import Protocol

from openai import APIError, AsyncOpenAI

from app.services.erros import ErroAtendimento


class ProvedorEmbedding(Protocol):
    async def gerar(self, texto: str) -> list[float]: ...


class EmbeddingsOpenAI:
    def __init__(
        self,
        api_key: str,
        modelo: str,
        dimensoes: int,
    ) -> None:
        self._modelo = modelo
        self._dimensoes = dimensoes
        self._client = AsyncOpenAI(
            api_key=api_key,
            timeout=30.0,
            max_retries=0,
        )

    async def gerar(self, texto: str) -> list[float]:
        embeddings = await self.gerar_lote([texto])
        return embeddings[0]

    async def gerar_lote(self, textos: Sequence[str]) -> list[list[float]]:
        if not textos:
            return []

        try:
            resposta = await self._client.embeddings.create(
                model=self._modelo,
                input=list(textos),
                dimensions=self._dimensoes,
            )
        except (APIError, TimeoutError) as exc:
            raise ErroAtendimento from exc

        dados = sorted(resposta.data, key=lambda item: item.index)
        if len(dados) != len(textos):
            raise ErroAtendimento("quantidade de embeddings inválida")

        vetores: list[list[float]] = []
        for item in dados:
            vetor = [float(valor) for valor in item.embedding]
            if len(vetor) != self._dimensoes or not all(
                math.isfinite(valor) for valor in vetor
            ):
                raise ErroAtendimento("embedding inválido")
            vetores.append(vetor)
        return vetores
