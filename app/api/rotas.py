from fastapi import APIRouter, HTTPException, Request, status

from app.api.schemas import (
    AtendimentoRequest,
    AtendimentoResponse,
    ErrorResponse,
)
from app.services.atendimento import (
    AtendimentoService,
    ConversaNaoEncontrada,
)
from app.services.erros import ErroAtendimento


router = APIRouter()


def obter_servico(request: Request) -> AtendimentoService:
    return request.app.state.atendimento_service


@router.get("/health", tags=["Saúde"], summary="Verificar disponibilidade da API")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@router.post(
    "/api/v1/atendimentos",
    response_model=AtendimentoResponse,
    responses={
        404: {
            "model": ErrorResponse,
            "description": "Conversa não encontrada.",
        },
        422: {
            "model": ErrorResponse,
            "description": "Entrada inválida.",
        },
        503: {
            "model": ErrorResponse,
            "description": "Serviço de atendimento indisponível.",
        },
    },
    tags=["Atendimento"],
    summary="Iniciar ou continuar um atendimento",
)
async def atender(
    dados: AtendimentoRequest,
    request: Request,
) -> AtendimentoResponse:
    service = obter_servico(request)
    try:
        conversa_id, resposta = await service.atender(
            dados.nome,
            dados.mensagem,
            dados.conversa_id,
        )
    except ConversaNaoEncontrada as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversa não encontrada.",
        ) from exc
    except ErroAtendimento as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Serviço de atendimento temporariamente indisponível.",
        ) from exc

    return AtendimentoResponse(
        conversa_id=conversa_id,
        resposta=resposta,
        modo=service.provedor.modo,
    )
