"""Testes do RAG v2: chunking, recuperação TF-IDF, fallback extrativo,
LLM mockado e pergunta restrita a um documento.

Reutiliza o TestClient e o banco em memória de test_api.py (que roda antes,
em ordem alfabética), mas com outro usuário para não interferir nos testes
do MVP.
"""
import pytest

from app import models, rag
from test_api import TestingSession, client


@pytest.fixture
def token_rag():
    client.post("/auth/register", json={"nome": "Rag", "email": "rag@teste.com", "senha": "senha123"})
    r = client.post("/auth/login", json={"email": "rag@teste.com", "senha": "senha123"})
    assert r.status_code == 200
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture
def docs_rag(token_rag):
    """Um recibo de aluguel (R$ 800) e uma nota fiscal de escritório (R$ 150)."""
    ids = {}
    for nome, conteudo in [
        ("recibo_aluguel.txt", "Recibo de aluguel\nReferente ao mês de janeiro\nValor: R$ 800,00\nLocador: Imobiliária Central"),
        ("nota_escritorio.txt", "Nota fiscal de material de escritório\nTotal: R$ 150,00\nFornecedor: Papelaria Boa Vista"),
    ]:
        r = client.post(
            "/documents",
            files={"file": (nome, conteudo.encode(), "text/plain")},
            headers=token_rag,
        )
        assert r.status_code == 201, r.text
        ids[nome] = r.json()["id"]
    return ids


def test_chunk_text_cobre_o_texto_inteiro():
    texto = " ".join(f"palavra{i}" for i in range(300))
    chunks = rag.chunk_text(texto)
    assert len(chunks) > 1
    assert all(len(c) <= 500 for c in chunks)
    # Nenhum pedaço do texto original se perde na divisão.
    assert " ".join(chunks).replace(" ", "").startswith(texto.replace(" ", "")[:100])
    assert texto.split()[-1] in chunks[-1]


def test_recuperacao_tfidf_ranqueia_o_trecho_relevante():
    corpus = [
        "Recibo de aluguel do apartamento, valor mensal de oitocentos reais.",
        "Nota fiscal de compra de café e açúcar para o escritório.",
    ]
    emb = rag.TfidfEmbedder(corpus)
    score_aluguel = rag.cosseno(emb.vetor(corpus[0]), emb.vetor("Qual o valor do aluguel?"))
    score_cafe = rag.cosseno(emb.vetor(corpus[1]), emb.vetor("Qual o valor do aluguel?"))
    assert score_aluguel > 0
    assert score_cafe == 0  # "aluguel" não aparece no texto sobre café


def test_upload_indexa_chunks(docs_rag):
    db = TestingSession()
    try:
        n = db.query(models.DocumentChunk).filter(
            models.DocumentChunk.document_id == docs_rag["recibo_aluguel.txt"]
        ).count()
    finally:
        db.close()
    assert n >= 1


def test_pergunta_sem_llm_responde_extrativo_com_citacao(docs_rag, token_rag):
    r = client.post(
        "/documents/perguntas",
        json={"pergunta": "Qual o valor do aluguel?"},
        headers=token_rag,
    )
    assert r.status_code == 200
    dados = r.json()
    assert dados["fonte"] == "extrativo"
    assert "800" in dados["resposta"]
    assert docs_rag["recibo_aluguel.txt"] in dados["documentos_usados"]
    assert docs_rag["nota_escritorio.txt"] not in dados["documentos_usados"]
    assert any("aluguel" in f["nome_arquivo"] for f in dados["fontes"])


def test_pergunta_com_llm_mockado_usa_fonte_rag(docs_rag, token_rag, monkeypatch):
    monkeypatch.setattr(
        "app.llm.gerar_resposta",
        lambda pergunta, contextos: "Resposta gerada pelo LLM de teste.",
    )
    r = client.post(
        "/documents/perguntas",
        json={"pergunta": "Qual o valor do aluguel?"},
        headers=token_rag,
    )
    assert r.status_code == 200
    dados = r.json()
    assert dados["fonte"] == "rag"
    assert dados["resposta"] == "Resposta gerada pelo LLM de teste."
    assert dados["fontes"]


def test_pergunta_restrita_a_um_documento(docs_rag, token_rag):
    doc_id = docs_rag["nota_escritorio.txt"]
    r = client.get(
        f"/documents/{doc_id}/perguntas",
        params={"pergunta": "Qual o valor do aluguel?"},
        headers=token_rag,
    )
    assert r.status_code == 200
    dados = r.json()
    # O aluguel está no outro documento: dentro deste, não há resposta.
    assert "Não encontrei" in dados["resposta"]
    assert dados["documentos_usados"] == []


def test_pergunta_sem_assunto_nos_documentos(docs_rag, token_rag):
    r = client.post(
        "/documents/perguntas",
        json={"pergunta": "Qual a cor do unicórnio voador?"},
        headers=token_rag,
    )
    assert r.status_code == 200
    assert "Não encontrei" in r.json()["resposta"]
    assert r.json()["documentos_usados"] == []


def test_pergunta_por_documento_inexistente_da_404(token_rag):
    r = client.get("/documents/99999/perguntas", params={"pergunta": "oi?"}, headers=token_rag)
    assert r.status_code == 404
