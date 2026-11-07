# -*- coding: utf-8 -*-
import json
import os
from datetime import datetime
from sqlalchemy import create_engine, Column, Integer, String, Float, Text, DateTime
from sqlalchemy.orm import declarative_base, sessionmaker
from config import DB_PATH

def decode_items(value):
    from modules.os_helpers import decode_list
    # Old service double-serialized Python repr inside JSON.
    for _ in range(3):
        if not isinstance(value, str):
            break
        try:
            value = json.loads(value or '[]')
        except (ValueError, TypeError):
            break
    return decode_list(value)

Base = declarative_base()

class OrdemServicoModel(Base):
    __tablename__ = "ordens_servico"

    id = Column(Integer, primary_key=True, autoincrement=True)
    numero = Column(String(20), unique=True, nullable=False, index=True)
    data = Column(String(20), default=lambda: datetime.now().strftime("%d/%m/%Y"))
    status = Column(String(20), default="ABERTA")
    
    responsavel_id = Column(Integer, nullable=True)
    versao = Column(Integer, default=1, nullable=False)
    excluida = Column(Integer, default=0, nullable=False)

    # Cliente
    cliente_nome = Column(String(100), nullable=False)
    cliente_tel = Column(String(50))
    cliente_cep = Column(String(20))
    cliente_num = Column(String(20))
    cliente_bairro = Column(String(50))
    cliente_rua = Column(String(100))
    cliente_cidade = Column(String(100), default="")
    cliente_uf = Column(String(2), default="")
    
    # Veículo
    veic_marca = Column(String(50))
    veic_modelo = Column(String(50))
    veic_placa = Column(String(20))
    veic_cor = Column(String(30))
    veic_km = Column(String(30))
    
    # Diagnóstico
    defeito = Column(Text)
    diagnostico = Column(Text)
    
    # Itens armazenados como JSON
    pecas_json = Column(Text, default="[]")
    servicos_json = Column(Text, default="[]")
    fotos_json = Column(Text, default="[]")
    
    # Totais e separação fiscal
    valor_pecas = Column(Float, default=0.0)      # Base NF-e
    valor_servicos = Column(Float, default=0.0)   # Base NFS-e
    total = Column(Float, default=0.0)
    desconto_tipo = Column(String(10), default="valor")
    desconto_valor = Column(Float, default=0.0)

    @property
    def pecas_lista(self):
        return decode_items(self.pecas_json)

    @pecas_lista.setter
    def pecas_lista(self, val):
        self.pecas_json = json.dumps(val, ensure_ascii=False)

    @property
    def servicos_lista(self):
        return decode_items(self.servicos_json)

    @servicos_lista.setter
    def servicos_lista(self, val):
        self.servicos_json = json.dumps(val, ensure_ascii=False)

    @property
    def fotos(self):
        return decode_items(self.fotos_json)

    @fotos.setter
    def fotos(self, val):
        self.fotos_json = json.dumps(val, ensure_ascii=False)

    def to_dict(self):
        return {
            "id": self.id,
            "responsavel_id": self.responsavel_id,
            "versao": self.versao,
            "numero": self.numero,
            "data": self.data,
            "status": self.status,
            "cliente_nome": self.cliente_nome,
            "cliente_tel": self.cliente_tel,
            "cliente_cep": self.cliente_cep,
            "cliente_num": self.cliente_num,
            "cliente_bairro": self.cliente_bairro,
            "cliente_rua": self.cliente_rua,
            "cliente_cidade": self.cliente_cidade,
            "cliente_uf": self.cliente_uf,
            "veic_marca": self.veic_marca,
            "veic_modelo": self.veic_modelo,
            "veic_placa": self.veic_placa,
            "veic_cor": self.veic_cor,
            "veic_km": self.veic_km,
            "defeito": self.defeito,
            "diagnostico": self.diagnostico,
            "pecas_lista": self.pecas_lista,
            "servicos_lista": self.servicos_lista,
            "valor_pecas": self.valor_pecas,
            "valor_servicos": self.valor_servicos,
            "total": self.total,
            "desconto_tipo": self.desconto_tipo or "valor",
            "desconto_valor": self.desconto_valor or 0.0,
            "fotos": self.fotos,
        }

