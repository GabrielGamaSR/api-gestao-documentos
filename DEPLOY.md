# Deploy da API de Gestão de Documentos (v2)

Guia curto para publicar a API gratuitamente no Render (API + PostgreSQL).
Tempo estimado: ~15 minutos. Você precisa de: conta no GitHub (com este
repositório publicado) e conta no Render (gratuita, login com GitHub).

## 1. Publicar o código no GitHub

Siga `PUBLICAR-GITHUB.md`. O `render.yaml` já está na raiz do repositório —
é ele que diz ao Render o que criar.

## 2. Criar o Blueprint no Render

1. Em [dashboard.render.com](https://dashboard.render.com), clique em **New → Blueprint**.
2. Conecte o repositório `api-gestao-documentos` e confirme.
3. O Render cria dois recursos: o **Web Service** `api-gestao-documentos` e
   o banco **PostgreSQL** `docs-db` (plano gratuito).
4. Aguarde o primeiro deploy terminar (build + `alembic upgrade head`).
5. A URL pública aparece no topo da página do serviço, ex.:
   `https://api-gestao-documentos.onrender.com` — a documentação interativa
   fica em `/docs`.

## 3. Configurar as variáveis de ambiente (no painel do serviço)

| Variável | Obrigatória? | O que colocar |
| --- | --- | --- |
| `DATABASE_URL` | Sim (automática) | Vem do banco `docs-db` via `render.yaml`. |
| `SECRET_KEY` | Sim (automática) | Gerada pelo Render (`generateValue`). |
| `OPENAI_API_KEY` | Não | Chave da OpenAI (ou de provedor compatível) para respostas geradas por LLM. **Sem ela, a API funciona no modo extrativo** (trechos citados, sem LLM). |
| `OPENAI_BASE_URL` | Não | Padrão `https://api.openai.com/v1`. Troque para Groq/Together/OpenRouter/Ollama se usar outro provedor. |
| `OPENAI_MODEL` | Não | Padrão `gpt-4o-mini`. |
| `EMBEDDING_PROVIDER` | Não | `tfidf` (padrão, sem custo) ou `sentence-transformers`. |

⚠️ **Nunca commite chaves ou segredos no repositório.** `SECRET_KEY` e
`OPENAI_API_KEY` vivem só nas variáveis de ambiente do Render (ou no `.env`
local, que está no `.gitignore`).

## 4. Testar a API em produção

```bash
# Health
curl https://api-gestao-documentos.onrender.com/health

# Registrar, logar e perguntar (troque a URL pela sua)
TOKEN=$(curl -s -X POST https://api-gestao-documentos.onrender.com/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"email":"voce@email.com","senha":"sua-senha"}' | python3 -c "import sys,json;print(json.load(sys.stdin)['access_token'])")
curl -X POST https://api-gestao-documentos.onrender.com/documents/perguntas \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"pergunta":"Qual o valor do aluguel?"}'
```

## 5. Migrações (quando o schema mudar)

O deploy já roda `alembic upgrade head` antes de subir a API. Para criar
uma nova migração localmente, depois de mudar `app/models.py`:

```bash
alembic revision --autogenerate -m "descricao da mudança"
alembic upgrade head   # testa local
git add alembic/ && git commit -m "migração: descricao" && git push
```

Banco local antigo (SQLite `app.db` criado pelo `create_all` da v1): rode
`alembic stamp head` uma vez para marcar o schema atual como migrado, ou
apague o `app.db` e rode `alembic upgrade head`.

## Limites do plano gratuito

- A API "dorme" após ~15 min sem uso; a primeira requisição demora ~1 min.
- O PostgreSQL gratuito expira após 30 dias — neste deploy, em 08/01/2027 — exporte os dados antes ou
  migre para o plano pago quando o projeto virar uso contínuo.
- Alternativas gratuitas com o mesmo `Dockerfile`: Railway e Fly.io.
