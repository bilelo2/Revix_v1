"""Revix ERP HTTP API. Runs existing domain/business services with token-based ACLs."""
import os, sys, uuid, hmac, json, time, hashlib
from pathlib import Path
from urllib.parse import urlsplit
from contextlib import asynccontextmanager
from typing import Any, Literal

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE / 'legacy'))
from fastapi import FastAPI, Header, HTTPException, Depends, Request, UploadFile, File, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, HTMLResponse, Response
from fastapi.routing import APIRoute
from pydantic import BaseModel, Field, field_validator
from config import AUTH_DB_PATH, DEFAULT_TENANT_SLUG
from security.store import (Store, permissions_for, GENERIC_LOGIN_ERROR,
                            SESSION_SECONDS)
from database import services as svc
from utils.erros import NaoEncontrado
from modules.os_helpers import normalize_status, STATUS_OPTIONS
from utils import photos as fotos_utils
from backup_manager import (backup_global, list_global_backups,
                            GLOBAL_BACKUP_DENIED)
import agenda_financeira as agenda
from integracoes_financeiras import calcular_impostos, preparar_nfse
from fiscal_certificado import verificar_certificado
import fiscal_registry as fiscal
import fotos_store
from database import estoque, notificacoes
from checklist_catalogo import catalogo as catalogo_checklist
from checklist_modelos import ChecklistCorpo
import impressao
import idempotency
import portal
import cep as cep_service
import revix_platform as plataforma
import painel_plataforma as painel

store = Store(AUTH_DB_PATH)
@asynccontextmanager
async def lifespan(app):
    yield
app = FastAPI(title='BG Performance API', version='1.0.0', lifespan=lifespan)
# Fase 4 (revisão ALTO 2): token da URL /v/* nunca em claro em logs.
portal.instalar_filtro_logs()
origins = os.getenv('BG_CORS_ORIGINS', 'http://localhost:5173,http://127.0.0.1:5173').split(',')
app.add_middleware(CORSMiddleware, allow_origins=origins, allow_credentials=False,
                   allow_methods=['GET','POST','PUT','PATCH','DELETE'],
                   allow_headers=['Authorization','Content-Type','Idempotency-Key'],
                   expose_headers=['X-Total-Count'])


@app.middleware('http')
async def _log_acesso_redacionado(request, call_next):
    inicio = time.perf_counter()
    resposta = await call_next(request)
    caminho = request.url.path
    if request.url.query:
        caminho += '?' + request.url.query
    portal.log_acesso(request.method, caminho, resposta.status_code,
                      (time.perf_counter() - inicio) * 1000)
    return resposta


class IdempotencyRoute(APIRoute):
    """Envolve apenas os endpoints de escrita do contrato Fase 3.

    A checagem acontece antes da dependência de domínio; por isso a identidade
    é lida diretamente do token. Se o token for inválido, a requisição segue
    normalmente e a rota devolve o 401/403 de sempre.
    """

    def get_route_handler(self):
        original = super().get_route_handler()

        async def handler(request: Request):
            chave_bruta = request.headers.get('idempotency-key')
            if not chave_bruta or not idempotency.eh_idempotente(
                    request.method, request.url.path):
                return await original(request)
            autorizacao = request.headers.get('authorization', '')
            if not autorizacao.startswith('Bearer '):
                return await original(request)
            try:
                identidade = store.identity(autorizacao[7:])
            except PermissionError:
                return await original(request)
            if identidade['is_platform'] or not identidade.get('tenant_id'):
                return await original(request)
            try:
                chave = idempotency.validar_chave(chave_bruta)
            except ValueError as exc:
                return JSONResponse(status_code=422, content={'detail': str(exc)})
            corpo = await request.body()
            # Path + query string integram o alvo e o hash (BAIXO 7).
            alvo = request.url.path
            if request.url.query:
                alvo += '?' + request.url.query
            endpoint = '%s %s' % (request.method, alvo)
            tenant_id = int(identidade['tenant_id'])
            try:
                anterior, selo = idempotency.verificar(
                    tenant_id, chave, identidade['id'], endpoint,
                    idempotency.hash_payload(corpo, alvo.encode('utf-8')))
            except PermissionError as exc:
                return JSONResponse(status_code=403, content={'detail': str(exc)})
            if anterior is not None:
                return JSONResponse(status_code=anterior['status'], content=anterior['body'])
            try:
                resposta = await original(request)
            except Exception:
                idempotency.descartar(tenant_id, chave, selo)
                raise
            if 200 <= resposta.status_code < 300:
                try:
                    conteudo = json.loads(resposta.body)
                except (ValueError, TypeError, AttributeError):
                    conteudo = None
                if conteudo is not None:
                    idempotency.registrar(tenant_id, chave, resposta.status_code,
                                          conteudo, selo)
            return resposta

        return handler


app.router.route_class = IdempotencyRoute

@app.exception_handler(ValueError)
async def value_error_handler(request, exc):
    from fastapi.responses import JSONResponse
    return JSONResponse(status_code=422, content={'detail':str(exc)})
@app.exception_handler(NaoEncontrado)
async def nao_encontrado_handler(request, exc):
    return JSONResponse(status_code=404, content={'detail':str(exc)})
@app.exception_handler(PermissionError)
async def permission_error_handler(request, exc):
    from fastapi.responses import JSONResponse
    return JSONResponse(status_code=403, content={'detail':str(exc)})


# --- dependências de autenticação/autorização ------------------------------
# Um único caminho: não existe mais require() solto nas rotas. Toda rota de
# domínio usa tenant_user(), que exige token com tenant de oficina. Rotas de
# conta usam me_user() (oficina ou plataforma); backups globais e /platform/*
# usam dependências de plataforma.
def token(authorization: str|None = Header(default=None)):
    if not authorization or not authorization.startswith('Bearer '):
        raise HTTPException(status_code=401,detail='Entre no sistema.')
    return authorization[7:]


def user(t: str=Depends(token)):
    try:
        return store.identity(t)
    except PermissionError as ex:
        raise HTTPException(status_code=401,detail=str(ex)) from ex


def authenticated(permission: str|None=None, roles: set|None=None,
                  allow_must_change: bool=False):
    def dependencia(u=Depends(user)):
        # Senha provisória bloqueia QUALQUER rota, inclusive as de domínio.
        # A única exceção nominal é a própria troca de senha (e a leitura de
        # /auth/me, para o frontend saber que deve forçar a troca).
        if u['must_change'] and not allow_must_change:
            raise HTTPException(status_code=403,detail='Troque a senha provisória para continuar.')
        if permission and permission not in permissions_for(u['role']):
            raise HTTPException(status_code=403,detail='Acesso não autorizado.')
        if roles and u['role'] not in roles:
            raise HTTPException(status_code=403,detail='Acesso não autorizado.')
        return u
    dependencia.__name__ = 'authenticated'
    return dependencia


def tenant_user(permission: str|None=None, roles: set|None=None,
                allow_must_change: bool=False):
    def dependencia(u=Depends(authenticated(permission, roles, allow_must_change)),
                    t=Depends(token)):
        if u['must_change'] and not allow_must_change:
            raise HTTPException(status_code=403,detail='Troque a senha provisória para continuar.')
        if u['is_platform'] or u.get('tenant_id') is None:
            raise HTTPException(status_code=403,detail='Esta conta não possui tenant de oficina.')
        # Token bruto fica apenas no objeto interno da requisição; /auth/me o
        # remove antes de responder.
        return {**u, '_token': t}
    dependencia.__name__ = 'tenant_user'
    dependencia.__tenant_required__ = True
    return dependencia


def _token(u):
    return u.get('_token')


def platform_user():
    def dependencia(u=Depends(user)):
        if not u['is_platform'] or u['must_change']:
            raise HTTPException(status_code=403,detail='Acesso restrito à plataforma.')
        return u
    dependencia.__name__ = 'platform_user'
    dependencia.__platform_required__ = True
    return dependencia