class LivroCaixaModel(Base):
    __tablename__ = "livro_caixa"

    id = Column(Integer, primary_key=True, autoincrement=True)
    data = Column(String(20), default=lambda: datetime.now().strftime("%d/%m/%Y"))
    tipo = Column(String(20), nullable=False) # ENTRADA ou SAÍDA
    categoria = Column(String(50), nullable=False)
    descricao = Column(String(200))
    valor = Column(Float, default=0.0)

    def to_dict(self):
        return {
            "id": self.id,
            "data": self.data,
            "tipo": self.tipo,
            "categoria": self.categoria,
            "descricao": self.descricao,
            "valor": self.valor,
        }

class RecebimentoModel(Base):
    __tablename__ = 'bg_recebimentos'
    id = Column(Integer, primary_key=True)
    numero_os = Column(String(20), nullable=False, index=True)
    valor_centavos = Column(Integer, nullable=False)
    data = Column(String(20), nullable=False)
    metodo = Column(String(30), nullable=False)
    chave = Column(String(64), unique=True, nullable=False)


class EventoModel(Base):
    __tablename__ = 'bg_eventos'
    id = Column(Integer, primary_key=True)
    data = Column(DateTime, default=datetime.utcnow)
    usuario_id = Column(Integer, nullable=False)
    acao = Column(String(50), nullable=False)
    alvo = Column(String(40))


class SequenciaModel(Base):
    __tablename__ = 'bg_sequencias'
    nome = Column(String(30), primary_key=True)
    valor = Column(Integer, nullable=False)


# The existing application remains on SQLite until all direct-SQL modules
# (auth, agenda, fiscal and backups) have PostgreSQL implementations.
# PostgreSQL mode is exclusively for the explicit schema preparation script.
from pathlib import Path
import sqlite3
from datetime import timezone

postgres_mode = os.environ.get("REVIX_DATABASE_BACKEND") == "postgresql"
if not postgres_mode:
    
    from pathlib import Path
    import sqlite3
    from datetime import timezone
    _database_path = Path(DB_PATH)
    if _database_path.exists():
        with sqlite3.connect(DB_PATH) as check:
            columns = {r[1] for r in check.execute('PRAGMA table_info(ordens_servico)')}
        missing = {'responsavel_id':'INTEGER', 'versao':'INTEGER NOT NULL DEFAULT 1', 'excluida':'INTEGER NOT NULL DEFAULT 0', 'cliente_cidade':"TEXT NOT NULL DEFAULT ''", 'cliente_uf':"TEXT NOT NULL DEFAULT ''", 'desconto_tipo':"TEXT NOT NULL DEFAULT 'valor'", 'desconto_valor':'REAL NOT NULL DEFAULT 0'}
        missing = {key: value for key, value in missing.items() if key not in columns}
        if columns and missing:
            backups = _database_path.parent / 'backups'
            backups.mkdir(exist_ok=True)
            backup_path = backups / ('antes_migracao_' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%f') + '.db')
            with sqlite3.connect(DB_PATH) as source, sqlite3.connect(backup_path) as destination:
                source.backup(destination)
            with sqlite3.connect(DB_PATH) as connection:
                connection.execute('BEGIN IMMEDIATE')
                current = {r[1] for r in connection.execute('PRAGMA table_info(ordens_servico)')}
                for name, sql_type in missing.items():
                    if name not in current:
                        connection.execute(f'ALTER TABLE ordens_servico ADD COLUMN {name} {sql_type}')

if postgres_mode:
    from sqlalchemy.engine import make_url
    url = os.environ.get("DATABASE_URL", "").strip()
    if not url:
        raise RuntimeError("DATABASE_URL is required in PostgreSQL preparation mode")
    parsed_url = make_url(url)
    if parsed_url.get_backend_name() != "postgresql":
        raise RuntimeError("DATABASE_URL must point to PostgreSQL")
    engine = create_engine(
        parsed_url.set(drivername="postgresql+psycopg"),
        pool_pre_ping=True,
        connect_args={"sslmode": "require", "options": "-c search_path=revix,public"},
    )
else:
    engine = create_engine(f"sqlite:///{DB_PATH}", connect_args={"check_same_thread": False, "timeout": 30})
    Base.metadata.create_all(engine)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
