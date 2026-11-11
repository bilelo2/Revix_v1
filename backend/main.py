"""BG Performance HTTP API. Runs existing domain/business services with token-based ACLs."""
import os, sys, uuid
from pathlib import Path
from contextlib import asynccontextmanager
from typing import Any

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE / 'legacy'))
from fastapi import FastAPI, HTTPException, Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from config import AUTH_DB_PATH
from security.store import Store
from security.access import PERMISSIONS
from database import services as svc
from backup_manager import backup_now, list_backups
import agenda_financeira as agenda
from integracoes_financeiras import calcular_impostos, preparar_nfse
from fiscal_certificado import verificar_certificado
import fiscal_registry as fiscal

store = Store(AUTH_DB_PATH)
@asynccontextmanager
async def lifespan(app):
    yield
app = FastAPI(title='BG Performance API', version='1.0.0', lifespan=lifespan)
origins = os.getenv('BG_CORS_ORIGINS', 'http://localhost:5173,http://127.0.0.1:5173').split(',')
app.add_middleware(CORSMiddleware, allow_origins=origins, allow_credentials=False, allow_methods=['GET','POST','PUT','DELETE'], allow_headers=['Authorization','Content-Type'])

@app.exception_handler(ValueError)
async def value_error_handler(request, exc):
    from fastapi.responses import JSONResponse
    return JSONResponse(status_code=422, content={'detail':str(exc)})
@app.exception_handler(PermissionError)
async def permission_error_handler(request, exc):
    from fastapi.responses import JSONResponse
    return JSONResponse(status_code=403, content={'detail':str(exc)})

bearer_auth = HTTPBearer(auto_error=False, scheme_name='RevixBearer')

def token(credentials: HTTPAuthorizationCredentials | None = Depends(bearer_auth)):
    if credentials is None or credentials.scheme.lower() != 'bearer' or not credentials.credentials:
        raise HTTPException(status_code=401, detail='Entre no sistema.', headers={'WWW-Authenticate': 'Bearer'})
    return credentials.credentials
def user(t: str=Depends(token)):
    try:return store.identity(t)
    except PermissionError as ex:raise HTTPException(status_code=401,detail=str(ex)) from ex

def require(permission: str, t: str):
    u = store.identity(t)
    if u['must_change'] or permission not in PERMISSIONS.get(u['role'], set()):
        raise HTTPException(status_code=403,detail='Acesso não autorizado.')
    return u

class Login(BaseModel):
    username:str
    password:str
class Init(BaseModel):
    username:str
    name:str
    password:str
    email:str=""
class ChangePassword(BaseModel):
    old_password:str
    new_password:str
class Order(BaseModel):
    numero:str|None=None
    versao:int|None=None
    status:str='ORÇAMENTO'
    data:str|None=None
    cliente_nome:str
    cliente_documento:str=''
    cliente_tel:str=''
    cliente_cep:str=''
    cliente_num:str=''
    cliente_bairro:str=''
    cliente_rua:str=''
    cliente_cidade:str=''
    cliente_uf:str=''
    veic_marca:str=''
    veic_modelo:str=''
    veic_placa:str=''
    veic_cor:str=''
    veic_km:str=''
    defeito:str=''
    diagnostico:str=''
    pecas_lista:list[dict[str,Any]]=Field(default_factory=list)
    servicos_lista:list[dict[str,Any]]=Field(default_factory=list)
    fotos:list[str]=Field(default_factory=list)
class Work(BaseModel):
    diagnostico:str
    status:str
    versao:int
class Assignment(BaseModel):
    responsavel_id:int|None
    versao:int
class Payment(BaseModel):
    numero_os:str
    valor:float=Field(gt=0)
    data:str
    metodo:str
    chave:str|None=None
class Entry(BaseModel):
    tipo:str
    categoria:str
    descricao:str=''
    valor:float=Field(gt=0)
    data:str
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
class RecoveryRequest(BaseModel):
    username:str
class RecoveryConfirm(BaseModel):
    username:str
    code:str
    new_password:str

@app.get('/api/health')
def health():return {'ok':True,'initialized':store.initialized()}
@app.post('/api/setup')
def setup(body:Init):
    if store.initialized():raise HTTPException(409,'Sistema já configurado.')
    store.bootstrap(body.username,body.name,body.password,body.email)
    return {'ok':True}
