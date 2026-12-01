import React, { useState } from 'react';
import { Download, Pencil, Plus, Printer, Search, Trash2 } from 'lucide-react';
import { brl, formatDate, statuses, toCsv, type Order, type Branding } from '../types';
import { Status } from '../components/ui';
import { printOrder } from '../printOrder';
import WhatsAppOrder from '../WhatsAppOrder';

export default function Orders({ orders, total, limit, offset, query, onQuery, filter, onFilter, onLimit, onOffset,
  can, onNew, onOpen, onDelete, branding, onStatus }: {
  orders: Order[];
  total: number;
  limit: number;
  offset: number;
  query: string;
  onQuery: (value: string) => void;
  filter: string;
  onFilter: (value: string) => void;
  onLimit: (value: number) => void;
  onOffset: (value: number) => void;
  can: (permission: string) => boolean;
  onNew: () => void;
  onOpen: (order: Order) => void;
  onDelete: (numero: string) => void;
  branding?: Branding | null;
  onStatus?: (order: Order, status: string) => Promise<void>;
}) {
  const [updating, setUpdating] = useState<Set<string>>(() => new Set());
  const changeStatus = async (order: Order, status: string) => {
    const numero = order.numero;
    if (!numero || !onStatus || updating.has(numero) || status === order.status) return;
    setUpdating(old => new Set(old).add(numero));
    try { await onStatus(order, status); }
    finally { setUpdating(old => { const next = new Set(old); next.delete(numero); return next; }); }
  };
  const first = total ? offset + 1 : 0;
  const last = Math.min(offset + limit, total);
  const exportCsv = () => toCsv(orders.map(({ fotos, pecas_lista, servicos_lista, ...rest }) => rest), 'bg_ordens.csv');

  return <>
    <div className="page-heading"><div><div className="eyebrow">OPERAÇÃO</div>
      <h1>Ordens de serviço</h1><p>Consulte, acompanhe e atualize os trabalhos.</p></div>
      {can('os.write') && <button className="btn primary" onClick={onNew}><Plus size={18} /> Nova ordem</button>}
    </div>
    <div className="panel">
      <div className="filters">
        <div className="search"><Search size={17} />
          <input placeholder="Buscar por OS, cliente, veículo ou placa" value={query} onChange={e => onQuery(e.target.value)} />
        </div>
        <select aria-label="Filtrar por status" value={filter} onChange={e => onFilter(e.target.value)}>
          <option value="TODAS">Todos os status</option>
          {statuses.map(s => <option key={s}>{s}</option>)}
        </select>
        <select aria-label="Itens por página" value={limit} onChange={e => { onLimit(Number(e.target.value)); onOffset(0); }}>
          {[10, 25, 50, 100, 200].map(n => <option key={n} value={n}>{n} por página</option>)}
        </select>
        <button className="btn" onClick={exportCsv}><Download size={17} /> CSV</button>
      </div>
      <div className="table-wrap"><table>
        <thead><tr><th>OS</th><th>Data</th><th>Cliente / Veículo</th><th>Placa</th><th>Status</th>
          {can('finance.read') && <th>Total</th>}<th>Ações</th></tr></thead>
        <tbody>{orders.map(o => <tr key={o.numero}>
          <td className="bold-cell">#{o.numero}</td>
          <td>{formatDate(o.data) || '—'}</td>
          <td><strong>{o.cliente_nome || '—'}</strong><small>{o.veic_marca} {o.veic_modelo}</small></td>
          <td>{o.veic_placa || '—'}</td>
          <td>{can('os.write') && onStatus && o.numero && o.versao !== undefined &&
            (o.status !== 'FINALIZADA' || can('os.close')) ?
            <select className="quick-status" aria-label={`Status da OS ${o.numero}`}
              value={o.status} disabled={updating.has(o.numero)}
              onChange={e => void changeStatus(o, e.target.value)}>
              {statuses.filter(s => s !== 'FINALIZADA' || can('os.close')).map(s => <option key={s}>{s}</option>)}
            </select> : <Status status={o.status} />}</td>
          {can('finance.read') && <td>{brl(o.total)}</td>}
          <td><div className="cell-actions">
            <button className="icon-button" title="Abrir OS" onClick={() => onOpen(o)}><Pencil size={17} /></button>
            {can('os.write') && can('finance.read') && o.numero && <button className="icon-button" type="button"
              title="Imprimir OS" aria-label={`Imprimir OS ${o.numero}`} onClick={() => printOrder(o, branding)}><Printer size={17} /></button>}
            {can('os.write') && o.numero && <WhatsAppOrder order={o} branding={branding} compact />}
            {can('os.delete') && <button className="icon-button red" title="Excluir OS"
              onClick={() => { if (confirm(`Excluir OS ${o.numero}?`)) onDelete(String(o.numero)); }}><Trash2 size={17} /></button>}
          </div></td>
        </tr>)}</tbody>
      </table>{orders.length === 0 && <div className="empty">Nenhuma ordem encontrada.</div>}</div>
      <div className="panel-title" style={{ marginTop: 18, marginBottom: 0 }}>
        <span>Exibindo {first}–{last} de {total} ordem(ns)</span>
        <div className="cell-actions">
          <button className="btn small" disabled={offset === 0} onClick={() => onOffset(Math.max(0, offset - limit))}>Anterior</button>
          <button className="btn small" disabled={offset + limit >= total} onClick={() => onOffset(offset + limit)}>Próxima</button>
        </div>
      </div>
    </div>
  </>;
}
