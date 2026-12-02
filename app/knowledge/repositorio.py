import math
from collections.abc import Sequence

import psycopg
from psycopg.rows import dict_row

from app.knowledge.modelos import TrechoConhecimento


class ErroBaseConhecimento(Exception):
    pass


class RepositorioConhecimento:
    def __init__(self, database_url: str, dimensoes: int = 1536) -> None:
        self._database_url = database_url
        self._dimensoes = dimensoes

    async def verificar_saude(self) -> None:
        try:
            async with await psycopg.AsyncConnection.connect(
                self._database_url,
                connect_timeout=5,
            ) as conexao:
                await conexao.execute("SELECT 1")
        except psycopg.Error as exc:
            raise ErroBaseConhecimento from exc

    async def buscar(
        self,
        embedding: Sequence[float],
        limite: int = 3,
    ) -> list[TrechoConhecimento]:
        vetor = self._serializar_embedding(embedding)
        if not 1 <= limite <= 3:
            raise ValueError("limite deve estar entre 1 e 3")

        consulta = """
            SELECT id, texto, origem,
                   1 - (embedding <=> %s::vector) AS similaridade
            FROM chunks_conhecimento
            ORDER BY embedding <=> %s::vector
            LIMIT %s
        """
        try:
            async with await psycopg.AsyncConnection.connect(
                self._database_url,
                connect_timeout=5,
            ) as conexao:
                async with conexao.cursor(row_factory=dict_row) as cursor:
                    await cursor.execute(
                        consulta,
                        (vetor, vetor, limite),
                    )
                    linhas = await cursor.fetchall()
        except psycopg.Error as exc:
            raise ErroBaseConhecimento from exc

        return [
            TrechoConhecimento(
                id=str(linha["id"]),
                texto=str(linha["texto"]),
                origem=str(linha["origem"]),
                similaridade=float(linha["similaridade"]),
            )
            for linha in linhas
        ]

    def _serializar_embedding(self, embedding: Sequence[float]) -> str:
        if len(embedding) != self._dimensoes:
            raise ValueError(
                f"embedding deve conter exatamente {self._dimensoes} valores"
            )
        if not all(math.isfinite(valor) for valor in embedding):
            raise ValueError("embedding contém valores não finitos")
        return "[" + ",".join(repr(float(valor)) for valor in embedding) + "]"

    async def substituir_origem(
        self,
        origem: str,
        trechos: Sequence[TrechoConhecimento],
        embeddings: Sequence[Sequence[float]],
    ) -> None:
        if len(trechos) != len(embeddings):
            raise ValueError("cada trecho deve possuir um embedding")

        valores = [
            (
                trecho.id,
                trecho.texto,
                origem,
                self._serializar_embedding(embedding),
            )
            for trecho, embedding in zip(trechos, embeddings, strict=True)
        ]
        try:
            async with await psycopg.AsyncConnection.connect(
                self._database_url,
                connect_timeout=5,
            ) as conexao:
                async with conexao.transaction():
                    await conexao.execute(
                        "DELETE FROM chunks_conhecimento WHERE origem = %s",
                        (origem,),
                    )
                    if valores:
                        async with conexao.cursor() as cursor:
                            await cursor.executemany(
                                """
                                INSERT INTO chunks_conhecimento
                                    (id, texto, origem, embedding)
                                VALUES (%s, %s, %s, %s::vector)
                                """,
                                valores,
                            )
        except psycopg.Error as exc:
            raise ErroBaseConhecimento from exc
