import { useCallback, useEffect, useRef, useState } from 'react';
import { api, post } from '../api';
import { errMsg } from '../ux';

type Conv = { id: number; assunto: string; categoria: string; status: string; criada_por: string; atualizada_em: string;
  nao_lida_plataforma: boolean; nao_lida_oficina: boolean; oficina?: string; slug?: string };
type Msg = { id: number; autor_tipo: string; autor: string; texto: string; criada_em: string };
type Thread = Conv & { mensagens: Msg[] };

const CAT: Record<string, string> = { duvida: 'Dúvida', reclamacao: 'Reclamação' };
const hora = (iso: string) => new Date(iso).toLocaleString('pt-BR');

/** Chat de suporte: modo "oficina" (abre e responde) ou "plataforma" (caixa de entrada). */
export default function Suporte({ modo, notify }: { modo: 'oficina' | 'plataforma'; notify: (m: string) => void }) {
  const plat = modo === 'plataforma';
  const base = plat ? '/platform/suporte' : '/suporte/conversas';
  const lado = plat ? 'nao_lida_plataforma' : 'nao_lida_oficina';
  const [lista, setLista] = useState<Conv[]>([]);
  const [filtro, setFiltro] = useState<'aberto' | 'resolvido' | ''>('aberto');
  const [sel, setSel] = useState<number | null>(null);
  const [thread, setThread] = useState<Thread | null>(null);
  const [texto, setTexto] = useState('');
  const [nova, setNova] = useState({ assunto: '', categoria: 'duvida', texto: '' });
  const [criando, setCriando] = useState(false);
  const [erro, setErro] = useState('');
  const fim = useRef<HTMLDivElement>(null);

  const carregarLista = useCallback(async () => {
    try { setLista(await api<Conv[]>(base + (plat && filtro ? `?status=${filtro}` : ''))); } catch { /* mantém */ }
  }, [base, plat, filtro]);
  const carregarThread = useCallback(async (id: number) => {
    try { setThread(await api<Thread>(`${base}/${id}`)); } catch (e) { setErro(errMsg(e)); }
  }, [base]);

  useEffect(() => { void carregarLista(); const t = setInterval(carregarLista, 30000); return () => clearInterval(t); }, [carregarLista]);
  useEffect(() => {
    if (sel == null) { setThread(null); return; }
    void carregarThread(sel);
    const t = setInterval(() => void carregarThread(sel), 30000);
    return () => clearInterval(t);
  }, [sel, carregarThread]);
  useEffect(() => { fim.current?.scrollIntoView?.({ block: 'nearest' }); }, [thread?.mensagens.length]);

  const acao = async (fn: () => Promise<unknown>, ok?: string) => {
    setErro('');
    try { await fn(); if (ok) notify(ok); await carregarLista(); if (sel != null) await carregarThread(sel); } catch (e) { setErro(errMsg(e)); }
  };
  const enviar = (e: React.FormEvent) => { e.preventDefault(); if (sel == null) return;
    void acao(() => post(`${base}/${sel}/mensagens`, { texto }), undefined).then(() => setTexto('')); };
  const abrir = (e: React.FormEvent) => { e.preventDefault();
    void (async () => { setErro(''); try { const r = await post<{ id: number }>(base, nova); notify('Conversa aberta.'); setNova({ assunto: '', categoria: 'duvida', texto: '' }); setCriando(false); await carregarLista(); setSel(r.id); } catch (er) { setErro(errMsg(er)); } })(); };
  const naoLidas = lista.filter(c => c[lado]).length;

  return <>
    <div className="page-heading"><div><div className="eyebrow">{plat ? 'PLATAFORMA' : 'AJUDA'}</div>
      <h1>Suporte {naoLidas > 0 && <span className="nav-badge" aria-label={`${naoLidas} não lidas`}>{naoLidas}</span>}</h1>
      <p>{plat ? 'Dúvidas e reclamações enviadas pelas oficinas.' : 'Fale com a equipe da plataforma: dúvidas e reclamações.'}</p></div>
      {!plat && <button className="btn primary" onClick={() => setCriando(true)}>Nova conversa</button>}</div>
    {erro && <div className="alert">{erro}</div>}
    {criando && <section className="panel" style={{ marginBottom: 20 }}><h3>Nova conversa</h3>
      <form className="form-grid" onSubmit={abrir}>
        <label>Categoria<select value={nova.categoria} onChange={e => setNova({ ...nova, categoria: e.target.value })}><option value="duvida">Dúvida</option><option value="reclamacao">Reclamação</option></select></label>
        <label>Assunto<input required maxLength={120} value={nova.assunto} onChange={e => setNova({ ...nova, assunto: e.target.value })} /></label>
        <label className="wide">Mensagem<textarea required maxLength={2000} rows={4} value={nova.texto} onChange={e => setNova({ ...nova, texto: e.target.value })} /></label>
        <div className="wide"><button className="btn primary" type="submit">Enviar</button> <button className="btn" type="button" onClick={() => setCriando(false)}>Cancelar</button></div>
      </form></section>}
    <div className="suporte-grid">
      <section className="panel suporte-lista">
        {plat && <div className="filters"><select aria-label="Filtro" value={filtro} onChange={e => setFiltro(e.target.value as typeof filtro)}>
          <option value="aberto">Abertas</option><option value="resolvido">Resolvidas</option><option value="">Todas</option></select></div>}
        {!lista.length && <div className="empty">Nenhuma conversa.</div>}
        <ul>{lista.map(c => <li key={c.id}><button className={'conv ' + (sel === c.id ? 'sel ' : '') + (c[lado] ? 'nova' : '')} onClick={() => setSel(c.id)}>
          <strong>{c.assunto}</strong>
          <small>{plat ? `${c.oficina} · ` : ''}{CAT[c.categoria]} · {c.status === 'aberto' ? 'Aberta' : 'Resolvida'}</small>
          <small>{hora(c.atualizada_em)}</small></button></li>)}</ul>
      </section>
      <section className="panel suporte-thread">
        {!thread ? <div className="empty">Escolha uma conversa.</div> : <>
          <div className="panel-title"><div><h3>{thread.assunto}</h3>
            <small className="muted">{plat ? `${thread.oficina} (${thread.slug}) · ` : ''}{CAT[thread.categoria]} · {thread.status === 'aberto' ? 'Aberta' : 'Resolvida'}</small></div>
            {plat && <button className="btn small" onClick={() => void acao(() => post(`${base}/${thread.id}/status`, { status: thread.status === 'aberto' ? 'resolvido' : 'aberto' }), thread.status === 'aberto' ? 'Conversa resolvida.' : 'Conversa reaberta.')}>{thread.status === 'aberto' ? 'Marcar como resolvida' : 'Reabrir'}</button>}</div>
          <div className="msgs">{thread.mensagens.map(m => <div key={m.id} className={'msg ' + (m.autor_tipo === (plat ? 'plataforma' : 'oficina') ? 'minha' : 'outra')}>
            <small>{m.autor} · {hora(m.criada_em)}</small><p>{m.texto}</p></div>)}<div ref={fim} /></div>
          {thread.status === 'aberto' ? <form className="msg-form" onSubmit={enviar}>
            <textarea required maxLength={2000} rows={2} placeholder="Escreva sua resposta" value={texto} onChange={e => setTexto(e.target.value)} />
            <button className="btn primary" type="submit">Enviar</button></form>
            : <p className="muted">Conversa resolvida.{!plat && ' Abra uma nova conversa se precisar de ajuda.'}</p>}
        </>}
      </section>
    </div>
  </>;
}