def me_user(allow_must_change=False):
    """Sessão local (oficina ou plataforma): rotas de conta, nunca de domínio."""
    def dependencia(u=Depends(user), t=Depends(token)):
        if u['must_change'] and not allow_must_change:
            raise HTTPException(status_code=403, detail='Troque a senha provisória para continuar.')
        return {**u, '_token': t}
    dependencia.__name__ = 'me_user'
    dependencia.__session_required__ = True
    return dependencia


def global_backup_user():
    """Backups globais: plataforma apenas, nunca admin de oficina."""
    def dependencia(u=Depends(user)):
        if u['must_change']:
            raise HTTPException(status_code=403, detail='Troque a senha provisória para continuar.')
        if not u['is_platform']:
            raise HTTPException(status_code=403, detail=GLOBAL_BACKUP_DENIED)
        return u
    dependencia.__name__ = 'global_backup_user'
    dependencia.__platform_required__ = True
    return dependencia


class Login(BaseModel):
    username:str
    password:str
    tenant:str|None=None
class TenantSpec(BaseModel):
    slug:str
    nome:str
class AdminSpec(BaseModel):
    username:str
    name:str|None=None
    nome:str|None=None
    password:str
    email:str=""
class Init(BaseModel):
    tenant:TenantSpec|None=None
    admin:AdminSpec|None=None
    # Formato legado (um único tenant) ainda aceito por ferramentas locais.
    username:str|None=None
    name:str|None=None
    password:str|None=None
    email:str=""
class ChangePassword(BaseModel):
    old_password:str
    new_password:str
class RefreshRequest(BaseModel):
    refresh_token: str = Field(min_length=20, max_length=512)
class LogoutRequest(BaseModel):
    refresh_token: str|None = None
# Limites de tamanho (422 ao exceder): textos curtos 200, textos longos 5000,
# no máximo 200 itens por lista da OS.
T200=Field(default='', max_length=200)
class Order(BaseModel):
    numero:str|None=Field(default=None, max_length=20)
    versao:int|None=None
    status:str=Field(default='ORÇAMENTO', max_length=40)
    data:str|None=Field(default=None, max_length=20)
    cliente_nome:str=Field(max_length=200)
    cliente_documento:str=Field(default='', max_length=30)
    cliente_tel:str=Field(default='', max_length=40)
    cliente_cep:str=Field(default='', max_length=20)
    cliente_num:str=Field(default='', max_length=20)
    cliente_bairro:str=T200
    cliente_rua:str=T200
    cliente_cidade:str=T200
    cliente_uf:str=Field(default='', max_length=20)
    veic_marca:str=T200
    veic_modelo:str=T200
    veic_placa:str=Field(default='', max_length=20)
    veic_cor:str=Field(default='', max_length=60)
    veic_km:str=Field(default='', max_length=20)
    defeito:str=Field(default='', max_length=5000)
    diagnostico:str=Field(default='', max_length=5000)
    previsao:str=Field(default='', max_length=200)
    observacoes:str=Field(default='', max_length=5000)
    pecas_lista:list[dict[str,Any]]=Field(default_factory=list, max_length=200)
    servicos_lista:list[dict[str,Any]]=Field(default_factory=list, max_length=200)
    # Campos calculados/submetidos pelo frontend são ignorados (extra padrão),
    # mas estes dois precisam ser aceitos para persistir o desconto da OS.
    desconto_tipo:Literal['valor','percentual']='valor'
    desconto_valor:float=Field(default=0, ge=0)
    fotos:list[str]=Field(default_factory=list, max_length=40)
class OrderUpdate(Order):
    """PUT parcial: só os campos enviados mudam; o resto é preservado."""
    cliente_nome:str|None=Field(default=None, max_length=200)
class Work(BaseModel):
    diagnostico:str
    status:str
    versao:int
class Assignment(BaseModel):
    responsavel_id:int|None
    versao:int
class Payment(BaseModel):
    numero_os:str=Field(max_length=20)
    valor:float=Field(gt=0, le=1e9)
    data:str=Field(max_length=20)
    metodo:str=Field(max_length=30)
    chave:str|None=Field(default=None, max_length=64)
class Entry(BaseModel):
    tipo:str=Field(max_length=20)
    categoria:str=Field(max_length=60)
    descricao:str=Field(default='', max_length=2000)
    valor:float=Field(gt=0, le=1e9)
    data:str=Field(max_length=20)
class NewUser(BaseModel):
    username:str
    name:str
    role:str
    password:str
    email:str=""
class UserUpdate(BaseModel):
    name:str
    role:str
    active:bool
    email:str=""
class ResetPassword(BaseModel):
    password:str
    # Obrigatória quando o administrador redefine a PRÓPRIA senha.
    old_password:str|None=None
class RecoveryRequest(BaseModel):
    username:str
class RecoveryConfirm(BaseModel):
    username:str
    code:str
    new_password:str
    tenant:str|None=None
class TenantCreate(BaseModel):
    nome:str
    slug:str|None=None
    admin:AdminSpec
class TenantUpdate(BaseModel):
    nome:str|None=None
    ativo:bool|None=None
    slug:str|None=None  # presente (mesmo null) => 422: slug é imutável
class PlatformBootstrap(BaseModel):
    token:str
    username:str
    nome:str
    email:str=""
    password:str
class PlatformRecover(PlatformBootstrap):
    trocar_senha:bool=True  # True: força trocar a senha no primeiro acesso
class PortalLinkCreate(BaseModel):
    tipo: Literal['VEICULO','OS']
    os_id: int|None = Field(default=None, ge=1)
    placa: str|None = None
    # Regenerar: o novo token revoga o anterior na mesma transação.
    substituir_id: int|None = Field(default=None, ge=1)

@app.get('/api/health')
def health():return {'ok':True,'initialized':store.initialized()}
@app.post('/api/setup')
def setup(body:Init):
    if store.initialized():raise HTTPException(409,'Sistema já configurado.')
    if body.tenant is not None or body.admin is not None:
        if not body.tenant or not body.admin:
            raise HTTPException(422,'Informe tenant e administrador.')
        admin_name=body.admin.name or body.admin.nome
        if not admin_name:
            raise HTTPException(422,'Informe o nome do administrador.')
        store.bootstrap_tenant(body.tenant.slug,body.tenant.nome,body.admin.username,
                               admin_name,body.admin.password,body.admin.email)
        return {'ok':True}
    # Formato legado preservado: tenant padrão (T1/recuperação local).
    if not body.username or not body.name or not body.password:
        raise HTTPException(422,'Informe tenant e administrador.')
    store.bootstrap(body.username,body.name,body.password,body.email)
    return {'ok':True}
@app.post('/api/auth/login')
def login(body:Login):
    bloqueio=painel.mensagem_bloqueio_login(body.tenant or DEFAULT_TENANT_SLUG)
    if bloqueio:raise HTTPException(403,bloqueio)
    emitido=store.login(body.tenant or DEFAULT_TENANT_SLUG,body.username,body.password,
                        with_refresh=True)
    if not emitido:raise HTTPException(401,GENERIC_LOGIN_ERROR)
    return {**emitido, 'user':store.identity(emitido['token']),
            'expires_in':SESSION_SECONDS}


@app.post('/api/platform/login')
def platform_login(body: Login):
    """Login do admin da plataforma (conta criada via /api/platform/bootstrap).

    Mesma mensagem genérica de credenciais inválidas do login de oficina. O
    token devolvido tem ``is_platform=true`` e ``tenant_id=None``; rotas de
    domínio continuam recusando este token com 403.
    """
    emitido = store.platform_login(body.username, body.password, with_refresh=True)
    if not emitido:
        raise HTTPException(401, GENERIC_LOGIN_ERROR)
    return {**emitido, 'user': store.identity(emitido['token']),
            'expires_in': SESSION_SECONDS}


@app.post('/api/auth/refresh')
def refresh(body:RefreshRequest):
    """Renova access token sem senha; rotaciona a família de refresh.

    Reuso do refresh antigo revoga toda a família e exige novo login.
    """
    try:
        emitido=store.refresh(body.refresh_token)
    except PermissionError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    return {**emitido, 'expires_in':SESSION_SECONDS}