@app.post('/api/auth/login')
def login(body:Login):
    t=store.login(body.username,body.password)
    if not t:raise HTTPException(401,'Usuário ou senha incorretos.')
    return {'token':t, 'user':store.identity(t)}
@app.post('/api/auth/recovery/confirm')
def recovery_confirm(body:RecoveryConfirm):
    store.confirm_password_recovery(body.username,body.code,body.new_password)
    return {'ok':True}

@app.get('/api/auth/me')
def me(u=Depends(user)):return {**u,'permissions':sorted(PERMISSIONS.get(u['role'],set()))}
@app.post('/api/auth/logout')
def logout(t=Depends(token)):
    store.logout(t);return {'ok':True}
@app.post('/api/auth/password')
def password(body:ChangePassword,t=Depends(token)):
    store.change_password(t,body.old_password,body.new_password);return {'ok':True}
@app.get('/api/orders')
def orders(t=Depends(token)):
    rows=svc.listar_ordens_servico(t)
    return [{**row,'cliente_documento':fiscal.get_document(row['numero'])} for row in rows]
@app.get('/api/orders/next-number')
def next_number(t=Depends(token)):return {'numero':svc.proximo_numero_os(t)}
@app.get('/api/orders/{numero}')
def order(numero:str,t=Depends(token)):
    row=svc.obter_os(numero,t)
    return {**row,'cliente_documento':fiscal.get_document(numero)}
@app.post('/api/orders')
def save_order(body:Order,t=Depends(token)):
    payload=body.model_dump(exclude_none=True)
    doc=fiscal.validate_document(payload.pop('cliente_documento',''))
    saved=svc.salvar_ou_atualizar_os(payload,t)
    fiscal.set_document(saved['numero'],doc)
    return {**saved,'cliente_documento':doc}
@app.put('/api/orders/{numero}')
def update_order(numero:str,body:Order,t=Depends(token)):
    payload=body.model_dump(exclude_none=True);payload['numero']=numero
    doc=fiscal.validate_document(payload.pop('cliente_documento',''))
    saved=svc.salvar_ou_atualizar_os(payload,t)
    fiscal.set_document(saved['numero'],doc)
    return {**saved,'cliente_documento':doc}
@app.delete('/api/orders/{numero}')
def delete_order(numero:str,t=Depends(token)):
    svc.deletar_ordem_servico(numero,t);return {'ok':True}
@app.get('/api/mechanics')
def mechanics(t=Depends(token)):return svc.listar_mecanicos(t)
@app.put('/api/orders/{numero}/assign')
def assign_order(numero:str,body:Assignment,t=Depends(token)):
    svc.atribuir_os(numero,body.responsavel_id,body.versao,t);return {'ok':True}
@app.put('/api/orders/{numero}/work')
def work_order(numero:str,body:Work,t=Depends(token)):
    svc.atualizar_trabalho(numero,body.diagnostico,body.status,body.versao,t);return {'ok':True}
@app.get('/api/finance/summary')
def totals(t=Depends(token)):
    summary,closed=svc.calcular_totais_financeiros(t)
    return {'summary':summary,'closed_count':len(closed)}
@app.get('/api/finance/entries')
def entries(t=Depends(token)):return svc.listar_livro_caixa(t)
@app.post('/api/finance/entries')
def add_entry(body:Entry,t=Depends(token)):
    return svc.adicionar_lancamento_caixa(body.tipo,body.categoria,body.descricao,body.valor,body.data,t)
@app.get('/api/finance/payments')
def payments(t=Depends(token)):return svc.listar_recebimentos(t)
@app.post('/api/finance/payments')
def add_payment(body:Payment,t=Depends(token)):
    return {'id':svc.registrar_recebimento(body.numero_os,body.valor,body.data,body.metodo,body.chave or str(uuid.uuid4()),t)}
@app.get('/api/users')
def users(t=Depends(token)):return store.list_users(t)
@app.post('/api/users')
def add_user(body:NewUser,t=Depends(token)):
    store.create_user(t,body.username,body.name,body.role,body.password,body.email);return {'ok':True}
@app.put('/api/users/{uid}')
def update_user(uid:int,body:UserUpdate,t=Depends(token)):
    store.update_user(t,uid,body.name,body.role,body.active,body.email);return {'ok':True}
