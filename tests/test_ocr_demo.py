"""Testes do OCR (imagem e PDF escaneado) e da página de demonstração.

O provedor de visão é mockado (monkeypatch em app.ocr) — nenhum teste
chama a rede. Reutiliza o TestClient e o banco em memória de test_api.py.
"""
from io import BytesIO

import pytest

from app import models, ocr
from test_api import TestingSession, client

TEXTO_OCR = "Recibo de pagamento\nValor: R$ 350,00\nReferente ao mês de dezembro"

# OCR real de um comprovante de maquininha enviado pelo Gabriel em
# 15/12/2026. Não contém a palavra "recibo" — era esse o bug: a pergunta
# "Qual o valor do recibo?" respondia "Não encontrei esse assunto...".
TEXTO_COMPROVANTE_MAQUININHA = """SICOOB
Via do Estabelecimento
GAMA E REZENDE SERVICOS ADMINISTRATIVOS
Arasguari
CNPJ: 66.330.650-0001-03
AUT: 178084
TERM: 21288921
TID: 20210bv34xxx
EC: 117333930001
RRN: 333400531904
NSU: 801932
VISA CREDITO
VISA Credito
PAYWAVE-VISA
15-12-26 17:22:00
*************3579
VALOR VENDA: R$ 169,90
AID: 00000000031010
ARQC: 57C5EBB8E6399754"""


@pytest.fixture
def token_ocr():
    client.post("/auth/register", json={"nome": "Ocr", "email": "ocr@teste.com", "senha": "senha123"})
    r = client.post("/auth/login", json={"email": "ocr@teste.com", "senha": "senha123"})
    assert r.status_code == 200
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_upload_imagem_com_ocr(token_ocr, monkeypatch):
    monkeypatch.setattr(ocr, "ocr_configurado", lambda: True)
    monkeypatch.setattr(ocr, "extrair_texto_imagem", lambda conteudo, mime: TEXTO_OCR)
    r = client.post(
        "/documents",
        files={"file": ("recibo.png", b"\x89PNG-fake", "image/png")},
        headers=token_ocr,
    )
    assert r.status_code == 201, r.text
    assert r.json()["tipo"] == "recibo"
    assert r.json()["valor_total"] == 350.00
    assert "Recibo de pagamento" in r.json()["texto_extraido"]


def test_upload_imagem_sem_ocr_configurado_da_422(token_ocr, monkeypatch):
    monkeypatch.setattr(ocr, "ocr_configurado", lambda: False)
    r = client.post(
        "/documents",
        files={"file": ("recibo.jpg", b"\xff\xd8-fake", "image/jpeg")},
        headers=token_ocr,
    )
    assert r.status_code == 422
    assert "OCR" in r.json()["detail"]


def test_upload_imagem_ilegivel_da_422(token_ocr, monkeypatch):
    monkeypatch.setattr(ocr, "ocr_configurado", lambda: True)
    monkeypatch.setattr(ocr, "extrair_texto_imagem", lambda conteudo, mime: None)
    r = client.post(
        "/documents",
        files={"file": ("foto.png", b"\x89PNG-fake", "image/png")},
        headers=token_ocr,
    )
    assert r.status_code == 422


def test_upload_tipo_nao_suportado_da_415(token_ocr):
    r = client.post(
        "/documents",
        files={"file": ("programa.exe", b"MZ-fake", "application/octet-stream")},
        headers=token_ocr,
    )
    assert r.status_code == 415


def _pdf_sem_texto() -> bytes:
    """PDF válido com uma página em branco (simula PDF escaneado)."""
    from pypdf import PdfWriter

    writer = PdfWriter()
    writer.add_blank_page(width=595, height=842)
    buffer = BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


def test_upload_pdf_escaneado_com_ocr(token_ocr, monkeypatch):
    monkeypatch.setattr(ocr, "ocr_configurado", lambda: True)
    monkeypatch.setattr(ocr, "extrair_texto_pdf_escaneado", lambda conteudo: TEXTO_OCR)
    r = client.post(
        "/documents",
        files={"file": ("documento_escaneado.pdf", _pdf_sem_texto(), "application/pdf")},
        headers=token_ocr,
    )
    assert r.status_code == 201, r.text
    assert r.json()["valor_total"] == 350.00


