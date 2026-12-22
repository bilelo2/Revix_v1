import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { Download, Plus, Trash2 } from 'lucide-react';
import { api, del, post, put } from '../api';
import { brl, formatDate, toCsv } from '../types';
import { parseQty } from '../money';
import MoneyInput from '../components/MoneyInput';

type Item = { id: number; codigo: string; nome: string; unidade: string; minimo: number; ativo: boolean; saldo: number; preco_compra?: number; preco_venda?: number };
type Nota = { id: number; fornecedor: string; numero: string; serie: string; data_emissao: string; data_entrada: string; valor_total: number };
type Linha = { item_id: string; quantidade: string; preco_unitario: number; preco_venda: number };

const hoje = () => new Date().toISOString().slice(0, 10);
const qtd = (n: number) => String(n).replace('.', ',');
const UNIDADES = ['un', 'L', 'kg', 'm', 'cx', 'par', 'kit'];
const itemVazio = { codigo: '', nome: '', unidade: 'un', minimo: '0', preco_compra: 0, preco_venda: 0 };
const notaVazia = () => ({ fornecedor: '', numero: '', serie: '', data_emissao: hoje(), data_entrada: hoje(), observacao: '' });
const linhaVazia = (): Linha => ({ item_id: '', quantidade: '1', preco_unitario: 0, preco_venda: 0 });

