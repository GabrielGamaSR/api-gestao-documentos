"""Testes do OCR (imagem e PDF escaneado) e da página de demonstração.

O provedor de visão é mockado (monkeypatch em app.ocr) — nenhum teste
chama a rede. Reutiliza o TestClient e o banco em memória de test_api.py.
"""
from io import BytesIO

import pytest

from app import ocr
from test_api import client

TEXTO_OCR = "Recibo de pagamento\nValor: R$ 350,00\nReferente ao mês de dezembro"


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
