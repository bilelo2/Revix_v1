import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { api, ApiError, ordersApi, put } from '../api';
import AuthImage from '../components/AuthImage';
import Modal from '../components/Modal';
import { imprimir, type Contexto } from '../printChecklist';
import {
  ESTADOS, achados, completar, itensCatalogo, resumo,
  type CabecalhoOs, type Catalogo, type Dados, type Estado, type Extra, type Item,
} from '../checklistTypes';
import type { Branding, Order } from '../types';
import { errMsg } from '../ux';

type Resposta = { os: CabecalhoOs; versao: number; dados: Partial<Dados> };
type Orcar = { nome: string; tipo: 'pecas_lista' | 'servicos_lista'; qtd: string; valor: string };

const MEDICOES = [['sulco', 'Sulco do pneu (mm)'], ['pressao', 'Pressão (psi)'], ['pastilha', 'Pastilha (mm)'], ['disco', 'Disco (mm)']];
const RODAS = ['DE', 'DD', 'TE', 'TD'];
const itemVazio: Item = { estado: '', obs: '', local: '' };

function Campo({ rotulo, value, onChange, disabled, max = 120, area }: {
  rotulo: string; value: string; onChange: (v: string) => void; disabled: boolean; max?: number; area?: boolean;
}) {
  return <label className={area ? 'wide' : undefined}>{rotulo}
    {area ? <textarea rows={3} maxLength={max} disabled={disabled} value={value} onChange={e => onChange(e.target.value)} />
      : <input maxLength={max} disabled={disabled} value={value} onChange={e => onChange(e.target.value)} />}
  </label>;
}

function LinhaItem({ rotulo, nome, item, disabled, onChange, onOrcar }: {
  rotulo: string; nome: string; item: Item; disabled: boolean;
  onChange: (i: Item) => void; onOrcar?: () => void;
}) {
  const alerta = item.estado === 'A' || item.estado === 'R';
  return <li className={'chk-item' + (item.estado ? ' marcado-' + item.estado : '')}>
    <div className="chk-nome"><b>{rotulo}</b> {nome}</div>
    <div className="chk-estados" role="group" aria-label={`Condição: ${nome}`}>
      {ESTADOS.map(e => <button key={e.id} type="button" title={e.nome} aria-pressed={item.estado === e.id} disabled={disabled}
        className={'chk-op op-' + e.id} onClick={() => onChange({ ...item, estado: item.estado === e.id ? '' as Estado : e.id })}>{e.id}</button>)}
    </div>
    {(alerta || item.obs || item.local) && <div className="chk-detalhe">
      <input aria-label={`Observação: ${nome}`} placeholder="Observação" maxLength={500} disabled={disabled} value={item.obs} onChange={e => onChange({ ...item, obs: e.target.value })} />
      <input aria-label={`Localização: ${nome}`} placeholder="Local (DE, DD, TE, TD)" maxLength={60} disabled={disabled} value={item.local} onChange={e => onChange({ ...item, local: e.target.value })} />
      {alerta && onOrcar && <button type="button" className="btn small" onClick={onOrcar}>Adicionar ao orçamento</button>}
    </div>}
  </li>;
}

