import os
from typing import Any

from starlette.applications import Starlette
from starlette.responses import JSONResponse
from starlette.routing import Route
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings

from app.knowledge.repositorio import ErroBaseConhecimento, RepositorioConhecimento


repositorio = RepositorioConhecimento(
    database_url=os.getenv(
        "DATABASE_URL",
        "postgresql://atendimento:atendimento_dev@db:5432/conhecimento",
    ),
    dimensoes=int(os.getenv("EMBEDDING_DIMENSOES", "1536")),
)
mcp = FastMCP(
    "Base de conhecimento",
    instructions="Busca chunks de conhecimento por similaridade vetorial.",
    stateless_http=True,
    json_response=True,
    streamable_http_path="/mcp",
    transport_security=TransportSecuritySettings(
        allowed_hosts=[
            "conhecimento:8001",
            "localhost:8001",
            "127.0.0.1:8001",
        ],
    ),
)


@mcp.tool()
async def buscar_chunks(
    embedding: list[float],
    limite: int = 3,
) -> dict[str, list[dict[str, Any]]]:
    """Retorna até três chunks mais semelhantes ao embedding informado."""
    try:
        trechos = await repositorio.buscar(embedding, limite)
    except ErroBaseConhecimento as exc:
        raise RuntimeError("banco de conhecimento indisponível") from exc

    return {
        "chunks": [
            {
                "id": trecho.id,
                "texto": trecho.texto,
                "origem": trecho.origem,
                "similaridade": trecho.similaridade,
            }
            for trecho in trechos
        ]
    }


async def health(_: Any) -> JSONResponse:
    try:
        await repositorio.verificar_saude()
    except ErroBaseConhecimento:
        return JSONResponse(
            {"status": "indisponivel"},
            status_code=503,
        )
    return JSONResponse({"status": "ok"})


app: Starlette = mcp.streamable_http_app()
app.routes.insert(0, Route("/health", health, methods=["GET"]))