@app.post('/api/users/{uid}/recovery-key')
def create_recovery_key(uid:int,t=Depends(token)):
    return store.generate_recovery_key(t, uid)

@app.post('/api/users/{uid}/reset-password')
def reset_user_password(uid:int,body:ResetPassword,t=Depends(token)):
    store.reset_password(t,uid,body.password);return {'ok':True}
@app.get('/api/admin/backups')
def backups(t=Depends(token)):
    require('backup', t)
    if os.getenv('REVIX_DATABASE_BACKEND') == 'postgresql':
        raise HTTPException(503, 'Backup PostgreSQL ainda não configurado.')
    return list_backups()

@app.post('/api/admin/backups')
def backup_create(t=Depends(token)):
    require('backup', t)
    if os.getenv('REVIX_DATABASE_BACKEND') == 'postgresql':
        raise HTTPException(503, 'Backup PostgreSQL ainda não configurado.')
    try:
        return {'arquivos': backup_now()}
    except (OSError, RuntimeError) as exc:
        raise HTTPException(status_code=500, detail='Falha no backup. Consulte os logs do servidor.') from exc

@app.get('/api/audit/events')
def events(t=Depends(token)):
    require('backup',t)
    return svc.listar_eventos(t)
@app.get('/api/audit/access')
def access_log(t=Depends(token)):return store.audit_log(t)


@app.get('/api/vehicles/brands')
def vehicle_brands(t: str=Depends(token)):
    require('os.read',t)
    return _fipe_get('cars/brands')

@app.get('/api/vehicles/brands/{brand_code}/models')
def vehicle_models(brand_code: str,t: str=Depends(token)):
    require('os.read',t)
    if not brand_code.isdigit():raise HTTPException(status_code=400,detail='Marca inválida')
    return _fipe_get(f'cars/brands/{brand_code}/models')

# FIPE catalog: primary source, independent fallback and 24-hour server-side cache.
from functools import lru_cache
from urllib.error import HTTPError, URLError

@app.get('/api/vehicles/status')
def vehicle_catalog_status(t: str=Depends(token)):
    require('os.read',t)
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
    descricao: str
    favorecido: str = ''
    categoria: str = 'Outros'
    valor: float = Field(gt=0)
    vencimento: str
    codigo_barras: str = ''
    observacoes: str = ''

class AgendaBaixa(BaseModel):
    data_pagamento: str

@app.get('/api/finance/agenda')
def agenda_list(t: str = Depends(token)):
    require('finance.read', t)
    return agenda.list_contas()

@app.get('/api/finance/agenda/alerts')
def agenda_alerts(t: str = Depends(token)):
    require('finance.read', t)
    return agenda.alerts()

@app.post('/api/finance/agenda')
def agenda_create(body: AgendaConta, t: str = Depends(token)):
    require('finance.write', t)
    return agenda.create_conta(body)

@app.put('/api/finance/agenda/{conta_id}')
def agenda_update(conta_id: int, body: AgendaConta, t: str = Depends(token)):
    require('finance.write', t)
    return agenda.update_conta(conta_id, body)

@app.post('/api/finance/agenda/{conta_id}/pay')
def agenda_pay(conta_id: int, body: AgendaBaixa, t: str = Depends(token)):
    require('finance.write', t)
    return agenda.mark_paid(conta_id, body.data_pagamento)

@app.delete('/api/finance/agenda/{conta_id}')
def agenda_delete(conta_id: int, t: str = Depends(token)):
    require('finance.write', t)
    return agenda.delete_conta(conta_id)


# Patch 05: simulador fiscal. Apenas cálculo, sem contabilização ou emissão.
class TaxEstimate(BaseModel):
    base_servicos:float=Field(ge=0,le=1e10)
    base_pecas:float=Field(ge=0,le=1e10)
    aliquota_servicos:float=Field(ge=0,le=100)
    aliquota_pecas:float=Field(ge=0,le=100)

@app.post('/api/finance/tax-estimate')
def tax_estimate(body:TaxEstimate,t=Depends(token)):
    require('finance.read',t)
    return calcular_impostos(body.model_dump())