@app.post('/api/auth/recovery/confirm')
def recovery_confirm(body:RecoveryConfirm):
    store.confirm_password_recovery(body.username,body.code,body.new_password,body.tenant)
    return {'ok':True}

@app.get('/api/auth/me')
def me(u=Depends(me_user(allow_must_change=True))):
    return {**{k:v for k,v in u.items() if k != '_token'},
            'permissions':sorted(permissions_for(u['role']))}
@app.post('/api/auth/logout')
def logout(body:LogoutRequest|None=None, u=Depends(me_user())):
    store.logout(_token(u), body.refresh_token if body else None)
    return {'ok':True}
@app.post('/api/auth/password')
def password(body:ChangePassword,u=Depends(me_user(allow_must_change=True))):
    store.change_password(_token(u),body.old_password,body.new_password);return {'ok':True}

CAMPOS_BUSCA_OS = ('numero', 'cliente_nome', 'veic_placa', 'veic_marca',
                   'veic_modelo', 'defeito', 'diagnostico')


def _param_int(request:Request, nome:str, padrao:int):
    """Parâmetro vazio significa 'não informado'; inválido é 422."""
    bruto=request.query_params.get(nome)
    if bruto is None or not bruto.strip():
        return padrao
    try:
        return int(bruto.strip())
    except (TypeError, ValueError):
        raise HTTPException(status_code=422, detail='%s deve ser um número inteiro.' % nome) from None


def _lista_orders(u):
    tid=u['tenant_id']
    rows=svc.listar_ordens_servico(tid, _token(u))
    if u['role']=='mecanico':
        return rows  # papel técnico nunca recebe CPF/CNPJ do cliente
    return [{**row,'cliente_documento':fiscal.get_document(tid,row['numero'])} for row in rows]


@app.get('/api/orders')
def orders(request:Request, u=Depends(tenant_user('os.read'))):
    """Rota canônica: SEMPRE devolve ``{items,total,limit,offset}``."""
    rows=_lista_orders(u)
    limite=_param_int(request, 'limit', 50)
    deslocamento=_param_int(request, 'offset', 0)
    if not 1 <= limite <= 200:
        raise HTTPException(status_code=422, detail='limit deve estar entre 1 e 200.')
    if deslocamento < 0:
        raise HTTPException(status_code=422, detail='offset não pode ser negativo.')
    busca=(request.query_params.get('q') or '').strip()
    sit=(request.query_params.get('status') or '').strip()
    if len(busca) > 200:
        raise HTTPException(status_code=422, detail='q deve ter no máximo 200 caracteres.')
    filtradas=rows
    if sit:
        desejado=normalize_status(sit)
        if desejado not in STATUS_OPTIONS:
            raise HTTPException(status_code=422, detail='Status inválido.')
        filtradas=[row for row in filtradas if normalize_status(row['status'])==desejado]
    if busca:
        termo=busca.casefold()
        # Busca textual em Python: %, _, aspas e SQL são literais, não interpretados.
        filtradas=[row for row in filtradas if any(
            termo in str(row.get(campo) or '').casefold() for campo in CAMPOS_BUSCA_OS)]
    return {'items':filtradas[deslocamento:deslocamento+limite],
            'total':len(filtradas), 'limit':limite, 'offset':deslocamento}


@app.get('/api/orders/legacy/list')
def orders_legacy(u=Depends(tenant_user('os.read'))):
    """Modo legado explícito (array), compatibilidade temporária de callers."""
    return _lista_orders(u)

@app.get('/api/orders/next-number')
def next_number(u=Depends(tenant_user('os.write'))):
    return {'numero':svc.proximo_numero_os(u['tenant_id'], _token(u))}
@app.get('/api/orders/{numero}')
def order(numero:str,u=Depends(tenant_user('os.read'))):
    tid=u['tenant_id']
    row=svc.obter_os(tid,numero,_token(u))
    return {**row,'cliente_documento':fiscal.get_document(tid,numero)}
@app.post('/api/orders')
def save_order(body:Order,u=Depends(tenant_user('os.write'))):
    tid=u['tenant_id']
    payload=body.model_dump(exclude_none=True)
    doc=fiscal.validate_document(payload.pop('cliente_documento',''))
    saved=svc.salvar_ou_atualizar_os(tid,payload,_token(u))
    fiscal.set_document(tid,saved['numero'],doc)
    return {**saved,'cliente_documento':doc}
@app.put('/api/orders/{numero}')
def update_order(numero:str,body:OrderUpdate,u=Depends(tenant_user('os.write'))):
    tid=u['tenant_id']
    atual=svc.obter_os(tid,numero,_token(u))  # 404 se a OS não existir
    enviados=body.model_dump(exclude_unset=True,exclude_none=True)
    payload={k:v for k,v in atual.items() if k in Order.model_fields and k!='versao'}
    payload.update(enviados)
    payload['numero']=numero
    payload['versao']=enviados.get('versao')
    if 'cliente_documento' in enviados:
        doc=fiscal.validate_document(enviados['cliente_documento'])
        payload.pop('cliente_documento',None)
    else:
        doc=fiscal.get_document(tid,numero)
        payload.pop('cliente_documento',None)
    saved=svc.salvar_ou_atualizar_os(tid,payload,_token(u))
    fiscal.set_document(tid,saved['numero'],doc)
    return {**saved,'cliente_documento':doc}
@app.delete('/api/orders/{numero}')
def delete_order(numero:str,u=Depends(tenant_user('os.delete'))):
    svc.deletar_ordem_servico(u['tenant_id'],numero,_token(u));return {'ok':True}
@app.get('/api/mechanics')
def mechanics(u=Depends(tenant_user('os.assign'))):
    return svc.listar_mecanicos(u['tenant_id'],_token(u))
@app.put('/api/orders/{numero}/assign')
def assign_order(numero:str,body:Assignment,u=Depends(tenant_user('os.assign'))):
    svc.atribuir_os(u['tenant_id'],numero,body.responsavel_id,body.versao,_token(u));return {'ok':True}
@app.put('/api/orders/{numero}/work')
def work_order(numero:str,body:Work,u=Depends(tenant_user('os.work'))):
    svc.atualizar_trabalho(u['tenant_id'],numero,body.diagnostico,body.status,body.versao,_token(u));return {'ok':True}


class _UploadBytes:
    """Adapter dos arquivos multipart para as validações de utils.photos."""
    def __init__(self, blob):
        self._blob = blob

    def getvalue(self):
        return self._blob


async def _ler_upload_limitado(arquivo:UploadFile):
    """Rejeita >8 MB antes de alocar o arquivo inteiro em memória."""
    tamanho=getattr(arquivo, 'size', None)
    if tamanho is not None and tamanho > fotos_utils.MAX_BYTES:
        raise HTTPException(status_code=413, detail='Cada foto pode ter até 8 MB.')
    partes=[]
    total=0
    while True:
        pedaco=await arquivo.read(64 * 1024)
        if not pedaco:
            break
        total += len(pedaco)
        if total > fotos_utils.MAX_BYTES:
            raise HTTPException(status_code=413, detail='Cada foto pode ter até 8 MB.')
        partes.append(pedaco)
    return b''.join(partes)


@app.get('/api/checklist/catalogo')
def checklist_catalogo_rota(u=Depends(tenant_user('os.read'))):
    return catalogo_checklist()


@app.get('/api/orders/{numero}/checklist')
def checklist_ler(numero:str,u=Depends(tenant_user('os.read'))):
    return svc.obter_checklist(u['tenant_id'],numero,_token(u))


@app.put('/api/orders/{numero}/checklist')
def checklist_salvar(numero:str,body:ChecklistCorpo,u=Depends(tenant_user('os.read'))):
    try:
        return svc.salvar_checklist(u['tenant_id'],numero,body.dados.model_dump(),
                                    body.versao,_token(u))
    except svc.ConflitoChecklist as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@app.get('/api/orders/{numero}/print/{tipo}')
