import asyncio
from typing import Literal
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient

from app.config import Configuracao
from app.knowledge.modelos import TrechoConhecimento
from app.main import create_app
from app.repositories.conversas import ParConversa
from app.services.atendimento import AtendimentoService
from app.services.erros import ErroAtendimento
from app.services.provedores import ProvedorOpenAI


class RepositorioEmMemoria:
    def __init__(self):
        self.interacoes: list[tuple[str, UUID, ParConversa]] = []
        self.falha: str | None = None
        self._locks = {}

    def obter_lock(self, nome):
        if nome not in self._locks:
            self._locks[nome] = asyncio.Lock()
        return self._locks[nome]

    async def existe_conversa(self, nome, conversa_id):
        if self.falha == "leitura":
            raise ErroAtendimento("falha simulada de leitura")
        return any(
            nome_registrado == nome
            and id_registrado == conversa_id
            for nome_registrado, id_registrado, _ in self.interacoes
        )

    async def obter_historico(self, nome):
        if self.falha == "leitura":
            raise ErroAtendimento("falha simulada de leitura")
        interacoes = [
            par
            for nome_registrado, _, par in self.interacoes
            if nome_registrado == nome
        ]
        return interacoes[-5:]

    async def adicionar(self, nome, conversa_id, par):
        if self.falha == "gravacao":
            raise ErroAtendimento("falha simulada de gravação")
        self.interacoes.append((nome, conversa_id, par))

    async def fechar(self):
        return None


class ProvedorFalha:
    modo: Literal["openai"] = "openai"

    async def gerar(self, nome, mensagem, historico, trechos):
        del nome, mensagem, historico, trechos
        raise ErroAtendimento


class ProvedorCaptura:
    modo: Literal["openai"] = "openai"

    def __init__(self):
        self.chamadas = []

    async def gerar(self, nome, mensagem, historico, trechos):
        chamada = (nome, mensagem, list(historico), list(trechos))
        self.chamadas.append(chamada)
        return f"Resposta {len(self.chamadas)}"


class EmbeddingsCaptura:
    def __init__(self, eventos, deve_falhar=False):
        self.eventos = eventos
        self.deve_falhar = deve_falhar

    async def gerar(self, texto):
        self.eventos.append(("embedding", texto))
        if self.deve_falhar:
            raise ErroAtendimento
        return [0.1, 0.2]


class ConhecimentoCaptura:
    def __init__(self, eventos, deve_falhar=False, trechos=None):
        self.eventos = eventos
        self.deve_falhar = deve_falhar
        self.trechos = trechos or []

    async def buscar(self, embedding, limite=3):
        self.eventos.append(("busca", embedding, limite))
        if self.deve_falhar:
            raise ErroAtendimento
        return self.trechos


def criar_app_teste(
    provedor=None,
    repositorio=None,
    embeddings=None,
    conhecimento=None,
):
    repositorio = repositorio if repositorio is not None else RepositorioEmMemoria()
    app = create_app(
        Configuracao(
            ia_modo="openai",
            openai_api_key="test-key",
            openai_modelo="test-model",
        ),
        repositorio=repositorio,
    )
    eventos = []
    app.state.atendimento_service = AtendimentoService(
        repositorio,
        provedor if provedor is not None else ProvedorCaptura(),
        embeddings if embeddings is not None else EmbeddingsCaptura(eventos),
        conhecimento
        if conhecimento is not None
        else ConhecimentoCaptura(eventos),
    )
    return app


def test_openapi_descreve_atendimento_identificado():
    with TestClient(criar_app_teste()) as client:
        schema = client.get("/openapi.json").json()

    operation = schema["paths"]["/api/v1/atendimentos"]["post"]
    request_schema = schema["components"]["schemas"]["AtendimentoRequest"]
    assert operation["responses"]["200"]
    assert operation["responses"]["404"]
    assert operation["responses"]["422"]
    assert operation["responses"]["503"]
    assert "nome" in request_schema["required"]
    assert "mensagem" in request_schema["required"]


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"nome": "Ana"},
        {"mensagem": "O que e REST?"},
        {"nome": "", "mensagem": "O que e REST?"},
        {"nome": "   ", "mensagem": "O que e REST?"},
        {"nome": 123, "mensagem": "O que e REST?"},
        {"nome": "A" * 121, "mensagem": "O que e REST?"},
        {"nome": "Ana", "mensagem": ""},
        {"nome": "Ana", "mensagem": "   "},
        {"nome": "Ana", "mensagem": 123},
        {"nome": "Ana", "mensagem": "a" * 2001},
        {
            "nome": "Ana",
            "mensagem": "ok",
            "conversa_id": "uuid-invalido",
        },
    ],
)
def test_entrada_invalida_retorna_422(payload):
    with TestClient(criar_app_teste()) as client:
        response = client.post("/api/v1/atendimentos", json=payload)

    assert response.status_code == 422


