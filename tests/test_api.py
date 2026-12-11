"""7 testes do MVP: auth, upload, filtros, 404, validação, resumo e perguntas."""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.main import app

engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
TestingSession = sessionmaker(bind=engine)
Base.metadata.create_all(bind=engine)


def override_db():
    db = TestingSession()
    try:
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = override_db
client = TestClient(app)


@pytest.fixture
def token():
    client.post("/auth/register", json={"nome": "Gabriel", "email": "gabriel@teste.com", "senha": "senha123"})
    r = client.post("/auth/login", json={"email": "gabriel@teste.com", "senha": "senha123"})
    assert r.status_code == 200
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_register_e_login_ok(token):
    assert token["Authorization"].startswith("Bearer ")


def test_login_senha_errada():
    r = client.post("/auth/login", json={"email": "gabriel@teste.com", "senha": "errada"})
    assert r.status_code == 401


def test_upload_txt_extrai_valor_e_tipo(token):
    r = client.post(
        "/documents",
        files={"file": ("nota_fiscal_novembro.txt", b"Nota Fiscal novembro\nTotal: R$ 1.234,56", "text/plain")},
        headers=token,
    )
    assert r.status_code == 201, r.text
    assert r.json()["tipo"] == "nota_fiscal"
    assert r.json()["valor_total"] == 1234.56


def test_upload_valor_seguido_de_virgula_nao_quebra(token):
    # Regressão: "R$ 1.850,00, vencimento..." — a vírgula da frase era capturada
    # pelo regex e virava "1850.00.", quebrando o upload com 500.
    r = client.post(
        "/documents",
        files={"file": ("aluguel.txt", b"Contrato de aluguel: valor mensal R$ 1.850,00, vencimento dia 10.", "text/plain")},
        headers=token,
    )
    assert r.status_code == 201, r.text
    assert r.json()["valor_total"] == 1850.00


def test_listagem_com_filtro_tipo(token):
    r = client.get("/documents?tipo=nota_fiscal", headers=token)
    assert r.status_code == 200
    assert len(r.json()) >= 1
    assert all(d["tipo"] == "nota_fiscal" for d in r.json())


def test_documento_inexistente_da_404(token):
    assert client.get("/documents/99999", headers=token).status_code == 404


def test_sem_token_da_401():
    assert client.get("/documents").status_code == 401


def test_pergunta_quanto_foi_gasto(token):
    r = client.post("/documents/perguntas", json={"pergunta": "Quanto foi gasto em novembro?"}, headers=token)
    assert r.status_code == 200
    assert "1234.56" in r.json()["resposta"]