def imprimir_documento(numero:str,tipo:str,u=Depends(tenant_user('os.read'))):
    if tipo not in impressao.TIPOS:
        raise NaoEncontrado('Documento inexistente.')
    # O mecânico não recebe valores: só o checklist.
    if tipo!='checklist' and u['role']=='mecanico':
        raise HTTPException(status_code=403,detail='Acesso não autorizado.')
    tid=u['tenant_id']
    lido=svc.obter_checklist(tid,numero,_token(u))
    os_=lido['os'] if tipo=='checklist' else svc.obter_os(tid,numero,_token(u))
    return HTMLResponse(impressao.documento(tipo,tid,os_,lido['dados'],plataforma.branding_publico(tid)),
                        headers={'Cache-Control':'no-store'})


@app.get('/api/orders/{numero}/technical')
def order_technical(numero:str,u=Depends(tenant_user('os.read',roles={'mecanico'}))):
    """Mecânico, qualquer OS; contrato sem nenhum campo financeiro."""
    try:
        return svc.dados_tecnicos(u['tenant_id'],numero,_token(u))
    except PermissionError as exc:
        raise HTTPException(status_code=404, detail='OS indisponível para seu acesso.') from exc


_MIME_FOTOS={'.png':'image/png','.jpg':'image/jpeg','.jpeg':'image/jpeg','.webp':'image/webp'}


@app.get('/api/photos/{tenant_id}/{arquivo}')
def servir_foto(tenant_id:int, arquivo:str, u=Depends(tenant_user('os.read'))):
    """Serve a foto de uma OS apenas ao próprio tenant (Bearer obrigatório)."""
    if tenant_id!=u['tenant_id']:
        raise HTTPException(status_code=404, detail='Foto não encontrada.')
    caminho=fotos_store.localizar_para_servir(u['tenant_id'],arquivo)
    mime=_MIME_FOTOS.get(caminho.suffix.lower()) if caminho else None
    if not caminho or not mime:
        raise HTTPException(status_code=404, detail='Foto não encontrada.')
    try:
        dados=caminho.read_bytes()
    except OSError as exc:
        raise HTTPException(status_code=404, detail='Foto não encontrada.') from exc
    return Response(content=dados, media_type=mime, headers={
        'Cache-Control':'private, max-age=3600','X-Content-Type-Options':'nosniff'})


@app.post('/api/orders/{numero}/photos')
async def order_photos(numero:str, files:list[UploadFile]=File(...),
                       u=Depends(tenant_user('os.read'))):
    """Anexa fotos em IMG_DIR/<tenant_id>/ com publico_no_portal=0.

    Exige ``os.write`` ou ``os.work``; o mecânico não anexa a OS finalizada.
    """
    permitido=permissions_for(u['role'])
    if not ({'os.write','os.work'} & permitido):
        raise HTTPException(status_code=403, detail='Acesso não autorizado.')
    if not files:
        raise HTTPException(status_code=422, detail='Envie ao menos uma foto.')
    if len(files) > fotos_utils.MAX_FOTOS:
        raise HTTPException(status_code=422, detail='Envie no máximo 40 fotos por vez.')
    tid=u['tenant_id']
    try:
        svc.verificar_os_para_anexo(tid,numero,_token(u))
        existentes=fotos_store.listar_paths(tid,numero)
        if len(existentes)+len(files) > fotos_utils.MAX_FOTOS:
            raise ValueError('Esta OS já atingiu o limite de 40 fotos.')
        uploads=[_UploadBytes(await _ler_upload_limitado(arquivo)) for arquivo in files]
        permission='os.write' if 'os.write' in permitido else 'os.work'
        caminhos=fotos_utils.save_photos(tid,uploads,{},_token(u),
                                         os_numero=numero,permission=permission)
    except NaoEncontrado:
        raise
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    svc.registrar_evento(tid,u,'foto_anexada',numero)
    publicos=[svc.publico_foto(c) for c in caminhos]
    return {'numero':numero, 'fotos':publicos, 'total':len(publicos)}


@app.delete('/api/orders/{numero}/photos/{arquivo}')
def remover_foto_os(numero:str,arquivo:str,u=Depends(tenant_user('os.read'))):
    """Remove a foto da OS; exige os.write ou os.work (mecânico: OS não finalizada)."""
    fotos=svc.remover_foto(u['tenant_id'],numero,arquivo,_token(u))
    return {'numero':numero, 'fotos':fotos, 'total':len(fotos)}


class EstoqueItem(BaseModel):
    codigo:str=Field(min_length=1, max_length=40)
    nome:str=Field(min_length=1, max_length=200)
    unidade:str=Field(default='un', max_length=10)
    preco_compra:float=Field(default=0, ge=0)
    preco_venda:float=Field(default=0, ge=0)
    minimo:float=Field(default=0, ge=0)
    ativo:bool=True
class EstoqueNotaItem(BaseModel):
    item_id:int
    quantidade:float
    preco_unitario:float=Field(ge=0)
    preco_venda:float|None=Field(default=None, ge=0)
class EstoqueNota(BaseModel):
    fornecedor:str=Field(min_length=1, max_length=200)
    numero:str=Field(min_length=1, max_length=40)
    serie:str=Field(default='', max_length=10)
    data_emissao:str
    data_entrada:str
    valor_total:float=Field(ge=0)
    observacao:str=Field(default='', max_length=2000)
    itens:list[EstoqueNotaItem]=Field(min_length=1, max_length=200)
class EstoqueMov(BaseModel):
    item_id:int
    tipo:Literal['SAIDA','AJUSTE']
    quantidade:float
    motivo:str=Field(min_length=1, max_length=300)
    os_numero:str=Field(default='', max_length=20)
    data:str|None=None


@app.get('/api/notificacoes')
def notificacoes_listar(u=Depends(tenant_user('inicio'))):
    return notificacoes.listar(u['tenant_id'],_token(u))
@app.post('/api/notificacoes/lidas')
def notificacoes_todas(u=Depends(tenant_user('inicio'))):
    notificacoes.marcar_todas(u['tenant_id'],_token(u)); return {'ok':True}
@app.post('/api/notificacoes/{notificacao_id}/lida')
def notificacoes_lida(notificacao_id:int,u=Depends(tenant_user('inicio'))):
    notificacoes.marcar_lida(u['tenant_id'],notificacao_id,_token(u)); return {'ok':True}
@app.get('/api/estoque/itens')
def estoque_itens(u=Depends(tenant_user('estoque.read'))):
    return estoque.listar_itens(u['tenant_id'],_token(u))
@app.post('/api/estoque/itens')
def estoque_item_novo(body:EstoqueItem,u=Depends(tenant_user('estoque.precos'))):
    return estoque.salvar_item(u['tenant_id'],body.model_dump(),None,_token(u))
@app.put('/api/estoque/itens/{item_id}')
def estoque_item_editar(item_id:int,body:EstoqueItem,u=Depends(tenant_user('estoque.precos'))):
    return estoque.salvar_item(u['tenant_id'],body.model_dump(),item_id,_token(u))
@app.post('/api/estoque/movimentos')
def estoque_movimento(body:EstoqueMov,u=Depends(tenant_user('estoque.move'))):
    return estoque.movimentar(u['tenant_id'],body.model_dump(),_token(u))
@app.get('/api/estoque/notas')
def estoque_notas(u=Depends(tenant_user('estoque.precos'))):
    return estoque.listar_notas(u['tenant_id'],_token(u))
@app.post('/api/estoque/notas')
def estoque_nota_nova(body:EstoqueNota,u=Depends(tenant_user('estoque.precos'))):
    return estoque.registrar_nota(u['tenant_id'],body.model_dump(),_token(u))
@app.delete('/api/estoque/notas/{nota_id}')
def estoque_nota_excluir(nota_id:int,u=Depends(tenant_user('estoque.precos'))):
    estoque.excluir_nota(u['tenant_id'],nota_id,_token(u));return {'ok':True}
