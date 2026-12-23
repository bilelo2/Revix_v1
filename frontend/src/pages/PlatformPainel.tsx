import React, { useCallback, useEffect, useState } from 'react';
import { api, post, put } from '../api';
import { brl } from '../types';
import { errMsg } from '../ux';
import MoneyInput from '../components/MoneyInput';

type Notify = (m: string) => void;
type Assin = { plano_id?: number; plano: string | null; preco?: number; proximo_vencimento?: string; dias_para_vencer?: number;
  situacao: string; bloquear_atraso?: boolean; dias_tolerancia?: number; observacao?: string };
type Plano = { id: number; nome: string; preco: number; ativo: boolean };
type Detalhe = { id: number; slug: string; nome: string; ativo: boolean; criado_em: string; usuarios_total: number; usuarios_ativos: number;
  ultimo_acesso: string | null; admins: { id: number; username: string; nome: string; ativo: boolean; falhas: number; bloqueado: boolean; troca_pendente: boolean; recusas: number }[]; suspensao_motivo: string;
  assinatura: Assin; conversas_abertas: number };

const SIT: Record<string, [string, string]> = {
  EM_DIA: ['Em dia', 'green'], VENCE_EM_BREVE: ['Vence em breve', 'orange'], ATRASADA: ['Atrasada', 'red'],
  SUSPENSA: ['Suspensa', 'gray'], SEM_ASSINATURA: ['Sem assinatura', 'gray'],
};
export const Situacao = ({ s }: { s: string }) => <span className={'status ' + (SIT[s]?.[1] || 'gray')}>{SIT[s]?.[0] || s}</span>;
const dataBr = (iso?: string) => (iso ? iso.split('-').reverse().join('/') : '—');
const quando = (iso?: string | null) => (iso ? new Date(iso).toLocaleString('pt-BR') : 'nunca');

function useAcao(notify: Notify) {
  const [erro, setErro] = useState('');
  const run = async (fn: () => Promise<unknown>, ok: string, depois?: () => void) => {
    setErro('');
    try { await fn(); notify(ok); depois?.(); } catch (e) { setErro(errMsg(e)); }
  };
  return { erro, run };
}

function RedefinirSenha({ rotulo, onSalvar }: { rotulo: string; onSalvar: (senha: string, trocar: boolean) => Promise<void> }) {
  const [aberto, setAberto] = useState(false);
  const [senha, setSenha] = useState('');
  const [trocar, setTrocar] = useState(true);
  if (!aberto) return <button className="btn small" onClick={() => setAberto(true)}>{rotulo}</button>;
  return <form className="inline-form" onSubmit={async e => { e.preventDefault(); await onSalvar(senha, trocar); setSenha(''); setAberto(false); }}>
    <input type="password" required minLength={4} maxLength={256} placeholder="Nova senha" autoComplete="new-password" value={senha} onChange={e => setSenha(e.target.value)} />
    <label className="check"><input type="checkbox" checked={trocar} onChange={e => setTrocar(e.target.checked)} /> Trocar no primeiro acesso</label>
    <button className="btn small primary" type="submit">Salvar</button>
    <button className="btn small" type="button" onClick={() => setAberto(false)}>Cancelar</button>
  </form>;
}

