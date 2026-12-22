import React, { useEffect, useMemo, useState } from 'react';
import { Check, Download, Plus, Trash2 } from 'lucide-react';
import { del, post } from '../api';
import { brl, formatDate, movementCats, toCsv, type Order } from '../types';
import FinanceAgenda from '../FinanceAgenda';
import FinanceIntegrations from '../FinanceIntegrations';
import { Kpi } from '../components/ui';
import MoneyInput from '../components/MoneyInput';
import { currentMonth, monthLabel, monthlyTotals, orderBalance, shiftMonth } from '../ux';

type EntryForm = { tipo: string; categoria: string; descricao: string; valor: number; data: string };
type PaymentForm = { numero_os: string; valor: number; metodo: string; data: string };

export default function Finance({ isAdmin, summary, entries, payments, orders, total, truncated, can, newEntry, setNewEntry, newPayment, setNewPayment, action }: {
  isAdmin: boolean;
  summary: Record<string, number>;
  entries: any[];
  payments: any[];
  orders: Order[];
  total: number;
  truncated: boolean;
  can: (permission: string) => boolean;
  newEntry: EntryForm;
  setNewEntry: (value: EntryForm) => void;
  newPayment: PaymentForm;
  setNewPayment: (value: PaymentForm) => void;
  action: (fn: () => Promise<unknown>, success: string) => Promise<void>;
}) {
  const [month, setMonth] = useState(currentMonth);
  const totals = useMemo(() => monthlyTotals(payments, entries, orders, month), [payments, entries, orders, month]);
  const receivable = useMemo(() => orders.filter(o => o.status !== 'ORÇAMENTO'), [orders]);
  const selected = receivable.find(o => String(o.numero) === newPayment.numero_os);
  const balance = orderBalance(selected, payments);
  // Valor sugerido = saldo da OS escolhida (também quando vem do botão "Receber" da OS).
  useEffect(() => {
    if (selected && !newPayment.valor && balance > 0) setNewPayment({ ...newPayment, valor: balance });
  }, [newPayment.numero_os, balance]);
  const hasQuote = orders.some(o => o.status === 'ORÇAMENTO');
  return <>
    {truncated && <div className="alert">Seleção de OS parcial: {orders.length} de {total} ordens carregadas. Para receber uma OS não listada, informe o número diretamente no formulário.</div>}
    <div className="page-heading"><div><div className="eyebrow">CONTROLE FINANCEIRO</div>
      <h1>Financeiro</h1><p>Recebimentos de OS e movimentações do caixa.</p></div></div>
    <section className="panel month-panel" aria-label="Resumo do mês">
      <div className="panel-title"><h3>Faturamento de {monthLabel(month)}</h3>
        <div className="month-nav">
          <button className="btn small" type="button" aria-label="Mês anterior" onClick={() => setMonth(shiftMonth(month, -1))}>‹ Anterior</button>
          <button className="btn small" type="button" disabled={month === currentMonth()} onClick={() => setMonth(currentMonth())}>Mês atual</button>
          <button className="btn small" type="button" aria-label="Próximo mês" onClick={() => setMonth(shiftMonth(month, 1))}>Próximo ›</button>
        </div></div>
      <div className="kpi-grid">
        <Kpi title="Recebido no mês" value={brl(totals.recebido)} helper="Pagamentos de OS no período" />
        <Kpi title="Outras entradas" value={brl(totals.entradas)} helper="Lançamentos de caixa" />
        <Kpi title="Saídas" value={brl(totals.saidas)} helper="Custos e despesas lançados" />
        <Kpi title={totals.saldo < 0 ? 'Prejuízo do mês' : 'Resultado do mês'} value={brl(Math.abs(totals.saldo))} loss={totals.saldo < 0}
          helper={totals.saldo < 0 ? 'Saídas maiores que recebido + entradas' : 'Recebido + entradas − saídas'} />
        <Kpi title="OS abertas no mês" value={String(totals.osCriadas)} helper={truncated ? 'Das OS carregadas' : 'Ordens criadas'} />
      </div>
    </section>
    {can('finance.write') && <div className="finance-forms">
      <form className="panel" onSubmit={e => { e.preventDefault(); void action(() => post('/finance/payments', newPayment), 'Recebimento registrado'); }}>
        <h3>Receber ordem de serviço</h3>
        <div className="form-grid">
          <label className="wide">Ordem de serviço<select required value={newPayment.numero_os} onChange={e => {
            const o = receivable.find(x => String(x.numero) === e.target.value);
            setNewPayment({ ...newPayment, numero_os: e.target.value, valor: o ? orderBalance(o, payments) : 0 });
          }}>
            <option value="">{receivable.length ? 'Selecione a OS' : 'Nenhuma OS disponível para receber'}</option>
            {receivable.map(o => <option key={o.numero} value={o.numero}>#{o.numero} — {o.cliente_nome} · saldo {brl(orderBalance(o, payments))}</option>)}
          </select>
            <small className="field-hint">{hasQuote ? 'Ordens em ORÇAMENTO não aparecem aqui: aprove a OS para poder receber.' : 'Só aparecem ordens já aprovadas (fora de orçamento).'}</small>
          </label>
          <label>Valor (R$){selected && <small className="field-hint">Saldo da OS: {brl(balance)}</small>}<MoneyInput required placeholder="0,00" value={newPayment.valor}
            onValue={v => setNewPayment({ ...newPayment, valor: v })} /></label>
          <label>Forma de pagamento<select value={newPayment.metodo} onChange={e => setNewPayment({ ...newPayment, metodo: e.target.value })}>
            {['PIX', 'Dinheiro', 'Cartão', 'Transferência'].map(m => <option key={m}>{m}</option>)}
          </select></label>
          <label>Data<input required type="date" value={newPayment.data} onChange={e => setNewPayment({ ...newPayment, data: e.target.value })} /></label>
        </div>
        <button className="btn primary" type="submit"><Check size={17} /> Registrar recebimento</button>
      </form>
      <form className="panel" onSubmit={e => { e.preventDefault(); void action(() => post('/finance/entries', newEntry), 'Lançamento registrado'); }}>
        <h3>Novo lançamento de caixa</h3>
        <div className="form-grid">
          <label>Tipo<select value={newEntry.tipo} onChange={e => {
            const tipo = e.target.value; setNewEntry({ ...newEntry, tipo, categoria: movementCats[tipo][0] });
          }}><option>ENTRADA</option><option>SAÍDA</option></select></label>
          <label>Categoria<select value={newEntry.categoria} onChange={e => setNewEntry({ ...newEntry, categoria: e.target.value })}>
            {movementCats[newEntry.tipo].map(c => <option key={c}>{c}</option>)}
          </select></label>
          <label>Valor (R$)<MoneyInput required placeholder="0,00" value={newEntry.valor}
            onValue={v => setNewEntry({ ...newEntry, valor: v })} /></label>
          <label>Data<input required type="date" value={newEntry.data} onChange={e => setNewEntry({ ...newEntry, data: e.target.value })} /></label>
          <label className="wide">Descrição<input value={newEntry.descricao} onChange={e => setNewEntry({ ...newEntry, descricao: e.target.value })} /></label>
        </div>
        <button className="btn primary"><Plus size={17} /> Salvar lançamento</button>
      </form>
    </div>}
    <h2 className="section-title">Acumulado do caixa</h2>
    <div className="kpi-grid">
      <Kpi title="Recebimentos OS" value={brl(summary.recebido_os)} helper="Total recebido em OS" />
      <Kpi title="A receber" value={brl(summary.a_receber)} helper="OS aprovadas não quitadas" />
      <Kpi title="Outras entradas" value={brl(summary.outras_entradas)} helper="Lançamentos de entrada" />
      <Kpi title="Custos e tributos" value={brl((summary.custos || 0) + (summary.tributos || 0))} helper="Saídas lançadas" />
      <Kpi title={(summary.saldo_caixa || 0) < 0 ? 'Prejuízo acumulado' : 'Saldo do caixa'} value={brl(Math.abs(summary.saldo_caixa || 0))} loss={(summary.saldo_caixa || 0) < 0}
        helper={(summary.saldo_caixa || 0) < 0 ? 'Saídas maiores que recebido + entradas' : 'Recebido + entradas − saídas'} />
    </div>
    <div className="dashboard-grid">
      <div className="panel"><div className="panel-title"><h3>Recebimentos de OS</h3>
        <button className="btn small" onClick={() => toCsv(payments, 'bg_recebimentos.csv')}><Download size={15} /> CSV</button></div>
        <div className="table-wrap"><table><thead><tr><th>OS</th><th>Data</th><th>Método</th><th>Valor</th></tr></thead>
          <tbody>{payments.map(p => <tr key={p.id}><td>#{p.numero_os}</td><td>{formatDate(p.data)}</td>
            <td>{p.metodo}</td><td>{brl(p.valor)}</td></tr>)}</tbody></table></div>
      </div>
      <div className="panel"><div className="panel-title"><h3>Movimentação de caixa</h3>
        <button className="btn small" onClick={() => toCsv(entries, 'bg_caixa.csv')}><Download size={15} /> CSV</button></div>
        <div className="table-wrap"><table><thead><tr><th>Data</th><th>Categoria</th><th>Tipo</th><th>Valor</th>{can('finance.write') && <th>Ações</th>}</tr></thead>
          <tbody>{entries.map(p => <tr key={p.id}><td>{formatDate(p.data)}</td>
            <td>{p.categoria}<small>{p.descricao}</small></td><td>{p.tipo}</td><td>{brl(p.valor)}</td>
            {can('finance.write') && <td><button className="icon-button red" aria-label={`Excluir movimentação de ${brl(p.valor)} em ${formatDate(p.data)}`} title="Excluir movimentação"
              onClick={() => { if (window.confirm(`Excluir esta movimentação de ${brl(p.valor)} (${p.categoria})?`)) void action(() => del('/finance/entries/' + p.id), 'Movimentação excluída'); }}><Trash2 size={17} /></button></td>}
          </tr>)}</tbody></table></div>
      </div>
    </div>
    <FinanceAgenda canWrite={can('finance.write')} />
    {isAdmin && <details className="panel fold"><summary>Impostos e NFS-e (administrador)</summary><FinanceIntegrations /></details>}
  </>;
}