@app.get('/api/estoque/relatorios/posicao')
def estoque_rel_posicao(u=Depends(tenant_user('estoque.precos'))):
    return estoque.relatorio_posicao(u['tenant_id'],_token(u))
@app.get('/api/estoque/relatorios/abaixo-minimo')
def estoque_rel_minimo(u=Depends(tenant_user('estoque.precos'))):
    return estoque.relatorio_abaixo_minimo(u['tenant_id'],_token(u))
@app.get('/api/estoque/relatorios/movimentos')
def estoque_rel_movimentos(request:Request,u=Depends(tenant_user('estoque.precos'))):
    q=request.query_params
    return estoque.relatorio_movimentos(u['tenant_id'],_token(u),q.get('de'),q.get('ate'),q.get('item_id'))
@app.get('/api/estoque/relatorios/notas')
def estoque_rel_notas(request:Request,u=Depends(tenant_user('estoque.precos'))):
    q=request.query_params
    return estoque.relatorio_notas(u['tenant_id'],_token(u),q.get('de'),q.get('ate'),q.get('fornecedor'))


@app.get('/api/cep/{cep}')
def consultar_cep(cep:str,u=Depends(tenant_user('os.read'))):
    """Proxy autenticado, com cache e contrato estável; sem chaves/segredos."""
    try:
        return cep_service.consultar(cep)
    except cep_service.CepInvalido as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except cep_service.CepNaoEncontrado as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except cep_service.FalhaCep as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.get('/api/tenant/branding')
def tenant_branding(u=Depends(tenant_user())):
    """Identidade visual da oficina da sessão (sem dados fiscais)."""
    return plataforma.branding_publico(u['tenant_id'])


# --- portal do cliente (Fase 4/T4) -----------------------------------------
def _portal_base_url(request=None, obrigatoria=True):
    """Origem do QR: NUNCA derivada do header Host da requisição.

    Em produção, BG_PORTAL_PUBLIC_URL é obrigatório. O fallback por Host só
    existe com BG_PORTAL_DEV_ALLOW_HOST=1 e allowlist explícita, para dev local.
    """
    configurada = (os.getenv('BG_PORTAL_PUBLIC_URL') or '').strip().rstrip('/')
    if configurada:
        partes = urlsplit(configurada)
        if (partes.scheme not in ('http', 'https') or not partes.netloc
                or partes.query or partes.fragment):
            raise RuntimeError('BG_PORTAL_PUBLIC_URL inválida: use apenas origem http(s).')
        return configurada
    if os.getenv('BG_PORTAL_DEV_ALLOW_HOST') == '1' and request is not None:
        permitidos = {h.strip().lower() for h in
                      os.getenv('BG_PORTAL_ALLOWED_HOSTS', '').split(',') if h.strip()}
        host = (request.headers.get('host') or '').split(':')[0].strip().lower()
        if '*' in permitidos or host in permitidos:
            return str(request.base_url).rstrip('/')
    if obrigatoria:
        raise RuntimeError(
            'BG_PORTAL_PUBLIC_URL não configurado: a origem do QR não pode ser '
            'inferida do header Host. Defina a URL pública da oficina.')
    return ''


def _portal_origem_ou_503(request):
    """Falha fechada e legível: nunca cria link sem origem válida para o QR."""
    try:
        return _portal_base_url(request, obrigatoria=True)
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


def _portal_origem_publica(request):
    try:
        return _portal_base_url(request, obrigatoria=False)
    except RuntimeError:
        return ''


def _portal_json(request):
    return ('json' in request.headers.get('accept', '').lower()
            or request.query_params.get('format') == 'json')


def _portal_erro(status, corpo, request):
    cabecalhos = dict(portal.HEADERS)
    if status == 429:
        cabecalhos['Retry-After'] = '60'
    if _portal_json(request):
        return JSONResponse(status_code=status, content=corpo, headers=cabecalhos)
    return HTMLResponse(status_code=status,
                        content=portal.html_erro(corpo['detail']),
                        headers=cabecalhos)


@app.post('/api/portal/links')
def portal_criar_link(body:PortalLinkCreate, request:Request,
                      u=Depends(tenant_user('os.write'))):
    tid = u['tenant_id']
    # Origem validada ANTES de qualquer escrita: sem ela não nasce link órfão.
    base = _portal_origem_ou_503(request)
    try:
        link = portal.criar_link(tid, body.tipo, body.os_id, body.placa or '',
                                 u['id'], body.substituir_id)
    except NaoEncontrado:
        raise
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    svc.registrar_evento(tid,u,'portal_link_criado',link['id'])
    # O texto claro existe apenas nesta resposta e no QR do PDF; o banco
    # guarda somente o SHA-256.
    try:
        portal.guardar_sticker(tid, link['id'],
                               portal.gerar_sticker_pdf(link['token'], base))
    except Exception:
        # Adesivo é parte do contrato: sem ele, o link não pode ser entregue.
        portal.revogar_link(tid, link['id'])
        raise
    return {**{k:v for k, v in link.items() if k != 'token'},
            'token': link['token'],
            'url': portal.qr_conteudo(link['token'], base),
            'sticker_url': '/api/portal/links/%s/sticker.pdf' % link['id']}


@app.get('/api/portal/links')
def portal_listar_links(u=Depends(tenant_user('os.write'))):
    itens = portal.listar_links(u['tenant_id'])
    return {'items': itens, 'total': len(itens)}


@app.post('/api/portal/links/{link_id}/revoke')
def portal_revogar_link(link_id:int, u=Depends(tenant_user('os.write'))):
    if not portal.revogar_link(u['tenant_id'], link_id):
        raise HTTPException(status_code=404, detail='Link não encontrado.')
    svc.registrar_evento(u['tenant_id'],u,'portal_link_revogado',link_id)
    return {'ok': True}


@app.get('/api/portal/links/{link_id}/sticker.pdf')
def portal_sticker(link_id:int, u=Depends(tenant_user('os.write'))):
    pdf = portal.obter_sticker(u['tenant_id'], link_id)
    if pdf is None:
        raise HTTPException(status_code=404, detail='Adesivo indisponível.')
    return Response(content=pdf, media_type='application/pdf', headers=portal.HEADERS)


@app.get('/v/{token}')
def portal_publico(token:str, request:Request):
    """Página pública: nenhuma autenticação, nenhum parâmetro de seleção."""
    ip = request.client.host if request.client else 'desconhecido'
    if not portal.verificar_limite(ip, portal.hash_token(token)):
        return _portal_erro(429, portal.ERRO_LIMITE, request)
    estado, dados = portal.resolver(token)
    if estado == 'missing':
        return _portal_erro(404, portal.ERRO_PUBLICO, request)
    if estado == 'gone':
        return _portal_erro(410, portal.ERRO_PUBLICO, request)
    link, os_row = dados
    payload = portal.construir_payload(link, os_row, _portal_origem_publica(request))
    if _portal_json(request):
        return JSONResponse(content=payload, headers=portal.HEADERS)
    return HTMLResponse(content=portal.html_payload(payload), headers=portal.HEADERS)


@app.get('/api/finance/summary')
def totals(u=Depends(tenant_user('finance.read'))):
    summary,closed=svc.calcular_totais_financeiros(u['tenant_id'],_token(u))
    return {'summary':summary,'closed_count':len(closed)}
@app.get('/api/finance/entries')
def entries(u=Depends(tenant_user('finance.read'))):
    return svc.listar_livro_caixa(u['tenant_id'],_token(u))
@app.delete('/api/finance/entries/{lancamento_id}')
def delete_entry(lancamento_id:int,u=Depends(tenant_user('finance.write'))):
    svc.excluir_lancamento_caixa(u['tenant_id'],lancamento_id,_token(u));return {'ok':True}
@app.post('/api/finance/entries')
def add_entry(body:Entry,u=Depends(tenant_user('finance.write'))):
    return svc.adicionar_lancamento_caixa(u['tenant_id'],body.tipo,body.categoria,body.descricao,body.valor,body.data,_token(u))
