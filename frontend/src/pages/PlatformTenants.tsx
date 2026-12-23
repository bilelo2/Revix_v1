import React,{useEffect,useState} from 'react';
import {Building2,Plus,RefreshCw,Check,Ban,Pencil} from 'lucide-react';
import {atualizarTenant,criarTenant,listarTenants,sugerirSlug,type TenantMeta} from '../api';

const initialForm={nome:'',slug:'',adminUsername:'',adminName:'',adminEmail:'',adminPassword:''};
const SLUG_RE=/^[a-z0-9][a-z0-9-]{2,30}$/;
const RESERVED=new Set(['api','admin','www','v','health']);

type Props={isPlatform:boolean;onDetalhe?:(id:number)=>void;onError?:(message:string)=>void;onNotify?:(message:string)=>void};

export default function PlatformTenants({isPlatform,onDetalhe,onError,onNotify}:Props){
 // A proteção no pai continua existindo; aqui nem o painel é montado sem is_platform.
 if(!isPlatform)return null;
 return <PlatformTenantsPanel onDetalhe={onDetalhe} onError={onError} onNotify={onNotify}/>;
}

function PlatformTenantsPanel({onDetalhe,onError,onNotify}:Omit<Props,'isPlatform'>){
 const [rows,setRows]=useState<TenantMeta[]>([]);
 const [form,setForm]=useState({...initialForm});
 const [slugEdited,setSlugEdited]=useState(false);
 const [busy,setBusy]=useState(false);
 const [error,setError]=useState('');
 const [notice,setNotice]=useState('');

 const showError=(e:unknown)=>{const message=e instanceof Error?e.message:String(e);setError(message);onError?.(message)};
 const load=async()=>setRows(await listarTenants());
 useEffect(()=>{load().catch(showError)},[]);

 const changeName=(nome:string)=>setForm(old=>({...old,nome,slug:slugEdited?old.slug:sugerirSlug(nome)}));
 const submit=async(e:React.FormEvent)=>{
  e.preventDefault();setError('');setNotice('');
  const slug=form.slug.trim().toLowerCase();
  if(!form.nome.trim()){showError(new Error('Informe o nome da oficina.'));return}
  if(!SLUG_RE.test(slug)){showError(new Error('Código inválido. Use de 3 a 31 letras minúsculas, números ou hífens.'));return}
  if(RESERVED.has(slug)){showError(new Error('Este código é reservado. Escolha outro.'));return}
  if(form.adminPassword.length<4||form.adminPassword.length>256){showError(new Error('A senha do administrador deve ter entre 4 e 256 caracteres.'));return}
  setBusy(true);
  try{
   const created=await criarTenant({nome:form.nome,slug,admin:{username:form.adminUsername,nome:form.adminName,email:form.adminEmail,password:form.adminPassword}});
   setForm({...initialForm});setSlugEdited(false);
   const message=`Oficina "${created.nome}" criada com o código "${created.slug}".`;
   setNotice(message);onNotify?.(message);
   await load();
  }catch(err){showError(err)}finally{setBusy(false)}
 };
 const update=async(row:TenantMeta,data:{nome?:string;ativo?:boolean})=>{
  setError('');setNotice('');setBusy(true);
  try{
   const changed=await atualizarTenant(row.id,data);
   const message=data.nome!==undefined
    ?`Oficina renomeada para "${changed.nome}".`
    :`Oficina "${changed.nome}" ${changed.ativo?'ativada':'desativada'}.`;
   setNotice(message);onNotify?.(message);
   await load();
  }catch(err){showError(err)}finally{setBusy(false)}
 };
 const rename=(row:TenantMeta)=>{
  const nome=window.prompt('Novo nome da oficina',row.nome);
  if(nome===null||!nome.trim()||nome.trim()===row.nome)return;
  void update(row,{nome:nome.trim()});
 };

 return <>
  <div className="page-heading"><div><div className="eyebrow">PLATAFORMA</div><h1>Oficinas</h1><p>Crie e administre as oficinas da plataforma. Nenhum dado de ordens ou financeiro é exibido aqui.</p></div><button className="btn" onClick={()=>{setError('');setNotice('');load().catch(showError)}}><RefreshCw size={17}/> Atualizar lista</button></div>
  {error&&<div className="alert">{error}</div>}
  {notice&&<div className="notice">✓ {notice}</div>}
  <div className="dashboard-grid">
   <form className="panel" onSubmit={submit}><h3>Nova oficina</h3><div className="form-grid">
    <label className="wide">Nome da oficina<input required maxLength={120} value={form.nome} onChange={e=>changeName(e.target.value)} placeholder="Ex.: Oficina Centro"/></label>
    <label className="wide">Código da oficina (slug)<input required value={form.slug} onChange={e=>{setSlugEdited(true);setForm({...form,slug:e.target.value.toLowerCase().replace(/[^a-z0-9-]/g,'').slice(0,31)})}} placeholder="oficina-centro"/><small className="muted">Sugerido a partir do nome; editável e imutável depois de criado.</small></label>
    <label>Login do administrador<input required minLength={3} maxLength={80} autoComplete="off" value={form.adminUsername} onChange={e=>setForm({...form,adminUsername:e.target.value.toLowerCase()})}/></label>
    <label>Nome do administrador<input required maxLength={120} value={form.adminName} onChange={e=>setForm({...form,adminName:e.target.value})}/></label>
    <label>E-mail de recuperação<input type="email" maxLength={254} value={form.adminEmail} onChange={e=>setForm({...form,adminEmail:e.target.value})}/></label>
    <label>Senha provisória (mínimo de 4 caracteres)<input required type="password" minLength={4} maxLength={256} autoComplete="new-password" value={form.adminPassword} onChange={e=>setForm({...form,adminPassword:e.target.value})}/></label>
   </div><button className="btn primary" disabled={busy}><Plus size={17}/> {busy?'Criando…':'Criar oficina'}</button></form>
   <div className="panel"><div className="panel-title"><h3>Oficinas cadastradas</h3><span>{rows.length} no total</span></div>
    <div className="table-wrap"><table><thead><tr><th>Nome</th><th>Código</th><th>Status</th><th>Criada em</th><th>Ações</th></tr></thead><tbody>
     {rows.map(row=><tr key={row.id}><td><strong>{row.nome}</strong><small>ID {row.id}</small></td><td className="bold-cell">{row.slug}</td><td><span className={'status '+(row.ativo?'green':'gray')}>{row.ativo?'Ativa':'Inativa'}</span></td><td>{row.criado_em?new Date(row.criado_em).toLocaleString('pt-BR'):'—'}</td><td><div className="cell-actions">{onDetalhe&&<button className="btn small primary" onClick={()=>onDetalhe(row.id)}>Detalhes</button>}<button className="btn small" title="Renomear" disabled={busy} onClick={()=>rename(row)}><Pencil size={15}/> Renomear</button><button className="btn small" disabled={busy} onClick={()=>void update(row,{ativo:!row.ativo})}>{row.ativo?<><Ban size={15}/> Desativar</>:<><Check size={15}/> Ativar</>}</button></div></td></tr>)}
    </tbody></table>{rows.length===0&&<div className="empty"><Building2 size={22}/><p>Nenhuma oficina cadastrada.</p></div>}</div>
   </div>
  </div>
 </>;
}
