# -*- coding: utf-8 -*-
"""Portal público do cliente (Fase 4/T4).

Regras de ouro:

* o token de acesso é gerado com ``secrets.token_urlsafe(24)`` e **somente** o
  SHA-256 dele é gravado (``portal_links.token_hash``). O texto claro aparece
  uma vez na criação e dentro do QR do adesivo — nunca em log, auditoria, e
  muito menos em URL de imagem;
* o único identificador de oficina é o ``tenant_id`` **da linha do link**.
  Nenhum parâmetro da URL pública é usado para escolher oficina, OS ou dados;
* a resposta pública é uma lista branca de campos. Documento do cliente,
  usuários internos, eventos de auditoria, caixa/recebimentos/saldo/ISS,
  configuração fiscal e links de outros veículos/oficinas nunca entram;
* 404 (inexistente) e 410 (revogado/expirado) têm corpo idêntico e genérico.

A tabela é criada pela migração versionada 004 (com backup prévio). Esta
função apenas garante o schema em bancos criados fora do fluxo normal.
"""
import base64
import hashlib
import hmac
import html
import io
import json
import logging
import os
import re
import secrets
import sqlite3
import sys
import time
import urllib.parse
from contextlib import closing, contextmanager
from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

BASE = Path(__file__).resolve().parent
if str(BASE / 'legacy') not in sys.path:
    sys.path.insert(0, str(BASE / 'legacy'))

from config import AUTH_DB_PATH, DB_PATH, IMG_DIR  # noqa: E402
from fotos_store import resolver_path, tenant_dir  # noqa: E402
import revix_platform as plataforma  # noqa: E402

# --- contrato público -------------------------------------------------------
TIPOS = ('VEICULO', 'OS')
DIAS_VEICULO = 180
DIAS_POS_FINALIZADA = 30
LIMITE_TOKEN = 30          # requisições por token/minuto
LIMITE_IP = 120            # requisições por IP/minuto
JANELA_LIMITE = 60.0
MAX_FOTOS = 10

CSP = ("default-src 'none'; img-src data: 'self' https:; "
       "style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'; "
       "frame-ancestors 'none'; object-src 'none'")
HEADERS = {
    'Cache-Control': 'no-store, max-age=0',
    'Referrer-Policy': 'no-referrer',
    'X-Robots-Tag': 'noindex,nofollow',
    'Content-Security-Policy': CSP,
}
ERRO_PUBLICO = {'detail': 'Link indisponível.'}
ERRO_LIMITE = {'detail': 'Muitas tentativas. Tente novamente em alguns instantes.'}
_TOKEN_RE = re.compile(r'^[A-Za-z0-9_-]{16,128}$')

# Texto livre digitado na oficina nunca pode reintroduzir um documento na
# página pública. Remove rótulos e formatos de CPF/CNPJ antes de escapar HTML.
# Defesa em profundidade (não é a barreira principal: a lista branca é).
# Aceita pontos, espaços, hífens e barra como separadores, além de dígitos puros.
_SEP = r'[\s.\-/]?'
_CNPJ_RE = re.compile(r'\b\d{2}%s\d{3}%s\d{3}%s\d{4}%s\d{2}\b' % ((_SEP,) * 4))
_CPF_RE = re.compile(r'\b\d{3}%s\d{3}%s\d{3}%s\d{2}\b' % ((_SEP,) * 3))
_ROTULOS_RE = re.compile(
    r'\b(?:cnpj|cpf|inscri[çc][aã]o\s+municipal|c[óo]digo\s+de\s+servi[çc]o|'
    r'saldo\s+caixa|recebimento|auditoria|iss)\b\s*[:=;-]?\s*', re.IGNORECASE)

# O token viaja na URL pública por construção. Nenhum log de acesso pode
# registrá-lo em claro: substitui-se por prefixo do SHA-256 antes do emit.
_LOG_PATH_RE = re.compile(r'/v/([A-Za-z0-9_-]{16,128})')
_LOG_QUERY_RE = re.compile(r'([?&][^=&\s]+=)([A-Za-z0-9_-]{16,128})')
LOG_PUBLICO = logging.getLogger('revix.access')


def redactar_caminho(caminho):
    """Troca tokens em path/query por ``hash:<12 primeiros do SHA-256>``."""
    texto = str(caminho or '')
    texto = _LOG_PATH_RE.sub(
        lambda m: '/v/hash:' + hashlib.sha256(m.group(1).encode('utf-8')).hexdigest()[:12],
        texto)
    return _LOG_QUERY_RE.sub(
        lambda m: m.group(1) + 'hash:' +
        hashlib.sha256(m.group(2).encode('utf-8')).hexdigest()[:12], texto)


