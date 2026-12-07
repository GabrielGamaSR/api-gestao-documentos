# API de Gestão de Documentos — MVP (Python / FastAPI)

Projeto de portfólio do plano de Gabriel (Fase 2): uma API REST onde o usuário faz
upload de um documento (nota fiscal, recibo, contrato), a API extrai o texto, guarda
os dados estruturados e responde perguntas em linguagem natural — "quanto foi gasto
em novembro?".

Escolhi **Python** como ponto de partida porque é o padrão do plano quando não há
preferência forte, é a stack da vaga da MKdigital (Python/FastAPI) e serve também
para dados/IA na Fase 3. Se preferir Node.js, a estrutura é a mesma — só me diz
que eu preparo a versão em Node.

## O que já está pronto (testado em 2026-12-05)

- `POST /auth/register` · `POST /auth/login` — JWT, senha com hash (PBKDF2, nunca em texto claro)
- `POST /documents` — upload de PDF ou TXT, extrai texto, classifica o tipo e identifica o valor total (R$)
- `GET /documents?tipo=nota_fiscal&mes=2026-11` — listagem com filtros
- `GET /documents/{id}` · `DELETE /documents/{id}` · `GET /documents/{id}/resumo`
- `POST /documents/perguntas` — pergunta em linguagem natural; soma valores por mês citado e busca por palavra-chave nos textos
- **7 testes automatizados passando** (`pytest`): auth, upload, filtros, erro 404, sem token (401), resumo/perguntas

## Como rodar (local, sem Docker)

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
# Docs interativas: http://localhost:8000/docs
```

Por padrão usa SQLite (`app.db`), para começar sem instalar nada. Para PostgreSQL,
defina `DATABASE_URL` (ver `.env.example`) ou use o Docker abaixo.

## Com Docker + PostgreSQL

```bash
docker compose up --build
# API em http://localhost:8000/docs · Postgres em localhost:5432
```

## Testes

```bash
pytest -v
# 7 passed
```

## Próximos passos (depois do MVP)

1. Publicar no GitHub (repositório público) e colar o link no LinkedIn/CV — ver `PUBLICAR-GITHUB.md`; CI (GitHub Actions, `pytest` a cada push) já incluída em `.github/workflows/ci.yml`
2. Deploy gratuito (Render/Railway/Fly.io) — lembre de trocar o `SECRET_KEY`
3. Migrações com Alembic (hoje as tabelas são criadas com `create_all`)
4. RAG de verdade: embeddings + busca por similaridade, citando o documento-fonte
5. Front-end simples de upload

## Por que este projeto nas candidaturas

Ele responde ao que as vagas pedem ao mesmo tempo: MKdigital (FastAPI, PostgreSQL,
OCR/documentos, AI Bookkeeping Assistant), SoftExpert (Python, RAG, agentes de IA),
Getronics (Python, FastAPI, Docker) e BIP (REST, bancos de dados, ML/GenAI).
A vaga da MKdigital foi reconfirmada aberta em 2026-12-05.
