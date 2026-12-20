import React from 'react';
import { Check, Download, Plus } from 'lucide-react';
import { post } from '../api';
import { brl, formatDate, movementCats, toCsv, type Order } from '../types';
import FinanceAgenda from '../FinanceAgenda';
import FinanceIntegrations from '../FinanceIntegrations';
import { Kpi } from '../components/ui';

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
  return <>
    {truncated && <div className="alert">Seleção de OS parcial: {orders.length} de {total} ordens carregadas. Para receber uma OS não listada, informe o número diretamente no formulário.</div>}
    {isAdmin && <FinanceIntegrations />}
    <FinanceAgenda canWrite={can('finance.write')} />
    <div className="page-heading"><div><div className="eyebrow">CONTROLE FINANCEIRO</div>
      <h1>Financeiro</h1><p>Recebimentos de OS e movimentações do caixa.</p></div></div>
    <div className="kpi-grid">
      <Kpi title="Recebimentos OS" value={brl(summary.recebido_os)} />
      <Kpi title="A receber" value={brl(summary.a_receber)} />
      <Kpi title="Outras entradas" value={brl(summary.outras_entradas)} />
      <Kpi title="Custos e tributos" value={brl((summary.custos || 0) + (summary.tributos || 0))} />
      <Kpi title="Saldo do caixa" value={brl(summary.saldo_caixa)} />
    </div>
    {can('finance.write') && <div className="finance-forms">
      <form className="panel" onSubmit={e => { e.preventDefault(); void action(() => post('/finance/payments', newPayment), 'Recebimento registrado'); }}>
        <h3>Receber ordem de serviço</h3>
        <div className="form-grid">
          <label>OS<select required value={newPayment.numero_os} onChange={e => setNewPayment({ ...newPayment, numero_os: e.target.value })}>
            <option value="">Selecione</option>
            {orders.filter(o => o.status !== 'ORÇAMENTO').map(o => <option key={o.numero} value={o.numero}>#{o.numero} — {o.cliente_nome}</option>)}
          </select></label>
          <label>Valor (R$)<input required type="number" min="0.01" step="0.01" value={newPayment.valor || ''}
            onChange={e => setNewPayment({ ...newPayment, valor: Number(e.target.value) })} /></label>
          <label>Forma de pagamento<select value={newPayment.metodo} onChange={e => setNewPayment({ ...newPayment, metodo: e.target.value })}>
            {['PIX', 'Dinheiro', 'Cartão', 'Transferência'].map(m => <option key={m}>{m}</option>)}
          </select></label>
          <label>Data<input value={newPayment.data} onChange={e => setNewPayment({ ...newPayment, data: e.target.value })} /></label>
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
          <label>Valor (R$)<input required min="0.01" step="0.01" type="number" value={newEntry.valor || ''}
            onChange={e => setNewEntry({ ...newEntry, valor: Number(e.target.value) })} /></label>
          <label>Data<input value={newEntry.data} onChange={e => setNewEntry({ ...newEntry, data: e.target.value })} /></label>
          <label className="wide">Descrição<input value={newEntry.descricao} onChange={e => setNewEntry({ ...newEntry, descricao: e.target.value })} /></label>
        </div>
        <button className="btn primary"><Plus size={17} /> Salvar lançamento</button>
      </form>
    </div>}
    <div className="dashboard-grid">
      <div className="panel"><div className="panel-title"><h3>Recebimentos de OS</h3>
        <button className="btn small" onClick={() => toCsv(payments, 'bg_recebimentos.csv')}><Download size={15} /> CSV</button></div>
        <div className="table-wrap"><table><thead><tr><th>OS</th><th>Data</th><th>Método</th><th>Valor</th></tr></thead>
          <tbody>{payments.map(p => <tr key={p.id}><td>#{p.numero_os}</td><td>{formatDate(p.data)}</td>
            <td>{p.metodo}</td><td>{brl(p.valor)}</td></tr>)}</tbody></table></div>
      </div>
      <div className="panel"><div className="panel-title"><h3>Movimentação de caixa</h3>
        <button className="btn small" onClick={() => toCsv(entries, 'bg_caixa.csv')}><Download size={15} /> CSV</button></div>
        <div className="table-wrap"><table><thead><tr><th>Data</th><th>Categoria</th><th>Tipo</th><th>Valor</th></tr></thead>
          <tbody>{entries.map(p => <tr key={p.id}><td>{formatDate(p.data)}</td>
            <td>{p.categoria}<small>{p.descricao}</small></td><td>{p.tipo}</td><td>{brl(p.valor)}</td></tr>)}</tbody></table></div>
      </div>
    </div>
  </>;
}