@app.get('/api/finance/payments')
def payments(u=Depends(tenant_user('finance.read'))):
    return svc.listar_recebimentos(u['tenant_id'],_token(u))
@app.post('/api/finance/payments')
def add_payment(body:Payment,u=Depends(tenant_user('finance.write'))):
    chave=body.chave
    if not chave:
        # Sem chave do cliente: deduplica (os, valor, data, forma) numa janela
        # de 30 s, para duplo clique/reenvio não lançar o pagamento duas vezes.
        base='%s|%s|%s|%s|%d'%(body.numero_os,body.valor,body.data,body.metodo,int(time.time()//30))
        chave='auto-'+hashlib.sha256(base.encode('utf-8')).hexdigest()[:40]
    return {'id':svc.registrar_recebimento(u['tenant_id'],body.numero_os,body.valor,body.data,body.metodo,chave,_token(u))}
@app.get('/api/users')
def users(u=Depends(tenant_user('usuarios'))):return store.list_users(_token(u))
@app.post('/api/users')
def add_user(body:NewUser,u=Depends(tenant_user('usuarios'))):
    store.create_user(_token(u),body.username,body.name,body.role,body.password,body.email);return {'ok':True}
@app.put('/api/users/{uid}')
def update_user(uid:int,body:UserUpdate,u=Depends(tenant_user('usuarios'))):
    store.update_user(_token(u),uid,body.name,body.role,body.active,body.email);return {'ok':True}
@app.post('/api/users/{uid}/recovery-key')
def create_recovery_key(uid:int,u=Depends(tenant_user('usuarios'))):
    return store.generate_recovery_key(_token(u), uid)

@app.post('/api/users/{uid}/reset-password')
def reset_user_password(uid:int,body:ResetPassword,u=Depends(tenant_user('usuarios'))):
    store.reset_password(_token(u),uid,body.password,body.old_password);return {'ok':True}
# Backups globais incluem TODAS as oficinas: apenas administrador da plataforma.
@app.get('/api/admin/backups')
def backups(u=Depends(global_backup_user())):
    return list_global_backups(platform_admin=True)

@app.post('/api/admin/backups')
def backup_create(u=Depends(global_backup_user())):
    try:
        return {'arquivos': backup_global(platform_admin=True)}
    except (OSError, RuntimeError) as exc:
        raise HTTPException(status_code=500, detail='Falha no backup. Consulte os logs do servidor.') from exc

@app.get('/api/audit/events')
def events(u=Depends(tenant_user('backup'))):
    return svc.listar_eventos(u['tenant_id'],_token(u))


@app.get('/api/audit/access')
def access_log(response:Response, limit:int=Query(default=100, ge=1, le=1000),
               offset:int=Query(default=0, ge=0), u=Depends(tenant_user('backup'))):
    """Lista paginada (padrão 100, máx. 1000). Total em ``X-Total-Count``."""
    response.headers['X-Total-Count']=str(store.audit_total(_token(u)))
    return store.audit_log(_token(u),limit,offset)


@app.get('/api/vehicles/brands')
def vehicle_brands(u=Depends(tenant_user('os.read'))):
    return _fipe_get('cars/brands')

@app.get('/api/vehicles/brands/{brand_code}/models')
def vehicle_models(brand_code: str,u=Depends(tenant_user('os.read'))):
    if not brand_code.isdigit():raise HTTPException(status_code=400,detail='Marca inválida')
    return _fipe_get(f'cars/brands/{brand_code}/models')

# FIPE catalog: primary source, independent fallback and 24-hour server-side cache.
from functools import lru_cache
from urllib.error import HTTPError, URLError

@app.get('/api/vehicles/status')
def vehicle_catalog_status(u=Depends(tenant_user('os.read'))):
    try:
        return {'online':bool(_fipe_get('cars/brands'))}
    except HTTPException:
        return {'online':False}

@lru_cache(maxsize=200)
def _catalog_cached(path: str, day: int):
    import json, urllib.request
    # Both providers use numeric brand IDs from the FIPE master table.
    if path == 'cars/brands':
        urls=[('parallelum','https://fipe.parallelum.com.br/api/v2/cars/brands'),('brasilapi','https://brasilapi.com.br/api/fipe/marcas/v1/carros')]
    else:
        brand=path.split('/')[2]
        urls=[('parallelum',f'https://fipe.parallelum.com.br/api/v2/cars/brands/{brand}/models'),('brasilapi',f'https://brasilapi.com.br/api/fipe/veiculos/v1/carros/{brand}')]
    errors=[]
    for provider,url in urls:
        try:
            req=urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0 BGPerformance/1.2','Accept':'application/json'})
            with urllib.request.urlopen(req,timeout=7) as resp:
                payload=json.loads(resp.read(3_000_000).decode('utf-8'))
            if isinstance(payload,dict):payload=payload.get('models',[])
            if not isinstance(payload,list):raise ValueError('Formato inválido')
            rows=[]
            for item in payload:
                if not isinstance(item,dict):continue
                code=item.get('code',item.get('valor'))
                name=item.get('name',item.get('nome',item.get('modelo')))
                if code is not None and name:rows.append({'code':str(code),'name':str(name)})
            if not rows:raise ValueError('Catálogo vazio')
            return sorted(rows,key=lambda x:x['name'].casefold())
        except (HTTPError,URLError,TimeoutError,ValueError,OSError) as exc:
            errors.append(f'{provider}: {type(exc).__name__}')
    raise RuntimeError('; '.join(errors))

def _fipe_get(path: str):
    import time,logging
    try:
        return _catalog_cached(path,int(time.time()//86400))
    except Exception as exc:
        logging.getLogger(__name__).warning('Falha ao buscar catálogo FIPE (%s): %s',path,exc)
        raise HTTPException(status_code=503,detail='Não foi possível consultar os catálogos FIPE. Verifique a conexão da API com a internet e tente novamente.') from exc


# Agenda de contas a pagar: isolada do livro-caixa para evitar lançamentos duplicados.
class AgendaConta(BaseModel):
    descricao: str = Field(max_length=180)
    favorecido: str = Field(default='', max_length=180)
    categoria: str = Field(default='Outros', max_length=80)
    valor: float = Field(gt=0, le=1e9)
    vencimento: str = Field(max_length=20)
    codigo_barras: str = Field(default='', max_length=100)
    observacoes: str = Field(default='', max_length=1000)

class AgendaBaixa(BaseModel):
    data_pagamento: str = Field(max_length=20)

@app.get('/api/finance/agenda')
def agenda_list(u=Depends(tenant_user('finance.read'))):
    return agenda.list_contas(u['tenant_id'])

@app.get('/api/finance/agenda/alerts')
def agenda_alerts(u=Depends(tenant_user('finance.read'))):
    return agenda.alerts(u['tenant_id'])

@app.post('/api/finance/agenda')
def agenda_create(body: AgendaConta,u=Depends(tenant_user('finance.write'))):
    r=agenda.create_conta(u['tenant_id'],body)
    svc.registrar_evento(u['tenant_id'],u,'agenda_criada',r['id'])
    return r

@app.put('/api/finance/agenda/{conta_id}')
def agenda_update(conta_id: int, body: AgendaConta,u=Depends(tenant_user('finance.write'))):
    r=agenda.update_conta(u['tenant_id'],conta_id,body)
    svc.registrar_evento(u['tenant_id'],u,'agenda_editada',conta_id)
    return r

@app.post('/api/finance/agenda/{conta_id}/pay')
def agenda_pay(conta_id: int, body: AgendaBaixa,u=Depends(tenant_user('finance.write'))):
    r=agenda.mark_paid(u['tenant_id'],conta_id,body.data_pagamento)
    svc.registrar_evento(u['tenant_id'],u,'agenda_paga',conta_id)
    return r

@app.delete('/api/finance/agenda/{conta_id}')
def agenda_delete(conta_id: int,u=Depends(tenant_user('finance.write'))):
    r=agenda.delete_conta(u['tenant_id'],conta_id)
    svc.registrar_evento(u['tenant_id'],u,'agenda_excluida',conta_id)
    return r


# Patch 05: simulador fiscal. Apenas cálculo, sem contabilização ou emissão.
class TaxEstimate(BaseModel):
    base_servicos:float=Field(ge=0,le=1e10)
    base_pecas:float=Field(ge=0,le=1e10)
    aliquota_servicos:float=Field(ge=0,le=100)
    aliquota_pecas:float=Field(ge=0,le=100)

@app.post('/api/finance/tax-estimate')
def tax_estimate(body:TaxEstimate,u=Depends(tenant_user('finance.read'))):
    return calcular_impostos(body.model_dump())

# Patch 07: validação e prévia do documento, nunca emite nota fiscal.
class NFSeDraft(BaseModel):
    numero_os:str=Field(max_length=20)
    cnpj_prestador:str=Field(max_length=30)
    documento_tomador:str=Field(max_length=30)
    codigo_servico:str=Field(max_length=20)
    descricao_servico:str=Field(max_length=2000)
    valor_servico:float=Field(gt=0,le=1e10)

    @field_validator('cnpj_prestador')
    @classmethod
    def _cnpj_valido(cls, v):
        d=fiscal.digits(v)
        if not fiscal.valid_cnpj(d):
            raise ValueError('CNPJ do prestador inválido (14 dígitos com dígito verificador).')
        return d

def _dados_nfse(body: NFSeDraft, tenant_id: int):
    """CNPJ do prestador vem sempre da configuração do tenant da sessão.

    O campo enviado pelo cliente nunca é confiável: se ele contiver o CNPJ de
    outra oficina, o simulador não deve ecoá-lo de volta.
    """
    dados = body.model_dump()
    cnpj = fiscal.get_config(tenant_id)['cnpj']
    if not cnpj:
        raise HTTPException(status_code=422,
                            detail='Configure o CNPJ do prestador nas definições fiscais desta oficina.')
    dados['cnpj_prestador'] = cnpj
    return dados


@app.post('/api/finance/nfse/preview')
def nfse_preview(body:NFSeDraft,u=Depends(tenant_user('finance.read'))):
    svc.obter_os(u['tenant_id'],body.numero_os,_token(u))  # 404 se a OS não existir
    return preparar_nfse(_dados_nfse(body, u['tenant_id']))


# Patch 08: checagem local, somente administrador. Não emite NFS-e.
@app.get('/api/admin/nfse/certificate-status')
def nfse_certificate_status(u=Depends(tenant_user(roles={'administrador'}))):
    return verificar_certificado()


# Patch 10: conferência OFFLINE da DPS. Sem conexão à SEFIN.
from nfse_homologacao import validate_dps

class DPSCheck(BaseModel):
    xml: str = Field(min_length=1, max_length=300_000)
    xsd_path: str = ''

@app.post('/api/admin/nfse/validate-dps')
def nfse_validate_dps(body: DPSCheck,u=Depends(tenant_user(roles={'administrador'}))):
    try:
        return validate_dps(body.xml, body.xsd_path)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

# Patch 11: pré-preenchimento de rascunho a partir da OS, sem XML ou transmissão.
from nfse_os_rascunho import preview_from_order

@app.get('/api/finance/nfse/from-order/{numero}')
def nfse_from_order(numero: str,u=Depends(tenant_user('finance.read'))):
    tid=u['tenant_id']
    order=svc.obter_os(tid,numero,_token(u))
    if not order:
        raise HTTPException(status_code=404, detail='OS não encontrada.')
    return preview_from_order({**order,'cliente_documento':fiscal.get_document(tid,numero)},fiscal.get_config(tid))


# Patch 12: parâmetros fiscais restritos ao administrador; não autoriza emissão.
class FiscalConfig(BaseModel):
    cnpj: str
    inscricao_municipal: str = ''
    codigo_servico: str = '140101'

@app.get('/api/admin/nfse/settings')
def get_fiscal_settings(u=Depends(tenant_user(roles={'administrador'}))):
    return fiscal.get_config(u['tenant_id'])

@app.put('/api/admin/nfse/settings')
def save_fiscal_settings(body: FiscalConfig,u=Depends(tenant_user(roles={'administrador'}))):
    r=fiscal.save_config(u['tenant_id'],body.cnpj,body.inscricao_municipal,body.codigo_servico)
    svc.registrar_evento(u['tenant_id'],u,'nfse_config_salva','nfse')
    return r

# Patch 13: documento de conferência interno, não é DPS oficial.
from nfse_dps_preparacao import preparar_pre_xml

@app.post('/api/admin/nfse/pre-xml')
def nfse_pre_xml(body: NFSeDraft,u=Depends(tenant_user(roles={'administrador'}))):
    registro=svc.obter_os(u['tenant_id'],body.numero_os,_token(u))
    if not registro:
        raise HTTPException(status_code=404,detail='OS não encontrada.')
    return preparar_pre_xml(_dados_nfse(body, u['tenant_id']), fiscal.get_config(u['tenant_id']))

# Patch 14: checklist de prontidão; não produz DPS nem habilita assinatura ou transmissão.
from nfse_prontidao import verificar_prontidao

@app.post('/api/admin/nfse/readiness')
def nfse_readiness(body: NFSeDraft,u=Depends(tenant_user(roles={'administrador'}))):
    registro=svc.obter_os(u['tenant_id'],body.numero_os,_token(u))
    if not registro:
        raise HTTPException(status_code=404,detail='OS não encontrada.')
    return verificar_prontidao(_dados_nfse(body, u['tenant_id']), fiscal.get_config(u['tenant_id']), registro)


# --- plataforma (sem acesso a dados de domínio) ----------------------------
@app.post('/api/platform/tenants')
def platform_create_tenant(body: TenantCreate,u=Depends(platform_user())):
    admin=body.admin.model_dump()
    admin['nome']=admin.pop('name',None) or admin.pop('nome',None)
    return plataforma.criar_tenant(body.nome,admin,body.slug,u['id'])

@app.get('/api/platform/tenants')
def platform_list_tenants(u=Depends(platform_user())):
    return plataforma.listar_tenants()

@app.patch('/api/platform/tenants/{tenant_id}')
def platform_update_tenant(tenant_id:int,body:TenantUpdate,u=Depends(platform_user())):
    # Slug é imutável: rejeita até um slug=null explícito no payload.
    if 'slug' in body.model_fields_set:
        raise HTTPException(status_code=422,detail='O slug do tenant é imutável.')
    return plataforma.atualizar_tenant(tenant_id,body.nome,body.ativo,None)


# Bootstrap one-shot do administrador da plataforma, protegido por segredo de
# instalação. Não exige token (ainda não existe admin) e só funciona uma vez.
# --- painel da plataforma: oficinas, admins, assinaturas e suporte ------------
class SuspenderBody(BaseModel):
    motivo:str=Field(default='',max_length=200)
class SenhaBody(BaseModel):
    senha:str=Field(min_length=4,max_length=256)
    trocar_senha:bool=True
class NovoAdminPlataforma(BaseModel):
    username:str
    nome:str
    email:str=''
    senha:str=Field(min_length=4,max_length=256)
    trocar_senha:bool=True
class AtivoBody(BaseModel):
    ativo:bool
class PlanoBody(BaseModel):
    nome:str
    preco:float
    ativo:bool=True
class AssinaturaBody(BaseModel):
    plano_id:int
    proximo_vencimento:str
    bloquear_atraso:bool=False
    dias_tolerancia:int=5
    observacao:str=''
class PagamentoBody(BaseModel):
    valor:float|None=None
    data:str|None=None
    referencia:str=''
class ConversaNova(BaseModel):
    assunto:str
    categoria:str
    texto:str
class MensagemBody(BaseModel):
    texto:str
class StatusConversa(BaseModel):
    status:str

@app.get('/api/platform/tenants/{tenant_id}/detalhe')
def platform_detalhe(tenant_id:int,u=Depends(platform_user())):
    return painel.detalhe_oficina(tenant_id)
@app.post('/api/platform/tenants/{tenant_id}/suspender')
def platform_suspender(tenant_id:int,body:SuspenderBody,u=Depends(platform_user())):
    plataforma.atualizar_tenant(tenant_id,None,False,None)
    painel.guardar_motivo_suspensao(tenant_id,body.motivo);return {'ok':True}
@app.post('/api/platform/tenants/{tenant_id}/reativar')
def platform_reativar(tenant_id:int,u=Depends(platform_user())):
    plataforma.atualizar_tenant(tenant_id,None,True,None)
    painel.guardar_motivo_suspensao(tenant_id,'');return {'ok':True}
@app.post('/api/platform/tenants/{tenant_id}/admins/{user_id}/senha')
def platform_senha_admin_oficina(tenant_id:int,user_id:int,body:SenhaBody,u=Depends(platform_user())):
    store.redefinir_senha_admin_oficina(tenant_id,user_id,body.senha,body.trocar_senha,u['id']);return {'ok':True}

@app.get('/api/platform/admins')
def platform_admins(u=Depends(platform_user())):
    return store.admins_plataforma()
@app.post('/api/platform/admins')
def platform_admin_criar(body:NovoAdminPlataforma,u=Depends(platform_user())):
    if store.existe_admin_plataforma(body.username):
        raise HTTPException(status_code=409,detail='Já existe um administrador da plataforma com esse usuário.')
    store.recuperar_admin_plataforma(body.username,body.nome,body.email,body.senha,body.trocar_senha);return {'ok':True}
@app.post('/api/platform/admins/{user_id}/ativo')
def platform_admin_ativo(user_id:int,body:AtivoBody,u=Depends(platform_user())):
    store.definir_ativo_admin_plataforma(user_id,body.ativo,u['id']);return {'ok':True}
@app.post('/api/platform/admins/{user_id}/senha')
def platform_admin_senha(user_id:int,body:SenhaBody,u=Depends(platform_user())):
    nome=store.username_admin_plataforma(user_id)
    store.recuperar_admin_plataforma(nome,'','',body.senha,body.trocar_senha,reativar=False);return {'ok':True}

@app.get('/api/platform/planos')
def platform_planos(u=Depends(platform_user())):
    return painel.listar_planos()
@app.post('/api/platform/planos')
def platform_plano_criar(body:PlanoBody,u=Depends(platform_user())):
    return painel.salvar_plano(None,body.nome,body.preco,body.ativo)
@app.put('/api/platform/planos/{plano_id}')
def platform_plano_editar(plano_id:int,body:PlanoBody,u=Depends(platform_user())):
    return painel.salvar_plano(plano_id,body.nome,body.preco,body.ativo)
@app.get('/api/platform/assinaturas')
def platform_assinaturas(u=Depends(platform_user())):
    return painel.listar_assinaturas()
@app.put('/api/platform/tenants/{tenant_id}/assinatura')
def platform_assinatura(tenant_id:int,body:AssinaturaBody,u=Depends(platform_user())):
    painel.definir_assinatura(tenant_id,body.plano_id,body.proximo_vencimento,body.bloquear_atraso,
                              body.dias_tolerancia,body.observacao);return {'ok':True}
@app.get('/api/platform/tenants/{tenant_id}/pagamentos')
def platform_pagamentos(tenant_id:int,u=Depends(platform_user())):
    return painel.listar_pagamentos(tenant_id)
@app.post('/api/platform/tenants/{tenant_id}/pagamentos')
def platform_pagamento(tenant_id:int,body:PagamentoBody,u=Depends(platform_user())):
    return painel.registrar_pagamento(tenant_id,body.valor,body.data,body.referencia,u['id'])

@app.get('/api/platform/suporte/resumo')
def platform_suporte_resumo(u=Depends(platform_user())):
    return {'nao_lidas':painel.nao_lidas('plataforma')}
@app.get('/api/platform/suporte')
def platform_suporte(status:str|None=None,u=Depends(platform_user())):
    return painel.listar_conversas(None,status)
@app.get('/api/platform/suporte/{conversa_id}')
def platform_suporte_ler(conversa_id:int,u=Depends(platform_user())):
    return painel.ler_conversa(conversa_id,'plataforma')
@app.post('/api/platform/suporte/{conversa_id}/mensagens')
def platform_suporte_responder(conversa_id:int,body:MensagemBody,u=Depends(platform_user())):
    c=painel.enviar_mensagem(conversa_id,'plataforma',u,body.texto)
    notificacoes.avisar_oficina(c['tenant_id'],'suporte','Resposta do suporte da plataforma',c['assunto'])
    return {'ok':True}
@app.post('/api/platform/suporte/{conversa_id}/status')
def platform_suporte_status(conversa_id:int,body:StatusConversa,u=Depends(platform_user())):
    painel.mudar_status(conversa_id,body.status);return {'ok':True}

def _suporte_user():
    def dependencia(u=Depends(tenant_user('inicio'))):
        if u['role'] not in ('administrador','gerente'):
            raise HTTPException(status_code=403,detail='O suporte é do administrador ou do gerente da oficina.')
        return u
    dependencia.__name__='suporte_user'
    dependencia.__tenant_required__=True
    return dependencia
@app.get('/api/assinatura')
def oficina_assinatura(u=Depends(tenant_user('inicio'))):
    return painel.assinatura_da_oficina(u['tenant_id'])
@app.get('/api/suporte/resumo')
def oficina_suporte_resumo(u=Depends(_suporte_user())):
    return {'nao_lidas':painel.nao_lidas('oficina',u['tenant_id'])}
@app.get('/api/suporte/conversas')
def oficina_suporte(u=Depends(_suporte_user())):
    return painel.listar_conversas(u['tenant_id'])
@app.post('/api/suporte/conversas')
def oficina_suporte_abrir(body:ConversaNova,u=Depends(_suporte_user())):
    return painel.abrir_conversa(u['tenant_id'],u,body.assunto,body.categoria,body.texto)
@app.get('/api/suporte/conversas/{conversa_id}')
def oficina_suporte_ler(conversa_id:int,u=Depends(_suporte_user())):
    return painel.ler_conversa(conversa_id,'oficina',u['tenant_id'])
@app.post('/api/suporte/conversas/{conversa_id}/mensagens')
def oficina_suporte_responder(conversa_id:int,body:MensagemBody,u=Depends(_suporte_user())):
    painel.enviar_mensagem(conversa_id,'oficina',u,body.texto,u['tenant_id']);return {'ok':True}

# Acesso de emergência da plataforma: quem perdeu o usuário ou a senha define
# BG_PLATFORM_RECOVERY_TOKEN (>= 24 caracteres) no servidor, usa esta rota e
# depois REMOVE a variável. Sem a variável a rota fica desligada (403).
@app.post('/api/platform/recover')
def platform_recover(body:PlatformRecover):
    segredo = os.getenv('BG_PLATFORM_RECOVERY_TOKEN', '')
    if len(segredo) < 24 or not hmac.compare_digest(str(body.token), segredo):
        time.sleep(0.5)  # freia tentativas em série
        raise HTTPException(status_code=403,detail='Recuperação da plataforma não autorizada.')
    try:
        store.recuperar_admin_plataforma(body.username,body.nome,body.email,body.password,
                                         trocar_senha=body.trocar_senha)
    except ValueError as exc:
        raise HTTPException(status_code=422,detail=str(exc)) from exc
    return {'ok':True}

@app.post('/api/platform/bootstrap')
def platform_bootstrap(body:PlatformBootstrap):
    segredo = os.getenv('BG_PLATFORM_BOOTSTRAP_TOKEN', '')
    if not segredo or not hmac.compare_digest(str(body.token), segredo):
        raise HTTPException(status_code=403,detail='Bootstrap da plataforma não autorizado.')
    if store.plataforma_configurada():
        raise HTTPException(status_code=409,detail='Administrador da plataforma já criado.')
    try:
        store.criar_admin_plataforma(body.username,body.nome,body.email,body.password)
    except ValueError as exc:
        raise HTTPException(status_code=409,detail=str(exc)) from exc
    return {'ok':True}