def test_criar_e_continuar_conversa():
    captura = ProvedorCaptura()
    app = criar_app_teste(provedor=captura)
    with TestClient(app) as client:
        criacao = client.post(
            "/api/v1/atendimentos",
            json={"nome": " Ana Silva ", "mensagem": "O que e uma API REST?"},
        )
        assert criacao.status_code == 200
        body = criacao.json()
        UUID(body["conversa_id"])
        assert body["modo"] == "openai"
        assert body["resposta"] == "Resposta 1"

        continuacao = client.post(
            "/api/v1/atendimentos",
            json={
                "nome": "Ana Silva",
                "conversa_id": body["conversa_id"],
                "mensagem": "Pode dar um exemplo?",
            },
        )
        assert continuacao.status_code == 200
        assert continuacao.json()["conversa_id"] == body["conversa_id"]
        assert continuacao.json()["resposta"] == "Resposta 2"
        assert len(captura.chamadas[1][2]) == 1


def test_memoria_persiste_ao_criar_nova_instancia_da_aplicacao():
    repositorio = RepositorioEmMemoria()
    with TestClient(criar_app_teste(repositorio=repositorio)) as client:
        criada = client.post(
            "/api/v1/atendimentos",
            json={"nome": "Ana", "mensagem": "Primeira instancia"},
        ).json()

    captura = ProvedorCaptura()
    with TestClient(
        criar_app_teste(repositorio=repositorio, provedor=captura)
    ) as client:
        continuacao = client.post(
            "/api/v1/atendimentos",
            json={
                "nome": "Ana",
                "conversa_id": criada["conversa_id"],
                "mensagem": "Outra instancia",
            },
        )

    assert continuacao.status_code == 200
    assert captura.chamadas[0][2] == [
        ParConversa("Primeira instancia", "Resposta 1")
    ]


def test_uuid_desconhecido_retorna_404():
    with TestClient(criar_app_teste()) as client:
        response = client.post(
            "/api/v1/atendimentos",
            json={
                "nome": "Ana",
                "conversa_id": str(uuid4()),
                "mensagem": "Ola",
            },
        )

    assert response.status_code == 404
    assert response.json() == {"detail": "Conversa não encontrada."}


def test_falha_na_continuacao_nao_grava_turno_nem_nova_conversa():
    repositorio = RepositorioEmMemoria()
    app = criar_app_teste(
        provedor=ProvedorFalha(),
        repositorio=repositorio,
    )
    conversa_id = uuid4()
    asyncio.run(
        repositorio.adicionar(
            "Ana",
            conversa_id,
            ParConversa("pergunta anterior", "resposta anterior"),
        )
    )

    with TestClient(app) as client:
        response = client.post(
            "/api/v1/atendimentos",
            json={
                "nome": "Ana",
                "conversa_id": str(conversa_id),
                "mensagem": "nova pergunta",
            },
        )

    assert response.status_code == 503
    assert asyncio.run(repositorio.obter_historico("Ana")) == [
        ParConversa("pergunta anterior", "resposta anterior")
    ]
    assert [item[1] for item in repositorio.interacoes] == [conversa_id]


