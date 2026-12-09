from sqlalchemy import Column, DateTime, Float, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import relationship

from .database import Base


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    nome = Column(String, nullable=False)
    email = Column(String, unique=True, index=True, nullable=False)
    senha_hash = Column(String, nullable=False)
    criado_em = Column(DateTime(timezone=True), server_default=func.now())


class Document(Base):
    __tablename__ = "documents"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    nome_arquivo = Column(String, nullable=False)
    tipo = Column(String, nullable=False, default="outro")  # nota_fiscal | recibo | contrato | outro
    valor_total = Column(Float, nullable=True)
    data_documento = Column(String, nullable=True)  # AAAA-MM-DD, quando extraído/informado
    texto_extraido = Column(Text, nullable=True, default="")
    criado_em = Column(DateTime(timezone=True), server_default=func.now())

    # Ao apagar o documento, os chunks vão junto.
    chunks = relationship("DocumentChunk", cascade="all, delete-orphan", back_populates="document")


class DocumentChunk(Base):
    """Pedaço de texto de um documento, usado pelo RAG (v2).

    ``embedding`` guarda o vetor denso em JSON quando o provedor é
    sentence-transformers; no TF-IDF (padrão) fica nulo, porque os vetores
    são calculados na hora da consulta a partir do corpus.
    """

    __tablename__ = "document_chunks"

    id = Column(Integer, primary_key=True, index=True)
    document_id = Column(Integer, ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    indice = Column(Integer, nullable=False, default=0)
    texto = Column(Text, nullable=False)
    embedding = Column(Text, nullable=True)
    criado_em = Column(DateTime(timezone=True), server_default=func.now())

    document = relationship("Document", back_populates="chunks")