class RedacaoTokenFilter(logging.Filter):
    """Filtro instalado nos loggers uvicorn.access e revix.access."""

    def filter(self, record):
        if isinstance(record.msg, str):
            record.msg = redactar_caminho(record.msg)
        if isinstance(record.args, dict):
            record.args = {k: redactar_caminho(v) if isinstance(v, str) else v
                           for k, v in record.args.items()}
        elif isinstance(record.args, tuple):
            record.args = tuple(redactar_caminho(a) if isinstance(a, str) else a
                                for a in record.args)
        return True


def instalar_filtro_logs():
    for nome in ('uvicorn.access', 'revix.access'):
        logger = logging.getLogger(nome)
        if not any(isinstance(f, RedacaoTokenFilter) for f in logger.filters):
            logger.addFilter(RedacaoTokenFilter())


def log_acesso(metodo, caminho, status, milissegundos):
    """Log próprio, já com o caminho redacionado pelo chamador."""
    LOG_PUBLICO.info('%s %s %s %.1fms', metodo, redactar_caminho(caminho),
                     status, milissegundos)


# --- persistência -----------------------------------------------------------
def validar_tenant(tenant_id):
    if not isinstance(tenant_id, int) or isinstance(tenant_id, bool) or tenant_id <= 0:
        raise PermissionError('Tenant inválido para links do portal.')
    return tenant_id


@contextmanager
def _connect():
    Path(DB_PATH).parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(DB_PATH, timeout=30)
    db.row_factory = sqlite3.Row
    db.execute('PRAGMA busy_timeout=30000')
    try:
        # Defensivo: a migração 004 normalmente já fez isso no startup.
        db.execute('''CREATE TABLE IF NOT EXISTS portal_links (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            tenant_id INTEGER NOT NULL,
            tipo TEXT NOT NULL CHECK (tipo IN ('VEICULO','OS')),
            os_id INTEGER,
            placa TEXT NOT NULL DEFAULT '',
            token_hash TEXT NOT NULL,
            criado_por INTEGER,
            criado_em TEXT NOT NULL,
            expira_em TEXT,
            revogado_em TEXT,
            ultimo_acesso_em TEXT,
            sticker_pdf BLOB,
            UNIQUE (tenant_id, token_hash))''')
        db.execute('CREATE INDEX IF NOT EXISTS ix_portal_links_token_hash '
                   'ON portal_links(token_hash)')
        with db:
            yield db
    finally:
        db.close()


def hash_token(token):
    return hashlib.sha256(str(token).encode('utf-8')).hexdigest()


def agora_iso():
    """Instante UTC em ISO, usado também por services.py ao finalizar uma OS."""
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def _agora():
    return agora_iso()


def _para_datetime(valor):
    if not valor:
        return None
    try:
        return datetime.fromisoformat(str(valor))
    except (TypeError, ValueError):
        return None


def _expiracao_os(status, finalizada_em=None):
    """30 dias após a **finalização**, não após a abertura da OS.

    ``finalizada_em`` é gravado por services.py na transição para FINALIZADA.
    Sem esse instante (banco legado) usa-se o momento da consulta — nunca a
    data de abertura, que poderia expirar o link imediatamente. O chamador
    grava esse fallback apenas uma vez; acessos posteriores não o renovam.
    """
    if str(status or '').strip().upper() != 'FINALIZADA':
        return None
    momento = _para_datetime(finalizada_em) or datetime.now(timezone.utc)
    return (momento + timedelta(days=DIAS_POS_FINALIZADA)).replace(
        hour=23, minute=59, second=59, microsecond=0,
        tzinfo=timezone.utc).isoformat(timespec='seconds')


def _linha_os(db, tenant_id, os_id):
    return db.execute('''SELECT id,numero,status,data,finalizada_em,veic_marca,veic_modelo,
        veic_placa,veic_cor,veic_km,defeito,diagnostico,pecas_json,servicos_json,
        valor_pecas,valor_servicos,desconto_tipo,desconto_valor,previsao,observacoes
        FROM ordens_servico WHERE tenant_id=? AND id=? AND excluida=0''',
        (tenant_id, int(os_id))).fetchone()


