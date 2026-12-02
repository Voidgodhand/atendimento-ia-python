import json
from collections.abc import Sequence
from typing import Protocol

from httpx import AsyncClient, HTTPError, Timeout
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from mcp.shared.exceptions import McpError
from mcp.types import TextContent

from app.knowledge.modelos import TrechoConhecimento
from app.services.erros import ErroAtendimento


class RecuperadorConhecimento(Protocol):
    async def buscar(
        self,
        embedding: Sequence[float],
        limite: int = 3,
    ) -> list[TrechoConhecimento]: ...


def _falha_de_transporte(exc: BaseException) -> bool:
    if isinstance(exc, ExceptionGroup):
        return all(_falha_de_transporte(item) for item in exc.exceptions)
    return isinstance(exc, (HTTPError, McpError, TimeoutError, OSError))


class ClienteConhecimentoMCP:
    def __init__(self, url: str) -> None:
        self._url = url

    async def buscar(
        self,
        embedding: Sequence[float],
        limite: int = 3,
    ) -> list[TrechoConhecimento]:
        if not 1 <= limite <= 3:
            raise ValueError("limite deve estar entre 1 e 3")

        try:
            async with AsyncClient(
                timeout=Timeout(30, connect=10),
            ) as http_client:
                async with streamable_http_client(
                    self._url,
                    http_client=http_client,
                ) as (read_stream, write_stream, _):
                    async with ClientSession(read_stream, write_stream) as sessao:
                        await sessao.initialize()
                        resultado = await sessao.call_tool(
                            "buscar_chunks",
                            {
                                "embedding": list(embedding),
                                "limite": limite,
                            },
                        )
        except (HTTPError, McpError, TimeoutError, OSError) as exc:
            raise ErroAtendimento from exc
        except ExceptionGroup as exc:
            if not _falha_de_transporte(exc):
                raise
            raise ErroAtendimento from exc

        if resultado.isError:
            raise ErroAtendimento("falha na ferramenta MCP de conhecimento")

        payload = resultado.structuredContent
        if payload is None:
            textos = [
                item.text
                for item in resultado.content
                if isinstance(item, TextContent)
            ]
            if len(textos) != 1:
                raise ErroAtendimento("resposta MCP inválida")
            try:
                payload = json.loads(textos[0])
            except json.JSONDecodeError as exc:
                raise ErroAtendimento("resposta MCP inválida") from exc

        if not isinstance(payload, dict) or not isinstance(
            payload.get("chunks"),
            list,
        ):
            raise ErroAtendimento("resposta MCP inválida")

        chunks: list[TrechoConhecimento] = []
        for item in payload["chunks"]:
            if not isinstance(item, dict):
                raise ErroAtendimento("chunk MCP inválido")
            identificador = item.get("id")
            texto = item.get("texto")
            origem = item.get("origem")
            similaridade = item.get("similaridade")
            if (
                not isinstance(identificador, str)
                or not identificador
                or not isinstance(texto, str)
                or not texto
                or not isinstance(origem, str)
                or not origem
            ):
                raise ErroAtendimento("chunk MCP inválido")
            if not isinstance(similaridade, (int, float)):
                raise ErroAtendimento("similaridade MCP inválida")
            chunks.append(
                TrechoConhecimento(
                    id=identificador,
                    texto=texto,
                    origem=origem,
                    similaridade=float(similaridade),
                )
            )

        if len(chunks) > limite:
            raise ErroAtendimento("a busca MCP excedeu o limite solicitado")
        return chunks