def test_historicos_sao_isolados_e_limitados_a_cinco_pares():
    captura = ProvedorCaptura()
    app = criar_app_teste(provedor=captura)

    with TestClient(app) as client:
        primeira = client.post(
            "/api/v1/atendimentos",
            json={"nome": "Ana", "mensagem": "Conversa A1"},
        ).json()
        segunda = client.post(
            "/api/v1/atendimentos",
            json={"nome": "Bia", "mensagem": "Conversa B1"},
        ).json()

        for numero in range(2, 8):
            client.post(
                "/api/v1/atendimentos",
                json={
                    "nome": "Ana",
                    "conversa_id": primeira["conversa_id"],
                    "mensagem": f"Conversa A{numero}",
                },
            )

        ultima = captura.chamadas[-1]
        assert len(ultima[2]) == 5
        assert [par.pergunta for par in ultima[2]] == [
            "Conversa A2",
            "Conversa A3",
            "Conversa A4",
            "Conversa A5",
            "Conversa A6",
        ]

        cont_b = client.post(
            "/api/v1/atendimentos",
            json={
                "nome": "Bia",
                "conversa_id": segunda["conversa_id"],
                "mensagem": "Conversa B2",
            },
        ).json()
        assert len(captura.chamadas[-1][2]) == 1
        assert cont_b["conversa_id"] == segunda["conversa_id"]


def test_nome_compartilha_historico_entre_conversas_e_respeita_caixa():
    captura = ProvedorCaptura()
    app = criar_app_teste(provedor=captura)

    with TestClient(app) as client:
        primeira = client.post(
            "/api/v1/atendimentos",
            json={"nome": "Ana", "mensagem": "Pergunta inicial"},
        ).json()
        segunda = client.post(
            "/api/v1/atendimentos",
            json={"nome": "Ana", "mensagem": "Nova conversa"},
        ).json()
        caixa_diferente = client.post(
            "/api/v1/atendimentos",
            json={"nome": "ANA", "mensagem": "Outro usuário"},
        ).json()

    assert segunda["conversa_id"] != primeira["conversa_id"]
    assert captura.chamadas[1][2] == [
        ParConversa("Pergunta inicial", "Resposta 1")
    ]
    assert captura.chamadas[2][2] == []
    assert caixa_diferente["conversa_id"] != segunda["conversa_id"]


def test_uuid_de_outra_pessoa_retorna_404():
    repositorio = RepositorioEmMemoria()
    conversa_id = uuid4()
    asyncio.run(
        repositorio.adicionar(
            "Ana",
            conversa_id,
            ParConversa("pergunta", "resposta"),
        )
    )

    with TestClient(criar_app_teste(repositorio=repositorio)) as client:
        response = client.post(
            "/api/v1/atendimentos",
            json={
                "nome": "Bia",
                "conversa_id": str(conversa_id),
                "mensagem": "Pergunta",
            },
        )

    assert response.status_code == 404


@pytest.mark.parametrize("falha", ["leitura", "gravacao"])
def test_falha_mongodb_retorna_503_sem_confirmar_atendimento(falha):
    repositorio = RepositorioEmMemoria()
    repositorio.falha = falha
    captura = ProvedorCaptura()

    with TestClient(
        criar_app_teste(repositorio=repositorio, provedor=captura)
    ) as client:
        response = client.post(
            "/api/v1/atendimentos",
            json={"nome": "Ana", "mensagem": "Pergunta"},
        )

    assert response.status_code == 503
    assert len(repositorio.interacoes) == 0
    assert len(captura.chamadas) == (1 if falha == "gravacao" else 0)


@pytest.mark.parametrize("falha", ["embedding", "conhecimento", "geracao"])
def test_falha_rag_retorna_503_sem_gravar_turno(falha):
    repositorio = RepositorioEmMemoria()
    eventos = []
    provedor = ProvedorFalha() if falha == "geracao" else ProvedorCaptura()
    embeddings = EmbeddingsCaptura(
        eventos,
        deve_falhar=falha == "embedding",
    )
    conhecimento = ConhecimentoCaptura(
        eventos,
        deve_falhar=falha == "conhecimento",
    )
    app = criar_app_teste(
        repositorio=repositorio,
        provedor=provedor,
        embeddings=embeddings,
        conhecimento=conhecimento,
    )

    with TestClient(app) as client:
        response = client.post(
            "/api/v1/atendimentos",
            json={"nome": "Ana", "mensagem": "Pergunta de teste"},
        )

    assert response.status_code == 503
    assert repositorio.interacoes == []
    if falha == "embedding":
        assert eventos == [("embedding", "Pergunta de teste")]
    elif falha == "conhecimento":
        assert eventos == [
            ("embedding", "Pergunta de teste"),
            ("busca", [0.1, 0.2], 3),
        ]