def criar_link(tenant_id, tipo, os_id=None, placa='', criado_por=None,
               substituir_id=None):
    """Cria link; ``substituir_id`` é revogado na MESMA transação.

    Qualquer falha de validação acontece antes do BEGIN: o link antigo continua
    válido se a regeneração não puder ser concluída.
    """
    validar_tenant(tenant_id)
    if tipo not in TIPOS:
        raise ValueError("Tipo inválido. Use 'VEICULO' ou 'OS'.")
    agora = _agora()
    os_row = None
    if tipo == 'OS':
        if not isinstance(os_id, int) or isinstance(os_id, bool) or os_id <= 0:
            raise ValueError('Informe a OS do link.')
        with closing(sqlite3.connect(DB_PATH, timeout=30)) as db:
            db.row_factory = sqlite3.Row
            os_row = _linha_os(db, tenant_id, os_id)
        if not os_row:
            raise ValueError('OS indisponível nesta oficina.')
        placa = str(placa or os_row['veic_placa'] or '').strip().upper()[:20]
        expira_em = _expiracao_os(os_row['status'], os_row['finalizada_em'])
    else:
        placa = str(placa or '').strip().upper()[:20]
        if not placa:
            raise ValueError('Informe a placa do veículo.')
        expira_em = (datetime.now(timezone.utc) + timedelta(days=DIAS_VEICULO)
                     ).isoformat(timespec='seconds')
        os_id = None
    if substituir_id is not None and (not isinstance(substituir_id, int)
                                      or isinstance(substituir_id, bool)
                                      or substituir_id <= 0):
        raise ValueError('Link para substituir inválido.')

    token = secrets.token_urlsafe(24)
    digest = hash_token(token)
    with _connect() as db:
        db.execute('BEGIN IMMEDIATE')
        if substituir_id is not None:
            db.execute('UPDATE portal_links SET revogado_em=? '
                       'WHERE tenant_id=? AND id=? AND revogado_em IS NULL',
                       (agora, tenant_id, substituir_id))
        db.execute('''INSERT INTO portal_links
            (tenant_id,tipo,os_id,placa,token_hash,criado_por,criado_em,expira_em)
            VALUES (?,?,?,?,?,?,?,?)''',
            (tenant_id, tipo, os_id, placa, digest, criado_por, agora, expira_em))
        novo_id = int(db.execute('SELECT last_insert_rowid()').fetchone()[0])
    return {'id': novo_id, 'tenant_id': tenant_id, 'tipo': tipo,
            'os_id': os_id, 'numero_os': os_row['numero'] if os_row else None,
            'placa': placa, 'criado_em': agora, 'expira_em': expira_em,
            'revogado_em': None, 'ultimo_acesso_em': None, 'token': token}


def listar_links(tenant_id):
    """Metadados do tenant: nunca token, hash ou PDF."""
    validar_tenant(tenant_id)
    with _connect() as db:
        linhas = db.execute('''SELECT p.id,p.tipo,p.os_id,p.placa,p.criado_por,
            p.criado_em,p.expira_em,p.revogado_em,p.ultimo_acesso_em,o.numero
            FROM portal_links p LEFT JOIN ordens_servico o
              ON o.id=p.os_id AND o.tenant_id=p.tenant_id
            WHERE p.tenant_id=? ORDER BY p.id DESC''', (tenant_id,)).fetchall()
    return [{
        'id': int(r['id']), 'tipo': r['tipo'], 'os_id': r['os_id'],
        'numero_os': r['numero'], 'placa': r['placa'],
        'criado_por': r['criado_por'], 'criado_em': r['criado_em'],
        'expira_em': r['expira_em'], 'revogado_em': r['revogado_em'],
        'ultimo_acesso_em': r['ultimo_acesso_em'],
        'situacao': ('revogado' if r['revogado_em'] else
                     'expirado' if _expirada(r['expira_em']) else 'ativo'),
    } for r in linhas]


def _expirada(valor):
    expira = _para_datetime(valor)
    return expira is not None and datetime.now(timezone.utc) >= expira


def revogar_link(tenant_id, link_id):
    validar_tenant(tenant_id)
    with _connect() as db:
        cur = db.execute('UPDATE portal_links SET revogado_em=? '
                         'WHERE tenant_id=? AND id=? AND revogado_em IS NULL',
                         (_agora(), tenant_id, int(link_id)))
        return cur.rowcount > 0


