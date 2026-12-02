import asyncio

import pytest

from app.knowledge.ingest import dividir_em_chunks
from app.knowledge.repositorio import RepositorioConhecimento
from app.services.embeddings import EmbeddingsOpenAI


def test_dividir_em_chunks_preserva_texto_com_limite_e_sobreposicao():
    texto = " ".join(f"palavra{indice}" for indice in range(500))

    chunks = dividir_em_chunks(texto)

    assert len(chunks) > 1
    assert all(len(chunk) <= 1_000 for chunk in chunks)
    assert " ".join(chunks).startswith(chunks[0][:100])
    assert all(
        set(chunk.split()).issubset(set(texto.split()))
        for chunk in chunks
    )
    assert any(
        set(primeiro.split()) & set(segundo.split())
        for primeiro, segundo in zip(chunks, chunks[1:])
    )


def test_dividir_em_chunks_rejeita_parametros_invalidos():
    with pytest.raises(ValueError, match="parâmetros"):
        dividir_em_chunks("texto", tamanho=10, sobreposicao=10)


def test_repositorio_valida_dimensao_antes_da_conexao():
    repositorio = RepositorioConhecimento("postgresql://invalido", dimensoes=2)

    with pytest.raises(ValueError, match="exatamente 2"):
        asyncio.run(repositorio.buscar([0.1]))


def test_embeddings_openai_envia_somente_texto_e_valida_dimensao(monkeypatch):
    class FakeEmbeddings:
        def __init__(self):
            self.calls = []

        async def create(self, **kwargs):
            self.calls.append(kwargs)
            return type(
                "EmbeddingResponse",
                (),
                {
                    "data": [
                        type(
                            "EmbeddingData",
                            (),
                            {"index": 0, "embedding": [0.25, 0.75]},
                        )()
                    ]
                },
            )()

    class FakeClient:
        def __init__(self, **kwargs):
            self.options = kwargs
            self.embeddings = FakeEmbeddings()

    clientes = []

    def fake_openai_client(**kwargs):
        cliente = FakeClient(**kwargs)
        clientes.append(cliente)
        return cliente

    monkeypatch.setattr("app.services.embeddings.AsyncOpenAI", fake_openai_client)
    provedor = EmbeddingsOpenAI("test-key", "embedding-model", 2)

    vetor = asyncio.run(provedor.gerar("pergunta sem nome"))

    assert vetor == [0.25, 0.75]
    assert clientes[0].embeddings.calls == [
        {
            "model": "embedding-model",
            "input": ["pergunta sem nome"],
            "dimensions": 2,
        }
    ]