export default function Checklist({ can, role, userName, branding, notify }: {
  can: (permission: string) => boolean; role: string; userName: string;
  branding: Branding | null; notify: (message: string) => void;
}) {
  const veValores = role !== 'mecanico';
  const [catalogo, setCatalogo] = useState<Catalogo | null>(null);
  const [ordens, setOrdens] = useState<Order[]>([]);
  const [numero, setNumero] = useState('');
  const [os, setOs] = useState<CabecalhoOs | null>(null);
  const [dados, setDados] = useState<Dados | null>(null);
  const [versao, setVersao] = useState(0);
  const [alterado, setAlterado] = useState(false);
  const [ocupado, setOcupado] = useState(false);
  const [erro, setErro] = useState('');
  const [orcar, setOrcar] = useState<Orcar | null>(null);
  const pedido = useRef(0);
  // O mecânico consulta o checklist de OS finalizada, mas não altera.
  const edita = can('os.write') || (can('os.work') && os?.status !== 'FINALIZADA');

  useEffect(() => {
    let vivo = true;
    Promise.all([api<Catalogo>('/checklist/catalogo'), ordersApi.listAll({ max: 600 })])
      .then(([c, lista]) => { if (vivo) { setCatalogo(c); setOrdens(lista.items); } })
      .catch(e => { if (vivo) setErro(errMsg(e)); });
    return () => { vivo = false; };
  }, []);

  useEffect(() => {
    if (!alterado) return;
    const aviso = (e: BeforeUnloadEvent) => { e.preventDefault(); e.returnValue = ''; };
    window.addEventListener('beforeunload', aviso);
    return () => window.removeEventListener('beforeunload', aviso);
  }, [alterado]);

  const abrir = useCallback(async (n: string) => {
    const meu = ++pedido.current;
    setNumero(n); setOs(null); setDados(null); setErro(''); setAlterado(false);
    if (!n) return;
    try {
      const r = await api<Resposta>(`/orders/${encodeURIComponent(n)}/checklist`);
      if (pedido.current !== meu) return;
      const completo = completar(r.dados);
      if (!r.versao && !completo.tecnico && role === 'mecanico') completo.tecnico = userName;
      setOs(r.os); setVersao(r.versao); setDados(completo);
    } catch (e) { if (pedido.current === meu) setErro(errMsg(e)); }
  }, [role, userName]);

  const mudar = (patch: Partial<Dados>) => { setDados(d => d && { ...d, ...patch }); setAlterado(true); };
  const contagem = useMemo(() => catalogo && dados ? resumo(catalogo, dados) : null, [catalogo, dados]);

  const salvar = async (): Promise<boolean> => {
    if (!dados) return false;
    const limpo: Dados = {
      ...dados,
      itens: Object.fromEntries(Object.entries(dados.itens).filter(([, i]) => i.estado || i.obs || i.local)),
      extras: dados.extras.filter(x => x.nome.trim()),
    };
    setOcupado(true); setErro('');
    try {
      const r = await put<{ versao: number }>(`/orders/${encodeURIComponent(numero)}/checklist`, { versao, dados: limpo });
      setVersao(r.versao); setDados(limpo); setAlterado(false); notify('Checklist salvo');
      return true;
    } catch (e) {
      setErro(e instanceof ApiError && e.status === 409 ? 'Outra pessoa salvou este checklist. Recarregue a OS antes de salvar.' : errMsg(e));
      return false;
    } finally { setOcupado(false); }
  };

  const anexar = async (files: File[], tipo: 'entrada' | 'problema') => {
    if (!files.length || !dados || !os) return;
    setOcupado(true); setErro('');
    try {
      const r = await ordersApi.photos(numero, files);
      const antigas = new Set(os.fotos || []);
      const novas = r.fotos.filter(f => !antigas.has(f));
      setOs({ ...os, fotos: r.fotos });
      mudar({ fotos: [...dados.fotos, ...novas.map(ident => ({ ident, tipo, legenda: '', item: null }))] });
      notify('Fotos anexadas. Escreva as legendas e salve o checklist.');
    } catch (e) { setErro(errMsg(e)); } finally { setOcupado(false); }
  };

  const incluirNoOrcamento = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!orcar) return;
    const qtd = Number(orcar.qtd.replace(',', '.'));
    const valor = Number(orcar.valor.replace(',', '.'));
    if (!orcar.nome.trim() || !(qtd > 0) || !(valor >= 0)) { setErro('Confira descrição, quantidade e valor.'); return; }
    setOcupado(true); setErro('');
    try {
      const atual = await api<Order>(`/orders/${encodeURIComponent(numero)}`);
      await put(`/orders/${encodeURIComponent(numero)}`, {
        versao: atual.versao,
        [orcar.tipo]: [...(atual[orcar.tipo] || []), { descricao: orcar.nome.trim(), qtd, valor_unitario: valor }],
      });
      setOrcar(null); notify('Item incluído no orçamento da OS');
    } catch (e) { setErro(errMsg(e)); } finally { setOcupado(false); }
  };

  const gerar = async (tipo: 'checklist' | 'relatorio') => {
    if (!catalogo || !os || !dados) return;
    setErro('');
    const ctx: Contexto = { catalogo, os, dados, branding };
    try {
      // imprimir() abre a janela antes do primeiro await; a OS é buscada dentro dela.
      if (tipo === 'checklist') await imprimir(tipo, ctx);
      else await imprimir(tipo, ctx, () => api<Order>(`/orders/${encodeURIComponent(numero)}`));
    } catch (e) { setErro(errMsg(e)); }
  };

  const id = dados?.identificacao;
  const setId = (k: keyof Dados['identificacao']) => (v: string) => dados && mudar({ identificacao: { ...dados.identificacao, [k]: v } });
  const trava = !edita || ocupado;

  return <>
    <div className="page-heading"><div><div className="eyebrow">INSPEÇÃO</div>
      <h1>Checklist</h1><p>Inspeção geral IG-01 por ordem de serviço.</p></div></div>
    <div className="panel">
      <label>Ordem de serviço
        <select value={numero} onChange={e => {
          if (alterado && !window.confirm('Há alterações não salvas. Trocar de OS mesmo assim?')) return;
          void abrir(e.target.value);
        }}>
          <option value="">Selecione a OS</option>
          {ordens.map(o => <option key={o.numero} value={o.numero}>#{o.numero} · {o.cliente_nome} · {o.veic_placa} · {o.status}</option>)}
        </select></label>
    </div>
    {erro && <div className="alert" role="alert">{erro} {numero && <button type="button" className="btn small" onClick={() => void abrir(numero)}>Recarregar</button>}</div>}

    {os && dados && catalogo && id && contagem && <>
      <div className="chk-barra">
        <span>{contagem.C} conformes · <b className="txt-a">{contagem.A} atenção</b> · <b className="txt-r">{contagem.R} reparo</b> · {contagem.pendentes} pendentes{alterado ? ' · não salvo' : ''}</span>
        <div>
          <button type="button" className="btn" onClick={() => void gerar('checklist')}>Imprimir checklist</button>
          {veValores && <button type="button" className="btn" onClick={() => void gerar('relatorio')}>Relatório do cliente</button>}
          {edita && <button type="button" className="btn primary" disabled={ocupado} onClick={() => void salvar()}>Salvar</button>}
        </div>
      </div>

      <div className="panel">
        <h3>Recepção e identificação</h3>
        <p className="muted">{os.cliente_nome} · {[os.veic_marca, os.veic_modelo].filter(Boolean).join(' ')} · {os.veic_placa} · km {os.veic_km || '—'}</p>
        <div className="form-grid">
          <Campo rotulo="Técnico" value={dados.tecnico} disabled={trava} onChange={tecnico => mudar({ tecnico })} />
          <Campo rotulo="Ano/modelo" value={id.ano_modelo} disabled={trava} max={40} onChange={setId('ano_modelo')} />
          <Campo rotulo="Motor" value={id.motor} disabled={trava} max={60} onChange={setId('motor')} />
          <Campo rotulo="Combustível" value={id.combustivel} disabled={trava} max={40} onChange={setId('combustivel')} />
          <Campo rotulo="Câmbio" value={id.cambio} disabled={trava} max={60} onChange={setId('cambio')} />
          <Campo rotulo="Nível de combustível" value={id.nivel_combustivel} disabled={trava} max={40} onChange={setId('nivel_combustivel')} />
          <Campo rotulo="Data / hora de entrada" value={id.entrada} disabled={trava} max={40} onChange={setId('entrada')} />
          <Campo rotulo="Queixa do cliente / serviço solicitado" area value={id.queixa} disabled={trava} max={2000} onChange={setId('queixa')} />
        </div>
      </div>

      {catalogo.secoes.map(s => {
        const itens = s.grupos.flatMap(g => g.itens);
        const marcados = itens.filter(i => dados.itens[String(i.n)]?.estado).length;
        return <details key={s.codigo} className="panel chk-secao">
          <summary><b>{s.codigo} · {s.titulo}</b><span>{marcados}/{itens.length}</span></summary>
          {edita && <button type="button" className="btn small" onClick={() => {
            const novos = { ...dados.itens };
            for (const i of itens) { const k = String(i.n); if (!novos[k]?.estado) novos[k] = { ...itemVazio, ...novos[k], estado: 'C' }; }
            mudar({ itens: novos });
          }}>Marcar restantes como conforme</button>}
          {s.grupos.map(g => <div key={g.nome}><h4>{g.nome}</h4><ul className="chk-lista">
            {g.itens.map(i => <LinhaItem key={i.n} rotulo={String(i.n)} nome={i.nome} item={dados.itens[String(i.n)] || itemVazio} disabled={trava}
              onChange={item => mudar({ itens: { ...dados.itens, [String(i.n)]: item } })}
              onOrcar={can('os.write') ? () => setOrcar({ nome: i.nome, tipo: 'servicos_lista', qtd: '1', valor: '' }) : undefined} />)}
          </ul></div>)}
        </details>;
      })}

      <div className="panel">
        <h3>Itens extras</h3>
        <ul className="chk-lista">{dados.extras.map((x, n) => {
          const trocar = (novo: Extra) => mudar({ extras: dados.extras.map((e, i) => i === n ? novo : e) });
          return <li key={n}>
            <input aria-label="Nome do item extra" placeholder="Nome do item" maxLength={200} disabled={trava} value={x.nome} onChange={e => trocar({ ...x, nome: e.target.value })} />
            <ul className="chk-lista"><LinhaItem rotulo={'E' + (n + 1)} nome={x.nome || 'Item extra'} item={x} disabled={trava}
              onChange={item => trocar({ ...x, ...item })}
              onOrcar={can('os.write') ? () => setOrcar({ nome: x.nome, tipo: 'servicos_lista', qtd: '1', valor: '' }) : undefined} /></ul>
          </li>;
        })}</ul>
        {edita && <button type="button" className="btn small" disabled={dados.extras.length >= 50}
          onClick={() => mudar({ extras: [...dados.extras, { ...itemVazio, secao: '', nome: '' }] })}>Adicionar item</button>}
      </div>

      <div className="panel">
        <h3>Registro fotográfico</h3>
        {(['entrada', 'problema'] as const).map(tipo => <div key={tipo}>
          <h4>{tipo === 'entrada' ? 'Como o veículo chegou' : 'Problemas encontrados'}</h4>
          <ul className="chk-fotos">{dados.fotos.map((f, n) => f.tipo !== tipo ? null : <li key={f.ident}>
            <AuthImage id={f.ident} alt={f.legenda || 'Foto da inspeção'} />
            <input aria-label="Legenda da foto" placeholder="Legenda" maxLength={200} disabled={trava} value={f.legenda}
              onChange={e => mudar({ fotos: dados.fotos.map((x, i) => i === n ? { ...x, legenda: e.target.value } : x) })} />
            {edita && <button type="button" className="btn small" disabled={ocupado}
              onClick={() => mudar({ fotos: dados.fotos.filter((_, i) => i !== n) })}>Retirar do checklist</button>}
          </li>)}</ul>
          {edita && <label className="btn small">Anexar fotos<input type="file" accept="image/png,image/jpeg" multiple hidden disabled={ocupado}
            onChange={e => { const fs = Array.from(e.target.files || []); e.target.value = ''; void anexar(fs, tipo); }} /></label>}
        </div>)}
        {edita && (os.fotos || []).some(f => !dados.fotos.some(x => x.ident === f)) && <div>
          <h4>Fotos já anexadas à OS</h4>
          <ul className="chk-fotos">{os.fotos.filter(f => !dados.fotos.some(x => x.ident === f)).map(f => <li key={f}>
            <AuthImage id={f} alt="Foto da OS" />
            <button type="button" className="btn small" onClick={() => mudar({ fotos: [...dados.fotos, { ident: f, tipo: 'entrada', legenda: '', item: null }] })}>Entrada</button>
            <button type="button" className="btn small" onClick={() => mudar({ fotos: [...dados.fotos, { ident: f, tipo: 'problema', legenda: '', item: null }] })}>Problema</button>
          </li>)}</ul>
        </div>}
      </div>

      <div className="panel">
        <h3>Medições</h3>
        <div className="table-wrap"><table><thead><tr><th>Medição</th>{RODAS.map(r => <th key={r}>{r}</th>)}</tr></thead>
          <tbody>{MEDICOES.map(([k, n]) => <tr key={k}><td>{n}</td>{RODAS.map(r => <td key={r}>
            <input className="chk-medida" aria-label={`${n} ${r}`} maxLength={20} disabled={trava} value={dados.medicoes[`${k}_${r}`] || ''}
              onChange={e => mudar({ medicoes: { ...dados.medicoes, [`${k}_${r}`]: e.target.value } })} /></td>)}</tr>)}</tbody></table></div>
        <div className="form-grid">
          {([['tensao_repouso', 'Bateria em repouso (V)'], ['tensao_partida', 'Na partida (V)'], ['tensao_carga', 'Carga (V)'], ['historico_oleo', 'Histórico óleo / distribuição']] as const)
            .map(([k, n]) => <Campo key={k} rotulo={n} value={dados.medicoes[k] || ''} disabled={trava} max={100}
              onChange={v => mudar({ medicoes: { ...dados.medicoes, [k]: v } })} />)}
        </div>

        <h3>Códigos de falha (DTC)</h3>
        {dados.dtcs.map((d, n) => <div className="form-grid" key={n}>
          {([['codigo', 'Código', 30], ['modulo', 'Módulo / status', 100], ['descricao', 'Descrição / evidência', 300], ['acao', 'Ação recomendada', 300]] as const)
            .map(([k, r, max]) => <Campo key={k} rotulo={r} max={max} value={d[k]} disabled={trava}
              onChange={v => mudar({ dtcs: dados.dtcs.map((x, i) => i === n ? { ...x, [k]: v } : x) })} />)}
        </div>)}
        {edita && <button type="button" className="btn small" disabled={dados.dtcs.length >= 30}
          onClick={() => mudar({ dtcs: [...dados.dtcs, { codigo: '', modulo: '', descricao: '', acao: '' }] })}>Adicionar código</button>}

        <h3>Teste de rodagem</h3>
        <div className="form-grid">
          <label>Teste<select disabled={trava} value={dados.rodagem.realizado === null ? '' : dados.rodagem.realizado ? 's' : 'n'}
            onChange={e => mudar({ rodagem: { ...dados.rodagem, realizado: e.target.value === '' ? null : e.target.value === 's' } })}>
            <option value="">Não informado</option><option value="s">Realizado</option><option value="n">Não realizado</option></select></label>
          {([['motivo', 'Motivo', 300], ['km_inicial', 'Km inicial', 20], ['km_final', 'Km final', 20], ['responsavel', 'Responsável', 120]] as const)
            .map(([k, r, max]) => <Campo key={k} rotulo={r} max={max} value={dados.rodagem[k]} disabled={trava}
              onChange={v => mudar({ rodagem: { ...dados.rodagem, [k]: v } })} />)}
        </div>
      </div>

      <div className="panel">
        <h3>Plano de intervenção e conclusão</h3>
        {dados.plano.map((p, n) => {
          const trocar = (k: string) => (v: string) => mudar({ plano: dados.plano.map((x, i) => i === n ? { ...x, [k]: v } : x) });
          return <div className="form-grid" key={n}>
            <Campo rotulo="Item" max={200} value={p.item} disabled={trava} onChange={trocar('item')} />
            <Campo rotulo="Falha / serviço recomendado" max={300} value={p.servico} disabled={trava} onChange={trocar('servico')} />
            <label>Prioridade<select disabled={trava} value={p.prioridade} onChange={e => trocar('prioridade')(e.target.value)}>
              <option value="">—</option><option value="A">A · Atenção</option><option value="R">R · Reparo</option></select></label>
            <Campo rotulo="Prazo / km / observação" max={200} value={p.prazo} disabled={trava} onChange={trocar('prazo')} />
          </div>;
        })}
        {edita && <button type="button" className="btn small" onClick={() => {
          const ja = new Set(dados.plano.map(p => p.item));
          const novos = achados(catalogo, dados).filter(i => !ja.has(i.nome))
            .map(i => ({ item: i.nome, servico: i.obs, prioridade: i.estado as 'A' | 'R', prazo: '' }));
          mudar({ plano: [...dados.plano, ...novos].slice(0, 100) });
        }}>Preencher com itens A e R</button>}
        <div className="form-grid">
          <label>Conclusão<select disabled={trava} value={dados.conclusao} onChange={e => mudar({ conclusao: e.target.value })}>
            <option value="">Selecione</option>
            {Object.entries(catalogo.conclusoes).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
          <label>Situação<select disabled={trava} value={dados.status} onChange={e => mudar({ status: e.target.value as Dados['status'] })}>
            <option value="RASCUNHO">Rascunho</option><option value="CONCLUIDO">Concluído</option></select></label>
          <Campo rotulo="Observações complementares" area max={5000} value={dados.observacoes} disabled={trava} onChange={observacoes => mudar({ observacoes })} />
          <Campo rotulo="Restrições / itens não verificados / comunicação ao cliente" area max={5000} value={dados.restricoes} disabled={trava} onChange={restricoes => mudar({ restricoes })} />
          <Campo rotulo="Medições adicionais" area max={5000} value={dados.medicoes_adicionais} disabled={trava} onChange={medicoes_adicionais => mudar({ medicoes_adicionais })} />
        </div>
        {edita && <button type="button" className="btn primary" disabled={ocupado} onClick={() => void salvar()}>Salvar checklist</button>}
      </div>
    </>}

    {orcar && <Modal titleId="orcar-titulo" onClose={() => setOrcar(null)} className="modal-small">
      <form onSubmit={e => void incluirNoOrcamento(e)}>
        <div className="modal-header"><h2 id="orcar-titulo">Adicionar ao orçamento</h2></div>
        <div className="modal-body"><div className="form-grid">
          <label>Tipo<select value={orcar.tipo} onChange={e => setOrcar({ ...orcar, tipo: e.target.value as Orcar['tipo'] })}>
            <option value="servicos_lista">Serviço</option><option value="pecas_lista">Peça</option></select></label>
          <Campo rotulo="Descrição" max={200} value={orcar.nome} disabled={ocupado} onChange={nome => setOrcar({ ...orcar, nome })} />
          <Campo rotulo="Quantidade" max={8} value={orcar.qtd} disabled={ocupado} onChange={qtd => setOrcar({ ...orcar, qtd })} />
          <Campo rotulo="Valor unitário (R$)" max={12} value={orcar.valor} disabled={ocupado} onChange={valor => setOrcar({ ...orcar, valor })} />
        </div>{erro && <div className="alert" role="alert">{erro}</div>}</div>
        <div className="modal-footer"><button type="button" className="btn" onClick={() => setOrcar(null)}>Cancelar</button>
          <button className="btn primary" disabled={ocupado}>Incluir</button></div>
      </form>
    </Modal>}
  </>;
}
