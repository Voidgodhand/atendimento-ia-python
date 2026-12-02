import asyncio
import argparse
import hashlib
import os
from pathlib import Path

from app.knowledge.modelos import TrechoConhecimento
from app.knowledge.repositorio import (
    ErroBaseConhecimento,
    RepositorioConhecimento,
)
from app.services.embeddings import EmbeddingsOpenAI
from app.services.erros import ErroAtendimento


RAIZ_PROJETO = Path(__file__).resolve().parents[2]
PASTA_DOCUMENTOS = RAIZ_PROJETO / "knowledge_docs"
TAMANHO_CHUNK = 1_000
SOBREPOSICAO = 150
TAMANHO_LOTE_EMBEDDING = 64


def dividir_em_chunks(
    texto: str,
    tamanho: int = TAMANHO_CHUNK,
    sobreposicao: int = SOBREPOSICAO,
) -> list[str]:
    if tamanho < 1 or not 0 <= sobreposicao < tamanho:
        raise ValueError("parâmetros de chunk inválidos")

    normalizado = " ".join(texto.split())
    chunks: list[str] = []
    inicio = 0
    while inicio < len(normalizado):
        fim = min(inicio + tamanho, len(normalizado))
        if fim < len(normalizado):
            limite_busca = inicio + tamanho // 2
            quebra = normalizado.rfind(" ", limite_busca, fim)
            if quebra > inicio:
                fim = quebra
        trecho = normalizado[inicio:fim].strip()
        if trecho:
            chunks.append(trecho)
        if fim == len(normalizado):
            break
        proximo_inicio = max(inicio + 1, fim - sobreposicao)
        while proximo_inicio > inicio and normalizado[proximo_inicio] != " ":
            proximo_inicio -= 1
        while proximo_inicio < len(normalizado) and normalizado[
            proximo_inicio
        ] == " ":
            proximo_inicio += 1
        inicio = proximo_inicio
    return chunks


async def ingerir_documentos(source: str | None = None) -> int:
    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    if not api_key:
        raise ValueError("Configure OPENAI_API_KEY para ingerir documentos.")

    modelo = os.getenv(
        "OPENAI_EMBEDDING_MODELO",
        "text-embedding-3-small",
    ).strip()
    dimensoes = int(os.getenv("EMBEDDING_DIMENSOES", "1536"))
    database_url = os.getenv(
        "DATABASE_URL",
        "postgresql://atendimento:atendimento_dev@db:5432/conhecimento",
    ).strip()
    if source is not None:
        raiz_documentos = PASTA_DOCUMENTOS.resolve()
        fonte = (raiz_documentos / source).resolve()
        try:
            fonte.relative_to(raiz_documentos)
        except ValueError as exc:
            raise ValueError(
                "A origem precisa estar dentro de knowledge_docs."
            ) from exc
        if not fonte.is_file() or fonte.suffix.lower() not in {".md", ".txt"}:
            raise ValueError("A origem deve ser um arquivo .md ou .txt existente.")
        fontes = [fonte]
    else:
        fontes = sorted(
            caminho
            for caminho in PASTA_DOCUMENTOS.rglob("*")
            if caminho.is_file() and caminho.suffix.lower() in {".md", ".txt"}
        )
    if not fontes:
        raise ValueError(
            f"Nenhum arquivo Markdown ou texto encontrado em {PASTA_DOCUMENTOS}."
        )

    provedor = EmbeddingsOpenAI(api_key, modelo, dimensoes)
    repositorio = RepositorioConhecimento(database_url, dimensoes)
    total = 0
    for fonte in fontes:
        origem = fonte.relative_to(PASTA_DOCUMENTOS).as_posix()
        texto = fonte.read_text(encoding="utf-8")
        partes = dividir_em_chunks(texto)
        trechos = [
            TrechoConhecimento(
                id=hashlib.sha256(
                    f"{origem}\0{indice}\0{parte}".encode("utf-8")
                ).hexdigest(),
                texto=parte,
                origem=origem,
            )
            for indice, parte in enumerate(partes)
        ]
        vetores: list[list[float]] = []
        for inicio in range(0, len(partes), TAMANHO_LOTE_EMBEDDING):
            lote = partes[inicio : inicio + TAMANHO_LOTE_EMBEDDING]
            vetores.extend(await provedor.gerar_lote(lote))
        await repositorio.substituir_origem(origem, trechos, vetores)
        total += len(trechos)
        print(f"Ingeridos {len(trechos)} chunk(s) de {origem}.")
    return total


async def main() -> None:
    parser = argparse.ArgumentParser(
        description="Gera embeddings e ingere documentos Markdown/texto."
    )
    parser.add_argument(
        "--source",
        help="Ingere somente esta origem relativa a knowledge_docs/.",
    )
    argumentos = parser.parse_args()
    try:
        total = await ingerir_documentos(argumentos.source)
    except (ErroAtendimento, ErroBaseConhecimento, OSError, ValueError) as exc:
        raise SystemExit(f"Falha na ingestão: {exc}") from exc
    print(f"Ingestão concluída: {total} chunk(s).")


if __name__ == "__main__":
    asyncio.run(main())
