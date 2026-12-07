from sqlalchemy import Column, DateTime, Float, ForeignKey, Integer, String, Text, func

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
