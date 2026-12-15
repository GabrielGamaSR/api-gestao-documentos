"""Cliente LLM compatível com a API da OpenAI (chat completions).

Lê a configuração de variáveis de ambiente — nada de chave no código:
- ``OPENAI_API_KEY``: chave da API (sem ela, o LLM fica desligado e a API
  responde com o modo extrativo, usando só os trechos recuperados).
- ``OPENAI_BASE_URL``: padrão ``https://api.openai.com/v1``. Aponte para outro
  provedor compatível (Groq, Together, OpenRouter, Ollama local etc.).
- ``OPENAI_MODEL``: padrão ``gpt-4o-mini``.

Toda falha (sem chave, rede, HTTP 4xx/5xx, resposta inesperada) devolve
``None`` e quem chama cai para o modo extrativo — a pergunta nunca quebra
por causa do LLM.
"""
import logging
import os

import httpx

logger = logging.getLogger(__name__)

BASE_URL_PADRAO = "https://api.openai.com/v1"
MODELO_PADRAO = "gpt-4o-mini"

SYSTEM_PROMPT = (
    "Você é um assistente que responde perguntas sobre documentos enviados "
    "pelo usuário. Responda SOMENTE com base nos trechos fornecidos, em "
    "português, de forma direta. Se os trechos não contiverem a resposta, "
    "diga que não encontrou essa informação nos documentos. Não invente "
    "valores, datas ou nomes que não estejam nos trechos."
)


def llm_configurado() -> bool:
    return bool(os.getenv("OPENAI_API_KEY"))


def chat_completion(
    mensagens: list[dict], timeout: float = 30.0, modelo: str | None = None
) -> str | None:
    """Chama o endpoint de chat completions. Devolve o texto ou None se falhar.

    ``modelo`` permite usar um modelo diferente do ``OPENAI_MODEL`` — é o
    caso do OCR, que precisa de um modelo de visão (ver ``app/ocr.py``).
    """
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        return None
    base_url = os.getenv("OPENAI_BASE_URL", BASE_URL_PADRAO).rstrip("/")
    modelo = modelo or os.getenv("OPENAI_MODEL", MODELO_PADRAO)
    try:
        resposta = httpx.post(
            f"{base_url}/chat/completions",
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            json={
                "model": modelo,
                "messages": mensagens,
                "temperature": 0.2,
            },
            timeout=timeout,
        )
        resposta.raise_for_status()
        dados = resposta.json()
        texto = dados["choices"][0]["message"]["content"]
        return texto.strip() if texto else None
    except Exception as exc:  # rede, 4xx/5xx, JSON inesperado...
        logger.warning("LLM indisponível (%s); usando modo extrativo.", exc)
        return None


def gerar_resposta(pergunta: str, contextos: list[dict]) -> str | None:
    """Gera a resposta com o LLM a partir dos trechos recuperados.

    ``contextos`` é a lista devolvida por ``rag.recuperar`` (com
    ``nome_arquivo`` e ``trecho``). Devolve None quando o LLM não está
    configurado ou falha — quem chama usa o modo extrativo.
    """
    if not llm_configurado() or not contextos:
        return None
    blocos = "\n\n".join(
        f"[Documento: {c['nome_arquivo']}]\n{c['trecho']}" for c in contextos
    )
    mensagens = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {
            "role": "user",
            "content": f"Pergunta: {pergunta}\n\nTrechos dos documentos:\n{blocos}",
        },
    ]
    return chat_completion(mensagens)