export function PlatformDetalhe({ id, onClose, notify }: { id: number; onClose: () => void; notify: Notify }) {
  const [d, setD] = useState<Detalhe | null>(null);
  const [planos, setPlanos] = useState<Plano[]>([]);
  const [pags, setPags] = useState<{ id: number; valor: number; data: string; referencia: string }[]>([]);
  const [f, setF] = useState({ plano_id: 0, proximo_vencimento: '', bloquear_atraso: false, dias_tolerancia: 5, observacao: '' });
  const [pag, setPag] = useState({ valor: 0, referencia: '' });
  const [motivo, setMotivo] = useState('');
  const { erro, run } = useAcao(notify);

  const carregar = useCallback(async () => {
    const [det, pl, pg] = await Promise.all([api<Detalhe>(`/platform/tenants/${id}/detalhe`), api<Plano[]>('/platform/planos'),
      api<typeof pags>(`/platform/tenants/${id}/pagamentos`)]);
    setD(det); setPlanos(pl); setPags(pg);
    const a = det.assinatura;
    setF({ plano_id: a.plano_id || pl.find(p => p.ativo)?.id || 0, proximo_vencimento: a.proximo_vencimento || '',
      bloquear_atraso: !!a.bloquear_atraso, dias_tolerancia: a.dias_tolerancia ?? 5, observacao: a.observacao || '' });
  }, [id]);
  useEffect(() => { carregar().catch(() => {}); }, [carregar]);
  if (!d) return <section className="panel"><p className="muted">Carregando…</p></section>;
  const a = d.assinatura;

  return <section className="panel detalhe-oficina">
    <div className="panel-title"><h3>{d.nome} <small className="muted">código {d.slug}</small></h3>
      <button className="btn small" onClick={onClose}>Fechar</button></div>
    {erro && <div className="alert">{erro}</div>}
    <div className="kpi-grid">
      <div className="kpi"><span>Situação</span><strong><Situacao s={a.situacao} /></strong><small>{d.ativo ? 'Oficina ativa' : 'Oficina suspensa'}</small></div>
      <div className="kpi"><span>Usuários</span><strong>{d.usuarios_ativos}/{d.usuarios_total}</strong><small>ativos / total</small></div>
      <div className="kpi"><span>Último acesso</span><strong className="kpi-small">{quando(d.ultimo_acesso)}</strong><small>último login</small></div>
      <div className="kpi"><span>Suporte</span><strong>{d.conversas_abertas}</strong><small>conversas abertas</small></div>
    </div>

    <h3>Assinatura</h3>
    <form className="form-grid" onSubmit={e => { e.preventDefault(); void run(() => put(`/platform/tenants/${id}/assinatura`, f), 'Assinatura salva.', () => void carregar()); }}>
      <label>Plano<select required value={f.plano_id} onChange={e => setF({ ...f, plano_id: Number(e.target.value) })}>
        <option value={0} disabled>Escolha</option>
        {planos.filter(p => p.ativo || p.id === f.plano_id).map(p => <option key={p.id} value={p.id}>{p.nome} — {brl(p.preco)}</option>)}</select></label>
      <label>Próximo vencimento<input type="date" required value={f.proximo_vencimento} onChange={e => setF({ ...f, proximo_vencimento: e.target.value })} /></label>
      <label className="check"><input type="checkbox" checked={f.bloquear_atraso} onChange={e => setF({ ...f, bloquear_atraso: e.target.checked })} /> Bloquear o login em caso de atraso</label>
      <label>Tolerância (dias)<input type="number" min={0} max={60} value={f.dias_tolerancia} onChange={e => setF({ ...f, dias_tolerancia: Number(e.target.value) })} /></label>
      <label className="wide">Observação<input maxLength={300} value={f.observacao} onChange={e => setF({ ...f, observacao: e.target.value })} /></label>
      <div className="wide"><button className="btn primary" type="submit" disabled={!planos.length}>Salvar assinatura</button>
        {!planos.length && <small className="muted"> Cadastre um plano em Assinaturas primeiro.</small>}</div>
    </form>

    {a.plano && <>
      <h4>Registrar pagamento (avança o vencimento em 1 mês)</h4>
      <form className="inline-form" onSubmit={e => { e.preventDefault(); void run(() => post(`/platform/tenants/${id}/pagamentos`, { valor: pag.valor || null, referencia: pag.referencia }), 'Pagamento registrado.', () => { setPag({ valor: 0, referencia: '' }); void carregar(); }); }}>
        <MoneyInput value={pag.valor} onValue={v => setPag({ ...pag, valor: v })} placeholder={`${brl(a.preco || 0)} (valor do plano)`} />
        <input placeholder="Referência (ex.: Pix 12/2026)" maxLength={120} value={pag.referencia} onChange={e => setPag({ ...pag, referencia: e.target.value })} />
        <button className="btn primary" type="submit">Registrar pagamento</button>
      </form>
      {pags.length > 0 && <div className="table-wrap"><table><thead><tr><th>Data</th><th>Valor</th><th>Referência</th></tr></thead>
        <tbody>{pags.map(p => <tr key={p.id}><td>{dataBr(p.data)}</td><td>{brl(p.valor)}</td><td>{p.referencia || '—'}</td></tr>)}</tbody></table></div>}
    </>}

    <h3>Acesso da oficina</h3>
    {d.ativo ? <form className="inline-form" onSubmit={e => { e.preventDefault(); if (window.confirm(`Suspender a oficina ${d.nome}? Todos serão desconectados.`)) void run(() => post(`/platform/tenants/${id}/suspender`, { motivo }), 'Oficina suspensa.', () => void carregar()); }}>
      <input placeholder="Motivo (aparece na tela de login)" maxLength={200} value={motivo} onChange={e => setMotivo(e.target.value)} />
      <button className="btn danger" type="submit">Suspender oficina</button></form>
      : <div className="inline-form"><span className="muted">Motivo: {d.suspensao_motivo || 'não informado'}</span>
        <button className="btn primary" onClick={() => void run(() => post(`/platform/tenants/${id}/reativar`, {}), 'Oficina reativada.', () => void carregar())}>Reativar oficina</button></div>}

    <h3>Administradores da oficina</h3>
    <div className="people-list">{d.admins.map(ad => <div className="person" key={ad.id}>
      <div style={{ flex: 1 }}><strong>{ad.nome}</strong><small> {ad.username}{ad.ativo ? '' : ' · inativo'}{ad.bloqueado ? ' · BLOQUEADO por tentativas erradas' : ''}{ad.troca_pendente ? ' · troca de senha pendente' : ''} · {ad.recusas} login(s) recusado(s)</small></div>
      <RedefinirSenha rotulo="Redefinir senha" onSalvar={(senha, trocar) => run(() => post(`/platform/tenants/${id}/admins/${ad.id}/senha`, { senha, trocar_senha: trocar }), 'Senha redefinida.')} />
    </div>)}</div>
  </section>;
}