def revogar_os_sql(tenant_id, os_id, agora=None):
    """SQL executado por services.py DENTRO da transação de exclusão da OS."""
    validar_tenant(tenant_id)
    return ('UPDATE portal_links SET revogado_em=:agora '
            'WHERE tenant_id=:tid AND os_id=:oid AND revogado_em IS NULL',
            {'agora': agora or _agora(), 'tid': tenant_id, 'oid': int(os_id)})


def limpar_expiracao_os_sql(tenant_id, os_id):
    """SQL executado por services.py ao reabrir uma OS (mesma transação)."""
    validar_tenant(tenant_id)
    return ('UPDATE portal_links SET expira_em=NULL '
            'WHERE tenant_id=:tid AND os_id=:oid AND revogado_em IS NULL',
            {'tid': tenant_id, 'oid': int(os_id)})


def expirar_os_sql(tenant_id, os_id, expira_em, forcar=False):
    """SQL executado por services.py ao finalizar/re-finalizar uma OS.

    ``expira_em < :expira`` estende o prazo (re-finalização sempre produz uma
    data posterior). ``forcar=1`` cobre transições de status em que o relógio
    ou os dados legados deixaram uma expiração futura inconsistente.
    """
    validar_tenant(tenant_id)
    return ('UPDATE portal_links SET expira_em=:expira '
            'WHERE tenant_id=:tid AND os_id=:oid AND revogado_em IS NULL '
            'AND (:forcar=1 OR expira_em IS NULL OR expira_em<:expira)',
            {'expira': expira_em, 'forcar': 1 if forcar else 0,
             'tid': tenant_id, 'oid': int(os_id)})


def guardar_sticker(tenant_id, link_id, pdf):
    validar_tenant(tenant_id)
    if not isinstance(pdf, (bytes, bytearray)):
        raise ValueError('PDF inválido.')
    with _connect() as db:
        db.execute('UPDATE portal_links SET sticker_pdf=? '
                   'WHERE tenant_id=? AND id=?',
                   (bytes(pdf), tenant_id, int(link_id)))


def obter_sticker(tenant_id, link_id):
    validar_tenant(tenant_id)
    with _connect() as db:
        linha = db.execute('SELECT sticker_pdf FROM portal_links '
                           'WHERE tenant_id=? AND id=? AND revogado_em IS NULL',
                           (tenant_id, int(link_id))).fetchone()
    return bytes(linha['sticker_pdf']) if linha and linha['sticker_pdf'] else None


# --- limite de requisições --------------------------------------------------
# Contadores em SQLite compartilhado: todos os workers/processos veem a mesma
# janela. BEGIN IMMEDIATE serializa a leitura/escrita, então não há corrida
# entre sum()/append() e a multiplicação de limite por worker.
@contextmanager
def _rate_connect():
    Path(DB_PATH).parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(DB_PATH, timeout=30)
    db.row_factory = sqlite3.Row
    db.execute('PRAGMA busy_timeout=30000')
    try:
        db.execute('''CREATE TABLE IF NOT EXISTS portal_rate_limits (
            chave TEXT PRIMARY KEY, janela_inicio REAL NOT NULL, total INTEGER NOT NULL)''')
        with db:
            yield db
    finally:
        db.close()


def _consumir(db, chave, limite, agora):
    linha = db.execute('SELECT janela_inicio,total FROM portal_rate_limits '
                       'WHERE chave=?', (chave,)).fetchone()
    if linha and agora - float(linha['janela_inicio']) < JANELA_LIMITE:
        if int(linha['total']) >= limite:
            return False
        db.execute('UPDATE portal_rate_limits SET total=total+1 WHERE chave=?', (chave,))
    else:
        db.execute('''INSERT INTO portal_rate_limits(chave,janela_inicio,total)
            VALUES (?,?,1) ON CONFLICT(chave) DO UPDATE SET
            janela_inicio=excluded.janela_inicio, total=1''', (chave, agora))
    return True


def verificar_limite(ip, token_hash):
    """True se permitido; False => 429. Chaves nunca contêm token em claro."""
    agora = time.time()
    chaves = ('ip:' + str(ip or 'desconhecido'), 'tok:' + str(token_hash))
    with _rate_connect() as db:
        db.execute('BEGIN IMMEDIATE')
        if not _consumir(db, chaves[0], LIMITE_IP, agora):
            return False
        if not _consumir(db, chaves[1], LIMITE_TOKEN, agora):
            return False
    return True


def resetar_limites():
    """Somente para testes: zera as janelas compartilhadas."""
    with _rate_connect() as db:
        db.execute('DELETE FROM portal_rate_limits')