# Patch 07: validação e prévia do documento, nunca emite nota fiscal.
class NFSeDraft(BaseModel):
    numero_os:str
    cnpj_prestador:str
    documento_tomador:str
    codigo_servico:str
    descricao_servico:str
    valor_servico:float=Field(gt=0,le=1e10)

@app.post('/api/finance/nfse/preview')
def nfse_preview(body:NFSeDraft,t=Depends(token)):
    require('finance.read',t)
    return preparar_nfse(body.model_dump())


# Patch 08: checagem local, somente administrador. Não emite NFS-e.
@app.get('/api/admin/nfse/certificate-status')
def nfse_certificate_status(t: str = Depends(token)):
    u = store.identity(t)
    if u['must_change'] or u['role'] != 'administrador':
        raise HTTPException(status_code=403, detail='Apenas administradores podem verificar o certificado fiscal.')
    return verificar_certificado()


# Patch 10: conferência OFFLINE da DPS. Sem conexão à SEFIN.
from nfse_homologacao import validate_dps

class DPSCheck(BaseModel):
    xml: str = Field(min_length=1, max_length=300_000)
    xsd_path: str = ''

@app.post('/api/admin/nfse/validate-dps')
def nfse_validate_dps(body: DPSCheck, t: str = Depends(token)):
    u = store.identity(t)
    if u['must_change'] or u['role'] != 'administrador':
        raise HTTPException(status_code=403, detail='Apenas administradores podem validar DPS.')
    try:
        return validate_dps(body.xml, body.xsd_path)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

# Patch 11: pré-preenchimento de rascunho a partir da OS, sem XML ou transmissão.
from nfse_os_rascunho import preview_from_order

@app.get('/api/finance/nfse/from-order/{numero}')
def nfse_from_order(numero: str, t: str = Depends(token)):
    require('finance.read', t)
    order = svc.obter_os(numero, t)
    if not order:
        raise HTTPException(status_code=404, detail='OS não encontrada.')
    return preview_from_order({**order,'cliente_documento':fiscal.get_document(numero)},fiscal.get_config())


# Patch 12: parâmetros fiscais restritos ao administrador; não autoriza emissão.
class FiscalConfig(BaseModel):
    cnpj: str
    inscricao_municipal: str = ''
    codigo_servico: str = '140101'

@app.get('/api/admin/nfse/settings')
def get_fiscal_settings(t: str = Depends(token)):
    u=store.identity(t)
    if u['must_change'] or u['role']!='administrador':
        raise HTTPException(403,'Somente administrador pode consultar os dados do prestador.')
    return fiscal.get_config()

@app.put('/api/admin/nfse/settings')
def save_fiscal_settings(body: FiscalConfig,t: str = Depends(token)):
    u=store.identity(t)
    if u['must_change'] or u['role']!='administrador':
        raise HTTPException(403,'Somente administrador pode alterar os dados do prestador.')
    return fiscal.save_config(body.cnpj,body.inscricao_municipal,body.codigo_servico)

# Patch 13: documento de conferência interno, não é DPS oficial.
from nfse_dps_preparacao import preparar_pre_xml

@app.post('/api/admin/nfse/pre-xml')
def nfse_pre_xml(body: NFSeDraft, t: str = Depends(token)):
    u=store.identity(t)
    if u['must_change'] or u['role'] != 'administrador':
        raise HTTPException(status_code=403, detail='Apenas administrador pode gerar pré-XML fiscal.')
    registro=svc.obter_os(body.numero_os,t)
    if not registro:
        raise HTTPException(status_code=404,detail='OS não encontrada.')
    return preparar_pre_xml(body.model_dump(), fiscal.get_config())

# Patch 14: checklist de prontidão; não produz DPS nem habilita assinatura ou transmissão.
from nfse_prontidao import verificar_prontidao

@app.post('/api/admin/nfse/readiness')
def nfse_readiness(body: NFSeDraft, t: str = Depends(token)):
    u = store.identity(t)
    if u['must_change'] or u['role'] != 'administrador':
        raise HTTPException(status_code=403, detail='Apenas administradores podem verificar a prontidão fiscal.')
    registro = svc.obter_os(body.numero_os, t)
    if not registro:
        raise HTTPException(status_code=404, detail='OS não encontrada.')
    return verificar_prontidao(body.model_dump(), fiscal.get_config(), registro)