export function PlatformAdmins({ notify }: { notify: Notify }) {
  type Adm = { id: number; username: string; nome: string; email: string; ativo: boolean; trocar_senha: boolean };
  const [lista, setLista] = useState<Adm[]>([]);
  const [f, setF] = useState({ username: '', nome: '', email: '', senha: '', trocar_senha: true });
  const { erro, run } = useAcao(notify);
  const carregar = useCallback(async () => setLista(await api<Adm[]>('/platform/admins')), []);
  useEffect(() => { carregar().catch(() => {}); }, [carregar]);
  return <>
    <div className="page-heading"><div><div className="eyebrow">PLATAFORMA</div><h1>Administradores</h1>
      <p>Quem pode gerenciar as oficinas e a plataforma.</p></div></div>
    {erro && <div className="alert">{erro}</div>}
    <section className="panel"><h3>Novo administrador</h3>
      <form className="form-grid" onSubmit={e => { e.preventDefault(); void run(() => post('/platform/admins', { ...f, username: f.username.trim().toLowerCase() }), 'Administrador criado.', () => { setF({ username: '', nome: '', email: '', senha: '', trocar_senha: true }); void carregar(); }); }}>
        <label>Usuário<input required minLength={3} maxLength={80} autoComplete="off" value={f.username} onChange={e => setF({ ...f, username: e.target.value })} /></label>
        <label>Nome<input required maxLength={120} value={f.nome} onChange={e => setF({ ...f, nome: e.target.value })} /></label>
        <label>E-mail<input type="email" maxLength={254} value={f.email} onChange={e => setF({ ...f, email: e.target.value })} /></label>
        <label>Senha<input type="password" required minLength={4} maxLength={256} autoComplete="new-password" value={f.senha} onChange={e => setF({ ...f, senha: e.target.value })} /></label>
        <label className="check wide"><input type="checkbox" checked={f.trocar_senha} onChange={e => setF({ ...f, trocar_senha: e.target.checked })} /> Exigir troca de senha no primeiro acesso</label>
        <div className="wide"><button className="btn primary" type="submit">Criar administrador</button></div>
      </form></section>
    <section className="panel" style={{ marginTop: 20 }}><h3>Administradores da plataforma</h3>
      <div className="people-list">{lista.map(a => <div className="person" key={a.id}>
        <div style={{ flex: 1 }}><strong>{a.nome}</strong><small> {a.username}{a.email ? ' · ' + a.email : ''}{a.trocar_senha ? ' · troca de senha pendente' : ''}</small></div>
        <span className={'status ' + (a.ativo ? 'green' : 'gray')}>{a.ativo ? 'Ativo' : 'Inativo'}</span>
        <button className="btn small" onClick={() => void run(() => post(`/platform/admins/${a.id}/ativo`, { ativo: !a.ativo }), a.ativo ? 'Administrador desativado.' : 'Administrador ativado.', () => void carregar())}>{a.ativo ? 'Desativar' : 'Ativar'}</button>
        <RedefinirSenha rotulo="Redefinir senha" onSalvar={(senha, trocar) => run(() => post(`/platform/admins/${a.id}/senha`, { senha, trocar_senha: trocar }), 'Senha redefinida.')} />
      </div>)}</div></section>
  </>;
}

