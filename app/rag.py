"""RAG (Retrieval-Augmented Generation) para a API de Gestão de Documentos.

Pipeline: chunking do texto extraído -> embeddings -> recuperação por
similaridade de cosseno -> resposta (LLM quando configurado, extrativa se não).

Embeddings (escolhidos por ``EMBEDDING_PROVIDER``):
- ``tfidf`` (padrão): TF-IDF implementado aqui mesmo, sem dependência nova.
  Funciona offline e é suficiente para o volume de um portfólio. Os vetores
  são calculados na hora da consulta, então não há nada para persistir.
- ``sentence-transformers``: embeddings densos (ex.: ``all-MiniLM-L6-v2``).
  Exige instalar ``sentence-transformers`` (e ``torch``) e definir
  ``EMBEDDING_MODEL``. Os vetores são salvos na tabela ``document_chunks``
  no upload. Se a biblioteca não estiver instalada, cai para TF-IDF com aviso.
"""
import logging
import math
import os
import re
from collections import Counter

logger = logging.getLogger(__name__)

TAMANHO_CHUNK = 500
SOBREPOSICAO_CHUNK = 100
TOP_K_PADRAO = 4

# Palavras que não ajudam a distinguir um trecho de outro.
STOPWORDS = {
    "a", "ao", "aos", "as", "com", "da", "das", "de", "do", "dos", "e", "em",
    "isso", "isto", "na", "nas", "no", "nos", "o", "os", "ou", "para", "por",
    "que", "se", "sem", "sua", "suas", "seu", "seus", "um", "uma", "uns",
    "umas", "qual", "quais", "como", "quando", "onde", "foi", "ser", "sao",
    "são", "esta", "este", "está", "essa", "esse", "me", "meu", "minha",
    "qual", "quanto", "quantos", "quanta", "quantas", "tem", "há", "mais",
    "menos", "muito", "pode", "poder", "sobre", "entre", "após", "antes",
    "valor", "total",  # aparecem em quase todo documento; não discriminam
}

_TOKEN_RE = re.compile(r"[a-zà-ú0-9]+")


def tokenizar(texto: str) -> list[str]:
    """Minúsculas, só letras/números, sem stopwords e sem tokens de 1-2 letras."""
    return [
        t for t in _TOKEN_RE.findall((texto or "").lower())
        if len(t) > 2 and t not in STOPWORDS
    ]


def chunk_text(texto: str, tamanho: int = TAMANHO_CHUNK, sobreposicao: int = SOBREPOSICAO_CHUNK) -> list[str]:
    """Divide o texto em pedaços de ~``tamanho`` caracteres, com sobreposição.

    O corte prefere fronteiras de palavra; o último pedaço nunca é vazio e o
    texto inteiro é coberto (nenhum trecho se perde).
    """
    texto = " ".join((texto or "").split())
    if not texto:
        return []
    if len(texto) <= tamanho:
        return [texto]
    chunks: list[str] = []
    inicio = 0
    while inicio < len(texto):
        fim = min(inicio + tamanho, len(texto))
        if fim < len(texto):
            corte = texto.rfind(" ", inicio, fim)
            if corte > inicio + tamanho // 2:
                fim = corte
        pedaço = texto[inicio:fim].strip()
        if pedaço:
            chunks.append(pedaço)
        if fim >= len(texto):
            break
        inicio = max(fim - sobreposicao, inicio + 1)
    return chunks


def cosseno(a: dict[str, float], b: dict[str, float]) -> float:
    """Similaridade de cosseno entre dois vetores esparsos (dict token -> peso)."""
    if not a or not b:
        return 0.0
    menor, maior = (a, b) if len(a) <= len(b) else (b, a)
    produto = sum(peso * maior.get(token, 0.0) for token, peso in menor.items())
    norma_a = math.sqrt(sum(v * v for v in a.values()))
    norma_b = math.sqrt(sum(v * v for v in b.values()))
    if norma_a == 0 or norma_b == 0:
        return 0.0
    return produto / (norma_a * norma_b)


class TfidfEmbedder:
    """TF-IDF clássico, ajustado ao corpus de chunks do usuário na consulta."""

    def __init__(self, corpus: list[str]):
        docs_tokens = [tokenizar(t) for t in corpus]
        n_docs = max(len(docs_tokens), 1)
        df: Counter = Counter()
        for tokens in docs_tokens:
            df.update(set(tokens))
        # idf suavizado: termos raros pesam mais, termos comuns pesam ~1.
        self.idf = {t: math.log((n_docs + 1) / (c + 1)) + 1.0 for t, c in df.items()}

    def vetor(self, texto: str) -> dict[str, float]:
        tokens = tokenizar(texto)
        if not tokens:
            return {}
        tf = Counter(tokens)
        total = len(tokens)
        return {t: (c / total) * self.idf.get(t, 1.0) for t, c in tf.items()}


class SentenceTransformerEmbedder:
    """Embeddings densos via sentence-transformers (opcional, pesado).

    O modelo é carregado uma única vez (lazy) e reutilizado. Sem a biblioteca
    instalada, o construtor levanta ImportError e quem chama cai para TF-IDF.
    """

    _modelo = None

    def __init__(self, model_name: str | None = None):
        from sentence_transformers import SentenceTransformer  # import tardio

        self.model_name = model_name or os.getenv("EMBEDDING_MODEL", "all-MiniLM-L6-v2")
        if SentenceTransformerEmbedder._modelo is None:
            logger.info("Carregando modelo de embeddings: %s", self.model_name)
            SentenceTransformerEmbedder._modelo = SentenceTransformer(self.model_name)
        self.modelo = SentenceTransformerEmbedder._modelo

    def vetores(self, textos: list[str]) -> list[list[float]]:
        return [list(map(float, v)) for v in self.modelo.encode(textos, normalize_embeddings=True)]

    def vetor(self, texto: str) -> list[float]:
        return self.vetores([texto])[0]


