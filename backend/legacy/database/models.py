# -*- coding: utf-8 -*-
import json
from datetime import datetime
from sqlalchemy import (create_engine, Column, Integer, String, Float, Text,
                        DateTime, UniqueConstraint, Index)
from sqlalchemy.orm import declarative_base, sessionmaker
from config import DB_PATH, AUTH_DB_PATH
from tenancy import TenantMixin, register_tenant_models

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

class OrdemServicoModel(TenantMixin, Base):
    __tablename__ = "ordens_servico"
    __table_args__ = (
        UniqueConstraint('tenant_id', 'numero', name='uq_os_tenant_numero'),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    numero = Column(String(20), nullable=False, index=True)
    # Fase 3: datas em ISO no banco; pt-BR só na apresentação.
    data = Column(String(20), default=lambda: datetime.now().strftime("%Y-%m-%d"))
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
    # Fase 4: textos opcionais exibidos no portal do cliente.
    previsao = Column(Text, default="")
    observacoes = Column(Text, default="")
    # Instante ISO da transição para FINALIZADA (base do prazo de 30 dias).
    finalizada_em = Column(String(30), default="")
    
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

class LivroCaixaModel(TenantMixin, Base):
    __tablename__ = "livro_caixa"

    id = Column(Integer, primary_key=True, autoincrement=True)
    data = Column(String(20), default=lambda: datetime.now().strftime("%Y-%m-%d"))
    tipo = Column(String(20), nullable=False) # ENTRADA ou SAÍDA
    categoria = Column(String(50), nullable=False)
    descricao = Column(String(200))
    valor = Column(Float, default=0.0)
    excluida = Column(Integer, default=0, nullable=False, server_default='0')

    def to_dict(self):
        return {
            "id": self.id,
            "data": self.data,
            "tipo": self.tipo,
            "categoria": self.categoria,
            "descricao": self.descricao,
            "valor": self.valor,
        }

class RecebimentoModel(TenantMixin, Base):
    __tablename__ = 'bg_recebimentos'
    __table_args__ = (
        UniqueConstraint('tenant_id', 'chave', name='uq_rec_tenant_chave'),
        Index('ix_rec_tenant_os', 'tenant_id', 'numero_os'),
    )
    id = Column(Integer, primary_key=True)
    numero_os = Column(String(20), nullable=False, index=True)
    valor_centavos = Column(Integer, nullable=False)
    data = Column(String(20), nullable=False)
    metodo = Column(String(30), nullable=False)
    chave = Column(String(64), nullable=False)


class EventoModel(TenantMixin, Base):
    __tablename__ = 'bg_eventos'
    id = Column(Integer, primary_key=True)
    data = Column(DateTime, default=datetime.utcnow)
    usuario_id = Column(Integer, nullable=False)
    acao = Column(String(50), nullable=False)
    alvo = Column(String(40))


class ChecklistModel(TenantMixin, Base):
    """Checklist IG-01: um por OS; o conteúdo variável fica em ``dados_json``."""
    __tablename__ = 'checklists'
    __table_args__ = (UniqueConstraint('tenant_id', 'numero_os', name='uq_chk_tenant_os'),)
    id = Column(Integer, primary_key=True)
    numero_os = Column(String(20), nullable=False, index=True)
    versao = Column(Integer, nullable=False, default=1)
    atualizado_em = Column(String(30), nullable=False)
    atualizado_por = Column(Integer, nullable=False)
    dados_json = Column(Text, nullable=False, default='{}')


class EstoqueItemModel(TenantMixin, Base):
    __tablename__ = 'estoque_itens'
    __table_args__ = (UniqueConstraint('tenant_id', 'codigo', name='uq_estoque_tenant_codigo'),)
    id = Column(Integer, primary_key=True)
    codigo = Column(String(40), nullable=False)
    nome = Column(String(200), nullable=False)
    unidade = Column(String(10), nullable=False, default='un')
    preco_compra_cent = Column(Integer, nullable=False, default=0)
    preco_venda_cent = Column(Integer, nullable=False, default=0)
    minimo_milli = Column(Integer, nullable=False, default=0)
    ativo = Column(Integer, nullable=False, default=1)


class EstoqueNotaModel(TenantMixin, Base):
    __tablename__ = 'estoque_notas'
    id = Column(Integer, primary_key=True)
    fornecedor = Column(String(200), nullable=False)
    numero = Column(String(40), nullable=False)
    serie = Column(String(10), nullable=False, default='')
    data_emissao = Column(String(20), nullable=False)
    data_entrada = Column(String(20), nullable=False, index=True)
    valor_total_cent = Column(Integer, nullable=False)
    observacao = Column(Text, default='')
    excluida = Column(Integer, nullable=False, default=0)
    criada_por = Column(Integer, nullable=False, default=0)


class EstoqueMovimentoModel(TenantMixin, Base):
    """Saldo do item = soma de ``quantidade_milli`` dos movimentos não excluídos."""
    __tablename__ = 'estoque_movimentos'
    __table_args__ = (Index('ix_estoque_mov_tenant_item', 'tenant_id', 'item_id'),)
    id = Column(Integer, primary_key=True)
    item_id = Column(Integer, nullable=False)
    tipo = Column(String(10), nullable=False)
    quantidade_milli = Column(Integer, nullable=False)
    preco_cent = Column(Integer, nullable=False, default=0)
    data = Column(String(20), nullable=False, index=True)
    nota_id = Column(Integer)
    motivo = Column(String(300), nullable=False, default='')
    os_numero = Column(String(20), default='')
    usuario_id = Column(Integer, nullable=False, default=0)
    excluido = Column(Integer, nullable=False, default=0)


class SequenciaModel(Base):
    __tablename__ = 'bg_sequencias'
    # Chave composta: cada tenant numera suas OS independentemente.
    tenant_id = Column(Integer, primary_key=True, nullable=False)
    nome = Column(String(30), primary_key=True)
    valor = Column(Integer, nullable=False)


# Back up old databases before adding columns. Existing business records are preserved.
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

engine = create_engine(f"sqlite:///{DB_PATH}", connect_args={"check_same_thread": False, "timeout": 30})

# Fase 1/T4: converte bancos legados (com backup e checagem de contagens) antes
# de qualquer acesso ORM, e só depois cria tabelas que ainda não existem.
from migrations.inicial import migrate, ensure_domain_seeds  # noqa: E402
from migrations.fotos import migrate_fotos  # noqa: E402
from migrations.datas import migrate_datas  # noqa: E402
from migrations.portal import migrate_portal  # noqa: E402
migrate(AUTH_DB_PATH, DB_PATH)
migrate_fotos(AUTH_DB_PATH, DB_PATH)

class NotificacaoModel(TenantMixin, Base):
    """Aviso gravado no servidor; quem pode ver é decidido por ``permissao``."""
    __tablename__ = 'notificacoes'
    __table_args__ = (UniqueConstraint('tenant_id', 'chave', name='uq_notif_tenant_chave'),)
    id = Column(Integer, primary_key=True)
    tipo = Column(String(30), nullable=False)
    titulo = Column(String(200), nullable=False)
    texto = Column(String(400), nullable=False, default='')
    os_numero = Column(String(20), nullable=False, default='')
    permissao = Column(String(30), nullable=False)
    autor_id = Column(Integer, nullable=False, default=0)
    chave = Column(String(80), nullable=True)  # só dos avisos que não podem repetir
    criada_em = Column(DateTime, default=datetime.utcnow, index=True)


class NotificacaoLeituraModel(TenantMixin, Base):
    __tablename__ = 'notificacoes_lidas'
    __table_args__ = (UniqueConstraint('tenant_id', 'notificacao_id', 'usuario_id', name='uq_notif_lida'),)
    id = Column(Integer, primary_key=True)
    notificacao_id = Column(Integer, nullable=False, index=True)
    usuario_id = Column(Integer, nullable=False)


register_tenant_models([
    OrdemServicoModel, LivroCaixaModel, RecebimentoModel, EventoModel,
    SequenciaModel, ChecklistModel, EstoqueItemModel, EstoqueNotaModel, EstoqueMovimentoModel,
    NotificacaoModel, NotificacaoLeituraModel,
])
Base.metadata.create_all(engine)
# Colunas novas em tabelas já existentes (create_all não altera tabelas).
with sqlite3.connect(DB_PATH) as _chk:
    if 'excluida' not in {r[1] for r in _chk.execute('PRAGMA table_info(livro_caixa)')}:
        _chk.execute('ALTER TABLE livro_caixa ADD COLUMN excluida INTEGER NOT NULL DEFAULT 0')
# A 003 roda depois do create_all para encontrar as tabelas mesmo em banco novo.
migrate_datas(AUTH_DB_PATH, DB_PATH)
# A 004 cria portal_links e as colunas de texto livre exibidas no portal.
migrate_portal(AUTH_DB_PATH, DB_PATH)
ensure_domain_seeds(AUTH_DB_PATH, DB_PATH)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