# --- resolução do link ------------------------------------------------------
def resolver(token):
    """Devolve ('ok'|'gone'|'missing', linha). Nunca revela o motivo na API."""
    if not isinstance(token, str) or not _TOKEN_RE.fullmatch(token):
        return 'missing', None
    digest = hash_token(token)
    with _connect() as db:
        linha = db.execute('SELECT * FROM portal_links WHERE token_hash=? LIMIT 1',
                           (digest,)).fetchone()
        if not linha or not hmac.compare_digest(str(linha['token_hash']), digest):
            return 'missing', None
        tid = int(linha['tenant_id'])
        if linha['revogado_em']:
            return 'gone', linha
        os_row = None
        exp_final = linha['expira_em']
        if linha['tipo'] == 'OS':
            os_row = _linha_os(db, tid, linha['os_id'])
            if not os_row:
                return 'gone', linha
            # Reavalia ANTES de consultar expira_em gravado: reabrir + re-finalizar
            # deve renovar a validade, mesmo que o valor antigo estivesse no passado.
            exp = _expiracao_os(os_row['status'], os_row['finalizada_em'])
            if exp is None:
                if linha['expira_em']:
                    db.execute('UPDATE portal_links SET expira_em=NULL '
                               'WHERE id=? AND tenant_id=?', (linha['id'], tid))
                exp_final = None
            elif not os_row['finalizada_em']:
                # OS legada sem instante de finalização: o fallback usa "agora".
                # Grava UMA vez (se ainda não houver prazo) e nunca renova em
                # acessos posteriores — caso contrário o link nunca expiraria.
                if not linha['expira_em']:
                    db.execute('UPDATE portal_links SET expira_em=? '
                               'WHERE id=? AND tenant_id=?',
                               (exp, linha['id'], tid))
                    exp_final = exp
                else:
                    exp_final = linha['expira_em']
            else:
                if exp != linha['expira_em']:
                    db.execute('UPDATE portal_links SET expira_em=? '
                               'WHERE id=? AND tenant_id=?',
                               (exp, linha['id'], tid))
                exp_final = exp
        if _expirada(exp_final):
            return 'gone', linha
        db.execute('UPDATE portal_links SET ultimo_acesso_em=? WHERE id=? AND tenant_id=?',
                   (_agora(), linha['id'], tid))
    return 'ok', (linha, os_row)


# --- construção da resposta (lista branca) ---------------------------------
def _limpar_texto(valor, limite=2000):
    texto = str(valor or '')
    texto = _CNPJ_RE.sub('', texto)
    texto = _CPF_RE.sub('', texto)
    texto = _ROTULOS_RE.sub('', texto)
    return texto.strip()[:limite]


def _decimal(valor):
    try:
        return Decimal(str(valor or 0))
    except Exception:
        return Decimal(0)


def _cents(valor):
    return _decimal(valor).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)


def _itens(json_texto, rotulo):
    try:
        bruto = json.loads(str(json_texto or '[]'))
    except (ValueError, TypeError):
        bruto = []
    itens = []
    for item in bruto[:50] if isinstance(bruto, list) else []:
        if not isinstance(item, dict):
            continue
        desc = _limpar_texto(item.get('descricao') or item.get('desc') or '', 300)
        try:
            qtd = float(item.get('qtd', 1))
            unit = float(item.get('valor_unitario', item.get('unit', 0)))
        except (TypeError, ValueError):
            continue
        if not desc or qtd <= 0 or unit < 0:
            continue
        itens.append({'descricao': desc,
                      'qtd': round(qtd, 3),
                      'valor_unitario': float(_cents(unit)),
                      'total': float(_cents(_decimal(qtd) * _cents(unit)))})
    if not itens:
        legado = _cents(json_texto if isinstance(json_texto, (int, float)) else 0)
        if legado > 0:
            itens = [{'descricao': rotulo, 'qtd': 1,
                      'valor_unitario': float(legado), 'total': float(legado)}]
    return itens


