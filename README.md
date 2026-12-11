# API de Gestão de Documentos — v2 com RAG (Python / FastAPI)

[![CI](https://github.com/GabrielGamaSR/api-gestao-documentos/actions/workflows/ci.yml/badge.svg)](https://github.com/GabrielGamaSR/api-gestao-documentos/actions/workflows/ci.yml)

**API no ar:** https://api-gestao-documentos.onrender.com · Docs interativas: https://api-gestao-documentos.onrender.com/docs

Projeto de portfólio: uma API REST onde o usuário faz upload de um documento (nota fiscal, recibo, contrato), a API extrai o texto, guarda os dados estruturados e responde perguntas em linguagem natural — "quanto foi gasto em novembro?" ou "qual o valor do aluguel?".

A **v2** troca a resposta por regras por **RAG de verdade**: o texto é dividido em chunks, os trechos relevantes são recuperados por similaridade e a resposta é gerada por LLM (quando configurado) ou montada com os trechos citados (modo extrativo, sem custo). O schema agora tem migrações Alembic e o deploy no Render está pronto (`render.yaml` + `DEPLOY.md`).

Stack: **Python + FastAPI** — a stack da vaga da MKdigital (Python/FastAPI) e base também para dados/IA.

## O que está pronto (v2, testado em 2026-12-09)

- `POST /auth/register` · `POST /auth/login` — JWT, senha com hash (PBKDF2, nunca em texto claro)
- `POST /documents` — upload de PDF ou TXT, extrai texto, classifica o tipo, identifica o valor total (R$) e **indexa o documento em chunks** para o RAG
- `GET /documents?tipo=nota_fiscal&mes=2026-11` — listagem com filtros
- `GET /documents/{id}` · `DELETE /documents/{id}` · `GET /documents/{id}/resumo`
- `POST /documents/perguntas` — **RAG**: recupera os trechos relevantes e responde com LLM (`fonte: "rag"`) ou com os trechos citados (`fonte: "extrativo"`); perguntas de soma/total usam os valores extraídos (`fonte: "estruturado"`). A resposta cita as fontes (`fontes: [{documento_id, nome_arquivo, trecho, score}]`).
- `GET /documents/{id}/perguntas?pergunta=...` — pergunta restrita a um único documento
- **15 testes automatizados passando** (`python -m pytest -v`): auth, upload, filtros, erro 404, sem token (401), resumo/perguntas (v1) + chunking, recuperação TF-IDF, fallback extrativo, LLM mockado e pergunta por documento (v2)

## Teste rápido (API no ar)

```bash
# 1. Criar conta
curl -X POST https://api-gestao-documentos.onrender.com/auth/register \
  -H "Content-Type: application/json" \
  -d '{"nome": "Teste", "email": "teste@exemplo.com", "senha": "senha123"}'

# 2. Login (copie o access_token da resposta)
curl -X POST https://api-gestao-documentos.onrender.com/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email": "teste@exemplo.com", "senha": "senha123"}'

# 3. Enviar um documento de exemplo (troque TOKEN pelo access_token)
echo "Contrato de aluguel: valor mensal R$ 1.850,00, vencimento dia 10." > aluguel.txt
curl -X POST https://api-gestao-documentos.onrender.com/documents \
  -H "Authorization: Bearer TOKEN" \
  -F "file=@aluguel.txt"

# 4. Perguntar sobre os documentos
curl -X POST https://api-gestao-documentos.onrender.com/documents/perguntas \
  -H "Authorization: Bearer TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"pergunta": "Qual o valor do aluguel?"}'
```

No plano gratuito do Render, a API "dorme" após ~15 min sem uso — a primeira requisição pode levar ~1 min (cold start).

## Como rodar (local, sem Docker)

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # opcional; preencha OPENAI_API_KEY para o modo LLM
uvicorn app.main:app --reload
# Docs interativas: http://localhost:8000/docs
```

Por padrão usa SQLite (`app.db`), para começar sem instalar nada. Para PostgreSQL, defina `DATABASE_URL` (ver `.env.example`) ou use o Docker abaixo.

## Variáveis de ambiente

| Variável | Padrão | O que faz |
| --- | --- | --- |
| `DATABASE_URL` | `sqlite:///./app.db` | Banco de dados (PostgreSQL em produção). |
| `SECRET_KEY` | `troque-este-segredo...` | Segredo do JWT. **Troque antes do deploy.** |
| `OPENAI_API_KEY` | — (vazio) | Chave do LLM. Sem ela, as perguntas usam o modo extrativo. |
| `OPENAI_BASE_URL` | `https://api.openai.com/v1` | Endpoint compatível com OpenAI (Groq, Together, OpenRouter, Ollama...). |
| `OPENAI_MODEL` | `gpt-4o-mini` | Modelo do LLM. |
| `EMBEDDING_PROVIDER` | `tfidf` | `tfidf` (padrão, grátis, offline) ou `sentence-transformers` (exige instalar a lib; vetores densos salvos no banco). |
| `EMBEDDING_MODEL` | `all-MiniLM-L6-v2` | Modelo de embeddings densos, se usar `sentence-transformers`. |

## Migrações (Alembic)

O schema vive em `alembic/versions/` (v2: `0001_criacao_inicial` — users, documents e document_chunks). Em produção o `alembic upgrade head` roda antes da API subir (docker compose e Render já fazem isso).

```bash
alembic upgrade head     # aplica as migrações
alembic revision --autogenerate -m "descricao"   # nova migração após mudar app/models.py
```

Local com SQLite, as tabelas ainda são criadas automaticamente (`create_all`). Se o `app.db` já existia da v1, rode `alembic stamp head` uma vez para marcá-lo como migrado (ou apague o arquivo e rode `alembic upgrade head`).

## Com Docker + PostgreSQL

```bash
docker compose up --build
# API em http://localhost:8000/docs · Postgres em localhost:5432
```

## Deploy gratuito (Render)

Ver `DEPLOY.md` — resumo: conecte o repositório no Render como Blueprint (`render.yaml` cria a API + o PostgreSQL gratuito) e configure `OPENAI_API_KEY` no painel se quiser o modo LLM. **Nunca commite chaves**: use as variáveis de ambiente do Render (ou o `.env` local, que está no `.gitignore`).

## Testes

```bash
python -m pytest -v
# 15 passed
```

## Próximos passos

1. Embeddings densos (`sentence-transformers`) para melhorar a recuperação
2. OCR de PDFs escaneados (hoje só PDFs com texto) e front-end simples de upload
3. Validação do build Docker local (`docker compose up --build`)

## Por que este projeto nas candidaturas

Ele responde ao que as vagas pedem ao mesmo tempo: MKdigital (FastAPI, PostgreSQL, OCR/documentos, AI Bookkeeping Assistant), SoftExpert (Python, RAG, agentes de IA), Getronics (Python, FastAPI, Docker) e BIP (REST, bancos de dados, ML/GenAI).