def _embedder_denso_disponivel() -> bool:
    try:
        import sentence_transformers  # noqa: F401
        return True
    except ImportError:
        return False


def get_embedder(corpus: list[str]):
    """Devolve o embedder ativo. TF-IDF é o padrão e o fallback de tudo."""
    provedor = os.getenv("EMBEDDING_PROVIDER", "tfidf").lower()
    if provedor == "sentence-transformers":
        if _embedder_denso_disponivel():
            return SentenceTransformerEmbedder()
        logger.warning(
            "EMBEDDING_PROVIDER=sentence-transformers, mas a biblioteca não está "
            "instalada. Caindo para TF-IDF. Instale com: "
            "pip install sentence-transformers"
        )
    return TfidfEmbedder(corpus)


def _cosseno_denso(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    produto = sum(x * y for x, y in zip(a, b))
    norma_a = math.sqrt(sum(x * x for x in a))
    norma_b = math.sqrt(sum(y * y for y in b))
    if norma_a == 0 or norma_b == 0:
        return 0.0
    return produto / (norma_a * norma_b)


def _chunks_do_usuario(db, user_id: int, document_id: int | None = None):
    """Chunks persistidos + gerados na hora para documentos sem indexação.

    Documentos enviados antes da v2 não têm chunks salvos; eles são gerados
    sob demanda a partir do texto extraído, sem gravar nada no banco.
    """
    from . import models

    query = db.query(models.DocumentChunk).filter(models.DocumentChunk.user_id == user_id)
    if document_id is not None:
        query = query.filter(models.DocumentChunk.document_id == document_id)
    chunks = query.order_by(models.DocumentChunk.document_id, models.DocumentChunk.indice).all()

    docs_q = db.query(models.Document).filter(models.Document.user_id == user_id)
    if document_id is not None:
        docs_q = docs_q.filter(models.Document.id == document_id)
    com_chunks = {c.document_id for c in chunks}
    for doc in docs_q.all():
        if doc.id not in com_chunks:
            for i, trecho in enumerate(chunk_text(doc.texto_extraido or "")):
                chunks.append(models.DocumentChunk(document_id=doc.id, user_id=user_id, indice=i, texto=trecho))
    return chunks


def recuperar(db, user_id: int, pergunta: str, top_k: int = TOP_K_PADRAO, document_id: int | None = None) -> list[dict]:
    """Recupera os ``top_k`` trechos mais relevantes para a pergunta.

    Devolve uma lista de dicts: ``documento_id``, ``nome_arquivo``, ``indice``,
    ``trecho`` e ``score`` (similaridade de cosseno, 0 a 1). Lista vazia quando
    nenhum trecho tem qualquer termo em comum com a pergunta.
    """
    from . import models

    chunks = _chunks_do_usuario(db, user_id, document_id)
    if not chunks or not (pergunta or "").strip():
        return []

    docs_por_id = {
        d.id: d
        for d in db.query(models.Document)
        .filter(models.Document.user_id == user_id).all()
    }

    def texto_para_busca(chunk) -> str:
        """Chunk + metadados (tipo e nome do arquivo) para a recuperação.

        Chunks novos já são indexados com os metadados; esta augmentação na
        consulta cobre documentos antigos, indexados antes dessa mudança,
        sem exigir reupload. O trecho devolvido/citado continua sendo o
        texto original do chunk.
        """
        doc = docs_por_id.get(chunk.document_id)
        if doc is None or chunk.texto.startswith("Tipo do documento:"):
            return chunk.texto
        return f"Tipo do documento: {doc.tipo}. Arquivo: {doc.nome_arquivo}. {chunk.texto}"

    textos = [texto_para_busca(c) for c in chunks]
    embedder = get_embedder(textos)

    if isinstance(embedder, SentenceTransformerEmbedder):
        import json

        vetores_chunks: list[list[float]] = []
        for c, texto in zip(chunks, textos):
            if c.embedding:
                try:
                    vetores_chunks.append(json.loads(c.embedding))
                    continue
                except (ValueError, TypeError):
                    pass
            vetores_chunks.append(embedder.vetor(texto))
        vetor_pergunta = embedder.vetor(pergunta)
        scores = [_cosseno_denso(v, vetor_pergunta) for v in vetores_chunks]
    else:
        vetores_chunks = [embedder.vetor(t) for t in textos]
        vetor_pergunta = embedder.vetor(pergunta)
        scores = [cosseno(v, vetor_pergunta) for v in vetores_chunks]

    ranqueados = sorted(
        ((score, c) for score, c in zip(scores, chunks) if score > 0),
        key=lambda par: par[0],
        reverse=True,
    )[:top_k]

    return [
        {
            "documento_id": c.document_id,
            "nome_arquivo": (docs_por_id.get(c.document_id).nome_arquivo if docs_por_id.get(c.document_id) else f"documento {c.document_id}"),
            "indice": c.indice,
            "trecho": c.texto,
            "score": round(score, 4),
        }
        for score, c in ranqueados
    ]