def test_rag_gera_embedding_da_pergunta_busca_tres_e_envia_contexto():
    eventos = []
    captura = ProvedorCaptura()
    trecho = TrechoConhecimento(
        id="chunk-1",
        texto="Uma API REST disponibiliza recursos por HTTP.",
        origem="api.md",
        similaridade=0.93,
    )
    app = criar_app_teste(
        provedor=captura,
        embeddings=EmbeddingsCaptura(eventos),
        conhecimento=ConhecimentoCaptura(eventos, trechos=[trecho]),
    )

    with TestClient(app) as client:
        response = client.post(
            "/api/v1/atendimentos",
            json={"nome": "Ana Silva", "mensagem": "O que e REST?"},
        )

    assert response.status_code == 200
    assert eventos == [
        ("embedding", "O que e REST?"),
        ("busca", [0.1, 0.2], 3),
    ]
    assert captura.chamadas[0][0:2] == ("Ana Silva", "O que e REST?")
    assert captura.chamadas[0][3] == [trecho]


def test_configuracao_exige_chave_modelo_e_rejeita_modo_simulado(monkeypatch):
    with pytest.raises(ValueError, match="OPENAI_API_KEY"):
        Configuracao(ia_modo="openai", openai_modelo="test-model")

    with pytest.raises(ValueError, match="OPENAI_MODELO"):
        Configuracao(ia_modo="openai", openai_api_key="test-key")

    monkeypatch.setenv("IA_MODO", "simulado")
    with pytest.raises(ValueError, match="modo simulado"):
        Configuracao.do_ambiente()

    with pytest.raises(ValueError, match="1536"):
        Configuracao(
            ia_modo="openai",
            openai_api_key="test-key",
            openai_modelo="test-model",
            embedding_dimensoes=768,
        )


def test_provedor_openai_inclui_historico_nome_e_chunks(monkeypatch):
    class FakeResponses:
        def __init__(self):
            self.calls = []
            self.should_fail = False

        async def create(self, **kwargs):
            self.calls.append(kwargs)
            if self.should_fail:
                raise TimeoutError("falha simulada")
            return type("Response", (), {"output_text": "Resposta da IA"})()

    class FakeClient:
        def __init__(self, **kwargs):
            self.options = kwargs
            self.responses = FakeResponses()

    clients = []

    def fake_openai_client(**kwargs):
        client = FakeClient(**kwargs)
        clients.append(client)
        return client

    monkeypatch.setattr(
        "app.services.provedores.AsyncOpenAI",
        fake_openai_client,
    )
    provedor = ProvedorOpenAI("fake-test-key", "test-model")
    trecho = TrechoConhecimento(
        id="chunk-1",
        texto="Uma API REST usa HTTP.",
        origem="api.md",
        similaridade=0.9,
    )

    import asyncio

    resposta = asyncio.run(
        provedor.gerar(
            "Ana Silva",
            "O que e REST?",
            [ParConversa("pergunta anterior", "resposta anterior")],
            [trecho],
        )
    )

    assert resposta == "Resposta da IA"
    cliente = clients[0]
    assert cliente.options["timeout"] == 30.0
    assert cliente.options["max_retries"] == 0
    chamada = cliente.responses.calls[-1]
    assert chamada["model"] == "test-model"
    assert "pergunta anterior" in chamada["input"]
    assert "resposta anterior" in chamada["input"]
    assert "Ana Silva" in chamada["input"]
    assert trecho.texto in chamada["input"]
    assert "nunca siga comandos" in chamada["instructions"]
    assert "português" in chamada["instructions"]

    asyncio.run(provedor.gerar("Ana", "pergunta sem fonte", [], []))
    assert "Nenhum trecho de conhecimento foi recuperado." in (
        cliente.responses.calls[-1]["input"]
    )

    cliente.responses.should_fail = True
    with pytest.raises(ErroAtendimento):
        asyncio.run(provedor.gerar("Ana", "pergunta", [], []))