def _fotos_publicas(tenant_id, os_numero):
    """Fotos marcadas publico_no_portal como data URI (sem URL/token)."""
    from PIL import Image
    tid = validar_tenant(tenant_id)
    resultado = []
    with closing(sqlite3.connect(DB_PATH, timeout=20)) as db:
        db.row_factory = sqlite3.Row
        linhas = db.execute('SELECT path FROM fotos WHERE tenant_id=? AND os_numero=? '
                            'AND publico_no_portal=1 ORDER BY id LIMIT ?',
                            (tid, str(os_numero or ''), MAX_FOTOS)).fetchall()
    for linha in linhas:
        try:
            caminho = resolver_path(linha['path'])
            if not caminho.is_relative_to(tenant_dir(tid)) or not caminho.is_file():
                continue
            if caminho.stat().st_size > 8 * 1024 * 1024:
                continue
            with Image.open(caminho) as imagem:
                imagem.thumbnail((900, 900))
                if imagem.mode not in ('RGB', 'L'):
                    imagem = imagem.convert('RGB')
                buffer = io.BytesIO()
                imagem.save(buffer, format='JPEG', quality=72, optimize=True)
            resultado.append('data:image/jpeg;base64,' +
                             base64.b64encode(buffer.getvalue()).decode('ascii'))
        except (OSError, ValueError, RuntimeError):
            continue
    return resultado


def _status(status):
    texto = str(status or '').strip().upper()
    return {'ORCAMENTO': 'ORÇAMENTO', 'EM EXECUCAO': 'EM EXECUÇÃO'}.get(texto, texto or '—')


def construir_payload(link, os_row, base_url=''):
    tid = int(link['tenant_id'])
    branding = plataforma.branding_publico(tid)
    logo = str(branding.get('logo') or '')
    if not re.fullmatch(r'/[\w./-]{1,200}', logo) and not re.fullmatch(
            r'https://[\w.-]{1,200}/[\w./?=&%-]{0,300}', logo):
        logo = ''
    # Telefone é convertido só para dígitos: o redator de CPF não se aplica
    # aqui (um telefone de 11 dígitos tem o mesmo formato de um CPF).
    telefone = re.sub(r'\D', '', str(branding.get('telefone') or ''))[:20]
    oficina = {'nome': _limpar_texto(branding.get('nome'), 120),
               'telefone': telefone, 'logo': logo}
    whatsapp = None
    if 10 <= len(telefone) <= 13:
        numero_os = str(os_row['numero']) if os_row else ''
        placa = str(link['placa'] or '')
        mensagem = "Olá! Refiro-me à OS %s do veículo %s." % (numero_os, placa)
        whatsapp = {'url': 'https://wa.me/%s?text=%s' % (
            telefone, urllib.parse.quote(mensagem, safe='')), 'texto': mensagem}

    veiculo = {'marca': '', 'modelo': '', 'placa': '', 'cor': '', 'km': ''}
    pecas, servicos = [], []
    totais = {'subtotal': 0.0, 'desconto_aplicado': 0.0, 'total': 0.0}
    numero_os = None
    status = ''
    defeito = diagnostico = previsao = observacoes = ''
    data_os = ''
    if os_row is not None:
        veiculo = {chave: _limpar_texto(os_row['veic_' + chave], 60)
                   for chave in ('marca', 'modelo', 'placa', 'cor', 'km')}
        numero_os = str(os_row['numero'])
        status = _status(os_row['status'])
        data_os = str(os_row['data'] or '')[:10]
        defeito = _limpar_texto(os_row['defeito'])
        # Diagnóstico é "liberado": aparece depois do orçamento ser aprovado.
        diagnostico = (_limpar_texto(os_row['diagnostico'])
                       if status != 'ORÇAMENTO' else '')
        previsao = _limpar_texto(os_row['previsao'], 300)
        observacoes = _limpar_texto(os_row['observacoes'], 1000)
        pecas = _itens(os_row['pecas_json'], 'Peças e insumos')
        servicos = _itens(os_row['servicos_json'], 'Serviços')
        if not pecas and _cents(os_row['valor_pecas']) > 0:
            valor = float(_cents(os_row['valor_pecas']))
            pecas = [{'descricao': 'Peças e insumos', 'qtd': 1,
                      'valor_unitario': valor, 'total': valor}]
        if not servicos and _cents(os_row['valor_servicos']) > 0:
            valor = float(_cents(os_row['valor_servicos']))
            servicos = [{'descricao': 'Serviços', 'qtd': 1,
                         'valor_unitario': valor, 'total': valor}]
        subtotal = sum((_cents(i['total']) for i in pecas + servicos), Decimal(0))
        bruto = _decimal(os_row['desconto_valor'])
        desconto = (subtotal * bruto / 100 if os_row['desconto_tipo'] == 'percentual'
                    else bruto)
        desconto = max(Decimal(0), min(_cents(desconto), subtotal))
        totais = {'subtotal': float(subtotal),
                  'desconto_aplicado': float(_cents(desconto)),
                  'total': float(_cents(subtotal - desconto))}
    orcamento = status == 'ORÇAMENTO'
    linha_tempo = [{'data': data_os, 'titulo': 'Ordem registrada', 'descricao': ''}]
    if diagnostico:
        linha_tempo.append({'data': '', 'titulo': 'Diagnóstico liberado', 'descricao': ''})
    linha_tempo.append({'data': '', 'titulo': 'Situação atual', 'descricao': status})
    if previsao:
        linha_tempo.append({'data': '', 'titulo': 'Previsão', 'descricao': previsao})

    return {
        'tipo': link['tipo'], 'placa': _limpar_texto(link['placa'], 20),
        'oficina': oficina, 'veiculo': veiculo,
        'numero_os': numero_os, 'status': status, 'status_label': status,
        'data_os': data_os, 'linha_tempo': linha_tempo,
        'defeito': defeito, 'diagnostico': diagnostico,
        'previsao': previsao, 'observacoes': observacoes,
        'pecas': pecas, 'servicos': servicos,
        'subtotal': totais['subtotal'],
        'desconto_aplicado': totais['desconto_aplicado'],
        'total': totais['total'],
        'orcamento': orcamento,
        'orcamento_sujeito_a_alteracao': orcamento,
        'aviso_orcamento': ('Orçamento sujeito a alteração.' if orcamento else ''),
        'aviso_fiscal': 'Este documento não substitui documento fiscal.',
        'fotos': _fotos_publicas(tid, numero_os or ''),
        'whatsapp': whatsapp,
        'base_url': str(base_url or ''),
    }