export default function Estoque({ can, notify }: { can: (permission: string) => boolean; notify: (message: string) => void }) {
  const precos = can('estoque.precos');
  const [aba, setAba] = useState<'itens' | 'mover' | 'notas' | 'rel'>('itens');
  const [itens, setItens] = useState<Item[]>([]);
  const [notas, setNotas] = useState<Nota[]>([]);
  const [erro, setErro] = useState('');
  const [busy, setBusy] = useState(false);
  const [editando, setEditando] = useState<number | null>(null);
  const [formItem, setFormItem] = useState(itemVazio);
  const [mov, setMov] = useState({ item_id: '', tipo: 'SAIDA', quantidade: '', motivo: '', os_numero: '' });
  const [nota, setNota] = useState(notaVazia());
  const [linhas, setLinhas] = useState<Linha[]>([linhaVazia()]);
  const [rel, setRel] = useState({ tipo: 'posicao', de: '', ate: '', fornecedor: '', item_id: '' });
  const [relDados, setRelDados] = useState<{ rows: Record<string, unknown>[]; resumo: string } | null>(null);

  const carregar = useCallback(async () => {
    try {
      setItens(await api<Item[]>('/estoque/itens'));
      if (precos) setNotas(await api<Nota[]>('/estoque/notas'));
    } catch (e) { setErro(e instanceof Error ? e.message : 'Falha ao carregar o estoque.'); }
  }, [precos]);
  useEffect(() => { void carregar(); }, [carregar]);

  const rodar = async (fn: () => Promise<unknown>, ok: string): Promise<boolean> => {
    setBusy(true); setErro('');
    try { await fn(); notify(ok); await carregar(); return true; }
    catch (e) { setErro(e instanceof Error ? e.message : 'Operação não concluída.'); return false; }
    finally { setBusy(false); }
  };

  const ativos = useMemo(() => itens.filter(i => i.ativo), [itens]);
  const itemPor = (id: string) => itens.find(i => String(i.id) === id);
  const totalNota = Math.round(linhas.reduce((s, l) => s + (parseQty(l.quantidade) ?? 0) * l.preco_unitario * 100, 0)) / 100;

  const salvarItem = (e: React.FormEvent) => {
    e.preventDefault();
    const minimo = parseQty(formItem.minimo);
    if (minimo === null) { setErro('Estoque mínimo inválido.'); return; }
    const corpo = { ...formItem, minimo, ativo: true };
    void rodar(() => editando === null ? post('/estoque/itens', corpo) : put('/estoque/itens/' + editando, corpo), 'Item salvo').then(ok => {
      if (ok) { setFormItem(itemVazio); setEditando(null); }
    });
  };
  const editar = (i: Item) => {
    setEditando(i.id);
    setFormItem({ codigo: i.codigo, nome: i.nome, unidade: i.unidade, minimo: qtd(i.minimo), preco_compra: i.preco_compra ?? 0, preco_venda: i.preco_venda ?? 0 });
  };
  const alternarAtivo = (i: Item) => void rodar(() => put('/estoque/itens/' + i.id, {
    codigo: i.codigo, nome: i.nome, unidade: i.unidade, minimo: i.minimo, preco_compra: i.preco_compra ?? 0,
    preco_venda: i.preco_venda ?? 0, ativo: !i.ativo }), i.ativo ? 'Item desativado' : 'Item reativado');

  const movimentar = (e: React.FormEvent) => {
    e.preventDefault();
    const q = parseQty(mov.quantidade);
    if (q === null) { setErro('Quantidade inválida. Use até 3 casas decimais, ex.: 1,5.'); return; }
    void rodar(() => post('/estoque/movimentos', { ...mov, item_id: Number(mov.item_id), quantidade: q }),
      mov.tipo === 'SAIDA' ? 'Saída registrada' : 'Ajuste registrado').then(ok => {
      if (ok) setMov({ ...mov, quantidade: '', motivo: '', os_numero: '' });
    });
  };

  const lancarNota = (e: React.FormEvent) => {
    e.preventDefault();
    const itensNota: Record<string, unknown>[] = [];
    for (const l of linhas) {
      const q = parseQty(l.quantidade);
      if (!l.item_id || q === null || q <= 0) { setErro('Confira o item e a quantidade de cada linha.'); return; }
      itensNota.push({ item_id: Number(l.item_id), quantidade: q, preco_unitario: l.preco_unitario, preco_venda: l.preco_venda || null });
    }
    void rodar(() => post('/estoque/notas', { ...nota, valor_total: totalNota, itens: itensNota }), 'Nota fiscal lançada').then(ok => {
      if (ok) { setNota(notaVazia()); setLinhas([linhaVazia()]); }
    });
  };

  const gerar = async () => {
    setErro('');
    const p = new URLSearchParams();
    if (rel.de) p.set('de', rel.de);
    if (rel.ate) p.set('ate', rel.ate);
    if (rel.fornecedor) p.set('fornecedor', rel.fornecedor);
    if (rel.item_id) p.set('item_id', rel.item_id);
    const qs = p.toString() ? '?' + p.toString() : '';
    try {
      if (rel.tipo === 'posicao') {
        const r = await api<any>('/estoque/relatorios/posicao');
        setRelDados({ rows: r.itens.map((i: any) => ({ Código: i.codigo, Item: i.nome, Un: i.unidade, Saldo: qtd(i.saldo), 'Preço de compra': brl(i.preco_compra), 'Preço de venda': brl(i.preco_venda), 'Valor a preço de compra': brl(i.valor_compra), 'Valor a preço de venda': brl(i.valor_venda) })),
          resumo: `Total a preço de compra: ${brl(r.total_compra)} · a preço de venda: ${brl(r.total_venda)}` });
      } else if (rel.tipo === 'minimo') {
        const r = await api<any[]>('/estoque/relatorios/abaixo-minimo');
        setRelDados({ rows: r.map(i => ({ Código: i.codigo, Item: i.nome, Un: i.unidade, Saldo: qtd(i.saldo), Mínimo: qtd(i.minimo) })), resumo: `${r.length} item(ns) no mínimo ou abaixo` });
      } else if (rel.tipo === 'movimentos') {
        const r = await api<any[]>('/estoque/relatorios/movimentos' + qs);
        setRelDados({ rows: r.map(m => ({ Data: formatDate(m.data), Tipo: m.tipo, Código: m.codigo, Item: m.nome, Quantidade: qtd(m.quantidade), 'Preço unitário': brl(m.preco_unitario), Motivo: m.motivo, OS: m.os_numero })), resumo: `${r.length} movimento(s)` });
      } else {
        const r = await api<any>('/estoque/relatorios/notas' + qs);
        setRelDados({ rows: r.notas.map((n: Nota) => ({ Entrada: formatDate(n.data_entrada), Emissão: formatDate(n.data_emissao), Fornecedor: n.fornecedor, Nota: n.numero, Série: n.serie, Total: brl(n.valor_total) })), resumo: `${r.notas.length} nota(s) · total ${brl(r.total)}` });
      }
    } catch (e) { setErro(e instanceof Error ? e.message : 'Falha ao gerar o relatório.'); }
  };

  const abas = [['itens', 'Itens'], ['mover', 'Movimentar'], ...(precos ? [['notas', 'Notas fiscais'], ['rel', 'Relatórios']] : [])] as [typeof aba, string][];

  return <>
    <div className="page-heading"><div><div className="eyebrow">CONTROLE DE ESTOQUE</div>
      <h1>Estoque</h1><p>Itens, entradas por nota fiscal, saídas e relatórios.</p></div></div>
    {erro && <div className="alert err-banner" role="alert">{erro}<button aria-label="Fechar aviso" onClick={() => setErro('')}>×</button></div>}
    <div className="month-nav" role="tablist" style={{ marginBottom: 16 }}>
      {abas.map(([id, nome]) => <button key={id} role="tab" aria-selected={aba === id} className={'btn small' + (aba === id ? ' primary' : '')} onClick={() => setAba(id)}>{nome}</button>)}
    </div>

    {aba === 'itens' && <>
      {precos && <form className="panel" onSubmit={salvarItem} style={{ marginBottom: 20 }}>
        <h3>{editando === null ? 'Novo item' : 'Editar item'}</h3>
        <div className="form-grid">
          <label>Código<input required maxLength={40} value={formItem.codigo} onChange={e => setFormItem({ ...formItem, codigo: e.target.value })} /></label>
          <label>Nome<input required maxLength={200} value={formItem.nome} onChange={e => setFormItem({ ...formItem, nome: e.target.value })} /></label>
          <label>Unidade<select value={formItem.unidade} onChange={e => setFormItem({ ...formItem, unidade: e.target.value })}>{UNIDADES.map(u => <option key={u}>{u}</option>)}</select></label>
          <label>Estoque mínimo<input inputMode="decimal" value={formItem.minimo} onChange={e => setFormItem({ ...formItem, minimo: e.target.value })} /></label>
          <label>Preço de compra (R$)<MoneyInput placeholder="0,00" value={formItem.preco_compra} onValue={v => setFormItem({ ...formItem, preco_compra: v })} /></label>
          <label>Preço de venda (R$)<MoneyInput placeholder="0,00" value={formItem.preco_venda} onValue={v => setFormItem({ ...formItem, preco_venda: v })} /></label>
        </div>
        <button className="btn primary" disabled={busy}><Plus size={17} /> {editando === null ? 'Cadastrar item' : 'Salvar alterações'}</button>
        {editando !== null && <button type="button" className="btn" style={{ marginLeft: 8 }} onClick={() => { setEditando(null); setFormItem(itemVazio); }}>Cancelar</button>}
      </form>}
      <div className="panel"><div className="panel-title"><h3>Itens em estoque</h3>
        <button className="btn small" onClick={() => toCsv(itens.map(i => ({ codigo: i.codigo, nome: i.nome, unidade: i.unidade, saldo: qtd(i.saldo), minimo: qtd(i.minimo) })), 'estoque_itens.csv')}><Download size={15} /> CSV</button></div>
        <div className="table-wrap"><table><thead><tr><th>Código</th><th>Item</th><th>Saldo</th><th>Mínimo</th>{precos && <><th>Compra</th><th>Venda</th><th>Ações</th></>}</tr></thead>
          <tbody>{itens.length === 0 && <tr><td colSpan={7} className="empty">Nenhum item cadastrado.</td></tr>}
            {itens.map(i => <tr key={i.id} style={i.ativo ? undefined : { opacity: .55 }}>
              <td className="bold-cell">{i.codigo}</td><td>{i.nome}{!i.ativo && <small>Inativo</small>}</td>
              <td style={i.ativo && i.minimo > 0 && i.saldo <= i.minimo ? { color: '#c34a55', fontWeight: 800 } : undefined}>{qtd(i.saldo)} {i.unidade}</td>
              <td>{qtd(i.minimo)}</td>
              {precos && <><td>{brl(i.preco_compra)}</td><td>{brl(i.preco_venda)}</td>
                <td className="cell-actions"><button className="btn small" onClick={() => editar(i)}>Editar</button>
                  <button className="btn small" onClick={() => alternarAtivo(i)}>{i.ativo ? 'Desativar' : 'Reativar'}</button></td></>}
            </tr>)}</tbody></table></div></div>
    </>}

    {aba === 'mover' && <form className="panel" onSubmit={movimentar}>
      <h3>Saída ou ajuste de estoque</h3>
      <div className="form-grid">
        <label className="wide">Item<select required value={mov.item_id} onChange={e => setMov({ ...mov, item_id: e.target.value })}>
          <option value="">Selecione o item</option>
          {ativos.map(i => <option key={i.id} value={i.id}>{i.codigo} — {i.nome} (saldo {qtd(i.saldo)} {i.unidade})</option>)}</select></label>
        <label>Tipo<select value={mov.tipo} onChange={e => setMov({ ...mov, tipo: e.target.value })}>
          <option value="SAIDA">Saída</option><option value="AJUSTE">Ajuste (contagem)</option></select></label>
        <label>{mov.tipo === 'SAIDA' ? 'Quantidade que saiu' : 'Quantidade contada'}<input required inputMode="decimal" placeholder="0" value={mov.quantidade} onChange={e => setMov({ ...mov, quantidade: e.target.value })} /></label>
        <label>Nº da OS (opcional)<input maxLength={20} value={mov.os_numero} onChange={e => setMov({ ...mov, os_numero: e.target.value })} /></label>
        <label className="wide">Motivo<input required maxLength={300} placeholder="Ex.: usado na OS, venda balcão, perda" value={mov.motivo} onChange={e => setMov({ ...mov, motivo: e.target.value })} /></label>
      </div>
      <button className="btn primary" disabled={busy}><Plus size={17} /> Registrar</button>
    </form>}

    {aba === 'notas' && precos && <>
      <form className="panel" onSubmit={lancarNota} style={{ marginBottom: 20 }}>
        <h3>Entrada de nota fiscal</h3>
        <div className="form-grid">
          <label>Fornecedor<input required maxLength={200} value={nota.fornecedor} onChange={e => setNota({ ...nota, fornecedor: e.target.value })} /></label>
          <label>Número da nota<input required maxLength={40} value={nota.numero} onChange={e => setNota({ ...nota, numero: e.target.value })} /></label>
          <label>Série<input maxLength={10} value={nota.serie} onChange={e => setNota({ ...nota, serie: e.target.value })} /></label>
          <label>Data de emissão<input required type="date" value={nota.data_emissao} onChange={e => setNota({ ...nota, data_emissao: e.target.value })} /></label>
          <label>Data de entrada<input required type="date" value={nota.data_entrada} onChange={e => setNota({ ...nota, data_entrada: e.target.value })} /></label>
          <label>Observação<input maxLength={2000} value={nota.observacao} onChange={e => setNota({ ...nota, observacao: e.target.value })} /></label>
        </div>
        <div className="panel-title"><h3>Itens da nota</h3>
          <button type="button" className="btn small" onClick={() => setLinhas([...linhas, linhaVazia()])}><Plus size={15} /> Adicionar item</button></div>
        {linhas.map((l, n) => <div key={n} className="form-grid" style={{ gridTemplateColumns: '2fr 1fr 1fr 1fr auto', alignItems: 'end', margin: '8px 0' }}>
          <label>Item<select required value={l.item_id} onChange={e => { const it = itemPor(e.target.value); setLinhas(linhas.map((x, j) => j === n ? { ...x, item_id: e.target.value, preco_unitario: x.preco_unitario || it?.preco_compra || 0 } : x)); }}>
            <option value="">Selecione</option>{ativos.map(i => <option key={i.id} value={i.id}>{i.codigo} — {i.nome}</option>)}</select></label>
          <label>Quantidade<input required inputMode="decimal" value={l.quantidade} onChange={e => setLinhas(linhas.map((x, j) => j === n ? { ...x, quantidade: e.target.value } : x))} /></label>
          <label>Preço de compra (R$)<MoneyInput required placeholder="0,00" value={l.preco_unitario} onValue={v => setLinhas(linhas.map((x, j) => j === n ? { ...x, preco_unitario: v } : x))} /></label>
          <label>Preço de venda (R$)<MoneyInput placeholder="manter" value={l.preco_venda} onValue={v => setLinhas(linhas.map((x, j) => j === n ? { ...x, preco_venda: v } : x))} /></label>
          <button type="button" className="icon-button red" aria-label={`Remover item ${n + 1}`} disabled={linhas.length === 1} onClick={() => setLinhas(linhas.filter((_, j) => j !== n))}><Trash2 size={18} /></button>
        </div>)}
        <div className="order-total"><span>Total da nota</span><strong>{brl(totalNota)}</strong></div>
        <button className="btn primary" disabled={busy}><Plus size={17} /> Lançar nota</button>
      </form>
      <div className="panel"><div className="panel-title"><h3>Notas lançadas</h3></div>
        <div className="table-wrap"><table><thead><tr><th>Entrada</th><th>Fornecedor</th><th>Nota</th><th>Total</th><th>Ações</th></tr></thead>
          <tbody>{notas.length === 0 && <tr><td colSpan={5} className="empty">Nenhuma nota lançada.</td></tr>}
            {notas.map(n => <tr key={n.id}><td>{formatDate(n.data_entrada)}</td><td>{n.fornecedor}</td>
              <td>{n.numero}{n.serie ? '/' + n.serie : ''}</td><td>{brl(n.valor_total)}</td>
              <td><button className="icon-button red" aria-label={`Excluir nota ${n.numero}`} title="Excluir nota"
                onClick={() => { if (window.confirm(`Excluir a nota ${n.numero}? A entrada dos itens será desfeita.`)) void rodar(() => del('/estoque/notas/' + n.id), 'Nota excluída'); }}><Trash2 size={17} /></button></td></tr>)}
          </tbody></table></div></div>
    </>}

    {aba === 'rel' && precos && <div className="panel">
      <h3>Relatórios</h3>
      <div className="form-grid">
        <label>Relatório<select value={rel.tipo} onChange={e => { setRel({ ...rel, tipo: e.target.value }); setRelDados(null); }}>
          <option value="posicao">Posição do estoque</option><option value="movimentos">Movimentos por período</option>
          <option value="minimo">Itens no mínimo ou abaixo</option><option value="notas">Notas fiscais</option></select></label>
        {(rel.tipo === 'movimentos' || rel.tipo === 'notas') && <>
          <label>De<input type="date" value={rel.de} onChange={e => setRel({ ...rel, de: e.target.value })} /></label>
          <label>Até<input type="date" value={rel.ate} onChange={e => setRel({ ...rel, ate: e.target.value })} /></label></>}
        {rel.tipo === 'notas' && <label>Fornecedor<input value={rel.fornecedor} onChange={e => setRel({ ...rel, fornecedor: e.target.value })} /></label>}
        {rel.tipo === 'movimentos' && <label>Item<select value={rel.item_id} onChange={e => setRel({ ...rel, item_id: e.target.value })}>
          <option value="">Todos</option>{itens.map(i => <option key={i.id} value={i.id}>{i.codigo} — {i.nome}</option>)}</select></label>}
      </div>
      <button className="btn primary" onClick={() => void gerar()}>Gerar relatório</button>
      {relDados && <div style={{ marginTop: 20 }}>
        <div className="panel-title"><span>{relDados.resumo}</span>
          <button className="btn small" onClick={() => toCsv(relDados.rows, `estoque_${rel.tipo}.csv`)}><Download size={15} /> CSV</button></div>
        <div className="table-wrap"><table><thead><tr>{relDados.rows[0] && Object.keys(relDados.rows[0]).map(k => <th key={k}>{k}</th>)}</tr></thead>
          <tbody>{relDados.rows.length === 0 && <tr><td className="empty">Nada encontrado.</td></tr>}
            {relDados.rows.map((r, i) => <tr key={i}>{Object.values(r).map((v, j) => <td key={j}>{String(v ?? '')}</td>)}</tr>)}</tbody></table></div>
      </div>}
    </div>}
  </>;
}