def test_upload_pdf_escaneado_sem_ocr_da_422(token_ocr, monkeypatch):
    monkeypatch.setattr(ocr, "ocr_configurado", lambda: False)
    r = client.post(
        "/documents",
        files={"file": ("documento_escaneado.pdf", _pdf_sem_texto(), "application/pdf")},
        headers=token_ocr,
    )
    assert r.status_code == 422
    assert "escaneado" in r.json()["detail"]


def test_renderizar_paginas_pdf_gera_png():
    paginas = ocr.renderizar_paginas_pdf(_pdf_sem_texto())
    assert len(paginas) == 1
    assert paginas[0].startswith(b"\x89PNG")


def test_pagina_demo_responde_html():
    for caminho in ("/", "/demo"):
        r = client.get(caminho)
        assert r.status_code == 200
        assert "text/html" in r.headers["content-type"]
        assert "Gestão de Documentos" in r.text
        assert "cold start" in r.text


@pytest.fixture
def token_comprovante():
    client.post(
        "/auth/register",
        json={"nome": "Comprovante", "email": "comprovante@teste.com", "senha": "senha123"},
    )
    r = client.post(
        "/auth/login",
        json={"email": "comprovante@teste.com", "senha": "senha123"},
    )
    assert r.status_code == 200
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_comprovante_maquininha_classifica_como_recibo_e_responde_valor(
    token_comprovante, monkeypatch
):
    """Regressão do bug de 15/12/2026: comprovante sem a palavra "recibo"."""
    monkeypatch.setattr(ocr, "ocr_configurado", lambda: True)
    monkeypatch.setattr(
        ocr, "extrair_texto_imagem", lambda conteudo, mime: TEXTO_COMPROVANTE_MAQUININHA
    )
    r = client.post(
        "/documents",
        files={"file": ("comprovante.jpg", b"\xff\xd8-fake", "image/jpeg")},
        headers=token_comprovante,
    )
    assert r.status_code == 201, r.text
    assert r.json()["tipo"] == "recibo"
    assert r.json()["valor_total"] == 169.90

    r = client.post(
        "/documents/perguntas",
        json={"pergunta": "Qual o valor do recibo?"},
        headers=token_comprovante,
    )
    assert r.status_code == 200
    dados = r.json()
    assert "Não encontrei" not in dados["resposta"]
    assert "169,90" in dados["resposta"] or "169.90" in dados["resposta"]


def test_comprovante_antigo_como_outro_responde_valor_estruturado(monkeypatch):
    # Usuário próprio: sem outros documentos, para exercitar só o fallback.
    client.post(
        "/auth/register",
        json={"nome": "Antigo", "email": "comprovante-antigo@teste.com", "senha": "senha123"},
    )
    r_login = client.post(
        "/auth/login",
        json={"email": "comprovante-antigo@teste.com", "senha": "senha123"},
    )
    token_comprovante = {"Authorization": f"Bearer {r_login.json()['access_token']}"}
    """Documento já salvo como "outro" (antes da correção) também responde.

    Simula o estado do documento real do Gabriel: tipo "outro" e chunks
    sem metadados. A pergunta de valor cai no fallback estruturado, que
    reclassifica o texto e devolve o valor extraído no upload.
    """
    monkeypatch.setattr(ocr, "ocr_configurado", lambda: True)
    monkeypatch.setattr(
        ocr, "extrair_texto_imagem", lambda conteudo, mime: TEXTO_COMPROVANTE_MAQUININHA
    )
    r = client.post(
        "/documents",
        files={"file": ("foto_antiga.jpg", b"\xff\xd8-fake", "image/jpeg")},
        headers=token_comprovante,
    )
    assert r.status_code == 201, r.text
    doc_id = r.json()["id"]

    db = TestingSession()
    try:
        doc = db.query(models.Document).filter(models.Document.id == doc_id).first()
        doc.tipo = "outro"
        # Chunks antigos, sem o prefixo de metadados.
        db.query(models.DocumentChunk).filter(
            models.DocumentChunk.document_id == doc_id
        ).delete()
        db.commit()
    finally:
        db.close()

    r = client.post(
        "/documents/perguntas",
        json={"pergunta": "Qual o valor do recibo?"},
        headers=token_comprovante,
    )
    assert r.status_code == 200
    dados = r.json()
    assert "Não encontrei" not in dados["resposta"]
    assert "169,90" in dados["resposta"]