def brl(valor):
    return 'R$ ' + ('%.2f' % float(valor or 0)).replace('.', ',')


def html_payload(p):
    """HTML autocontido, sem scripts e com rótulos legíveis por máquina."""
    e = html.escape
    partes = [
        '<!doctype html><html lang="pt-BR"><head><meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width,initial-scale=1">',
        '<title>%s — Portal do cliente</title>' % e(p['oficina']['nome']),
        '<style>',
        "body{margin:0;background:#f4f6fa;color:#1c273b;font:16px/1.5 Arial,sans-serif}",
        ".wrap{max-width:680px;margin:auto;padding:16px}",
        ".card{background:#fff;border:1px solid #e6eaf1;border-radius:14px;padding:18px;margin:12px 0}",
        ".top{display:flex;align-items:center;gap:12px}.logo{width:48px;height:48px;object-fit:contain}",
        "h1{font-size:24px;margin:0}h2{font-size:17px;margin:0 0 12px}h3{font-size:14px;margin:16px 0 6px}",
        ".muted{color:#6c7890;font-size:13px}.pill{display:inline-block;padding:5px 10px;border-radius:20px;background:#e8efff;color:#21489c;font-weight:700;font-size:12px}",
        ".grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}",
        ".item{border-bottom:1px solid #edf0f5;padding:9px 0;display:flex;justify-content:space-between;gap:10px}",
        ".item small{display:block;color:#6c7890}.total{display:flex;justify-content:space-between;font-weight:700;padding:8px 0}",
        ".grand{font-size:22px;color:#166b4a}.aviso{background:#fff4dc;border-radius:9px;padding:11px;font-size:13px}",
        ".fiscal{color:#6c7890;font-size:12px;margin:18px 0}.foto{width:100%;border-radius:9px;margin:7px 0}",
        ".btn{display:inline-block;background:#128c7e;color:#fff;border-radius:9px;padding:11px 16px;text-decoration:none;font-weight:700}",
        ".linha{border-left:3px solid #dbe3f0;padding:0 0 10px 12px;margin-left:5px}",
        "</style></head><body><main class=\"wrap\">",
    ]
    oficina = p['oficina']
    partes.append('<section class="card top">')
    if oficina['logo']:
        partes.append('<img class="logo" src="%s" alt="">' % e(oficina['logo'], quote=True))
    partes.append('<div><h1>%s</h1><div class="muted">%s</div></div></section>' % (
        e(oficina['nome']), e(oficina['telefone'])))
    if p['whatsapp']:
        partes.append('<section class="card"><a class="btn" rel="noopener noreferrer" '
                      'href="%s">Falar no WhatsApp</a></section>' %
                      e(p['whatsapp']['url'], quote=True))
    partes.append('<section class="card"><h2>Veículo</h2><div class="grid" data-campo="veiculo">')
    for rotulo, chave in (('Marca', 'marca'), ('Modelo', 'modelo'), ('Placa', 'placa'),
                          ('Cor', 'cor'), ('Quilômetros', 'km')):
        partes.append('<div><span class="muted">%s</span><br>%s</div>' %
                      (rotulo, e(p['veiculo'][chave] or '—')))
    partes.append('</div><h3>Ordem de serviço</h3><p>Número: <strong>%s</strong> · '
                  'Abertura: %s</p><span class="pill" data-campo="status">%s</span>' %
                  (e(p['numero_os'] or '—'), e(p['data_os'] or '—'), e(p['status_label'])))
    partes.append('<h3>Acompanhamento</h3>')
    for etapa in p['linha_tempo']:
        partes.append('<div class="linha"><strong>%s</strong> %s <span class="muted">%s</span></div>' %
                      (e(etapa['titulo']), e(etapa['data']), e(etapa['descricao'])))
    if p['defeito']:
        partes.append('<h3>Defeito informado</h3><p>%s</p>' % e(p['defeito']))
    if p['diagnostico']:
        partes.append('<h3>Diagnóstico</h3><p>%s</p>' % e(p['diagnostico']))
    if p['previsao']:
        partes.append('<h3>Previsão</h3><p>%s</p>' % e(p['previsao']))
    if p['observacoes']:
        partes.append('<h3>Observações</h3><p>%s</p>' % e(p['observacoes']))
    for titulo, chave in (('Peças e insumos', 'pecas'), ('Serviços', 'servicos')):
        partes.append('<section class="card"><h2>%s</h2>' % titulo)
        for item in p[chave]:
            partes.append('<div class="item" data-campo="valor_unitario"><span>%s '
                          '<small>%sx · unitário %s</small></span><strong>%s</strong></div>' %
                          (e(item['descricao']), e(str(item['qtd'])),
                           e(brl(item['valor_unitario'])), e(brl(item['total']))))
        partes.append('</section>')
    partes.append('<section class="card"><div class="total"><span>Subtotal</span><span>%s</span></div>'
                  '<div class="total" data-campo="desconto_aplicado"><span>Desconto aplicado</span>'
                  '<span>%s</span></div><div class="total grand" data-campo="total">'
                  '<span>Total</span><span>%s</span></div></section>' %
                  (e(brl(p['subtotal'])), e(brl(p['desconto_aplicado'])), e(brl(p['total']))))
    if p['orcamento']:
        partes.append('<div class="aviso">%s</div>' % e(p['aviso_orcamento']))
    for uri in p['fotos']:
        partes.append('<img class="foto" src="%s" alt="Foto do veículo">' %
                      e(uri, quote=True))
    partes.append('<p class="fiscal">%s</p></main></body></html>' % e(p['aviso_fiscal']))
    return ''.join(partes)