export function PlatformAssinaturas({ notify, onAbrirOficina }: { notify: Notify; onAbrirOficina: (id: number) => void }) {
  type Linha = Assin & { tenant_id: number; slug: string; nome: string; ativo: boolean };
  const [planos, setPlanos] = useState<Plano[]>([]);
  const [linhas, setLinhas] = useState<Linha[]>([]);
  const [f, setF] = useState<{ id: number | null; nome: string; preco: number; ativo: boolean }>({ id: null, nome: '', preco: 0, ativo: true });
  const { erro, run } = useAcao(notify);
  const carregar = useCallback(async () => {
    const [p, l] = await Promise.all([api<Plano[]>('/platform/planos'), api<Linha[]>('/platform/assinaturas')]);
    setPlanos(p); setLinhas(l);
  }, []);
  useEffect(() => { carregar().catch(() => {}); }, [carregar]);
  return <>
    <div className="page-heading"><div><div className="eyebrow">PLATAFORMA</div><h1>Assinaturas</h1>
      <p>Planos e situação de cada oficina. Os pagamentos são registrados manualmente no detalhe da oficina.</p></div></div>
    {erro && <div className="alert">{erro}</div>}
    <section className="panel"><h3>{f.id ? 'Editar plano' : 'Novo plano'}</h3>
      <form className="inline-form" onSubmit={e => { e.preventDefault(); void run(() => f.id ? put(`/platform/planos/${f.id}`, f) : post('/platform/planos', f), 'Plano salvo.', () => { setF({ id: null, nome: '', preco: 0, ativo: true }); void carregar(); }); }}>
        <input required maxLength={60} placeholder="Nome do plano" value={f.nome} onChange={e => setF({ ...f, nome: e.target.value })} />
        <MoneyInput value={f.preco} onValue={v => setF({ ...f, preco: v })} placeholder="Preço mensal" />
        <label className="check"><input type="checkbox" checked={f.ativo} onChange={e => setF({ ...f, ativo: e.target.checked })} /> Ativo</label>
        <button className="btn primary" type="submit">Salvar plano</button>
        {f.id && <button className="btn" type="button" onClick={() => setF({ id: null, nome: '', preco: 0, ativo: true })}>Cancelar</button>}
      </form>
      <div className="people-list">{planos.map(p => <div className="person" key={p.id}>
        <div style={{ flex: 1 }}><strong>{p.nome}</strong><small> {brl(p.preco)} por mês{p.ativo ? '' : ' · inativo'}</small></div>
        <button className="btn small" onClick={() => setF({ id: p.id, nome: p.nome, preco: p.preco, ativo: p.ativo })}>Editar</button></div>)}
        {!planos.length && <p className="muted">Nenhum plano cadastrado ainda.</p>}</div></section>
    <section className="panel" style={{ marginTop: 20 }}><h3>Oficinas</h3>
      <div className="table-wrap"><table><thead><tr><th>Oficina</th><th>Plano</th><th>Vencimento</th><th>Situação</th><th></th></tr></thead>
        <tbody>{linhas.map(l => <tr key={l.tenant_id}><td><strong>{l.nome}</strong><small>código {l.slug}</small></td><td>{l.plano || '—'}</td>
          <td>{dataBr(l.proximo_vencimento)}{l.dias_para_vencer !== undefined && <small>{l.dias_para_vencer < 0 ? `${-l.dias_para_vencer} dia(s) em atraso` : `em ${l.dias_para_vencer} dia(s)`}</small>}</td>
          <td><Situacao s={l.situacao} /></td><td><button className="btn small" onClick={() => onAbrirOficina(l.tenant_id)}>Abrir</button></td></tr>)}</tbody></table></div></section>
  </>;
}