def qr_conteudo(token, base_url=''):
    """URL exata codificada no QR; usada também pelos testes."""
    return str(base_url or '').rstrip('/') + '/v/' + token


def gerar_sticker_pdf(token, base_url=''):
    """PDF com QR escaneável; o token NÃO aparece como texto no documento."""
    import qrcode
    from reportlab.lib.pagesizes import A6, landscape
    from reportlab.lib.utils import ImageReader
    from reportlab.pdfgen import canvas

    qr = qrcode.QRCode(version=None, error_correction=qrcode.constants.ERROR_CORRECT_M,
                       box_size=10, border=4)
    qr.add_data(qr_conteudo(token, base_url))
    qr.make(fit=True)
    imagem = qr.make_image(fill_color='black', back_color='white').convert('RGB')
    buffer = io.BytesIO()
    imagem.save(buffer, format='PNG')
    buffer.seek(0)

    saida = io.BytesIO()
    largura, altura = landscape(A6)
    pdf = canvas.Canvas(saida, pagesize=(largura, altura))
    pdf.setTitle('Adesivo portal do cliente')
    pdf_largura = min(largura - 40, altura - 40)
    pdf.drawImage(ImageReader(buffer), (largura - pdf_largura) / 2,
                  (altura - pdf_largura) / 2, pdf_largura, pdf_largura)
    pdf.save()
    return saida.getvalue()


def html_erro(mensagem):
    return ('<!doctype html><html lang="pt-BR"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            '<title>Portal do cliente</title></head><body><main style="max-width:480px;'
            'margin:15vh auto;font:16px Arial,sans-serif;text-align:center">'
            '<h1>Portal do cliente</h1><p>%s</p></main></body></html>' % html.escape(mensagem))
