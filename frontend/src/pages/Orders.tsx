import React from 'react';
import { Download, Pencil, Plus, Search, Trash2 } from 'lucide-react';
import { brl, formatDate, statuses, toCsv, type Order } from '../types';
import { Status } from '../components/ui';

export default function Orders({ orders, total, limit, offset, query, onQuery, filter, onFilter, onLimit, onOffset,
  loading = false, can, onNew, onOpen, onDelete }: {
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
  loading?: boolean;
  can: (permission: string) => boolean;
  onNew: () => void;
  onOpen: (order: Order) => void;
  onDelete: (numero: string) => void;
}) {
  const first = total ? offset + 1 : 0;
  const last = Math.min(offset + limit, total);
  const filtering = !!query.trim() || filter !== 'TODAS';
  const clearFilters = () => { onQuery(''); onFilter('TODAS'); };
  const exportCsv = () => toCsv(orders.map(({ fotos, pecas_lista, servicos_lista, ...rest }) => rest), 'bg_ordens.csv');

  return <>
    <div className="page-heading"><div><div className="eyebrow">OPERAÇÃO</div>
      <h1>Ordens de serviço</h1><p>Consulte, acompanhe e atualize os trabalhos.</p></div>
      {can('os.write') && <button className="btn primary" onClick={onNew}><Plus size={18} /> Nova ordem</button>}
    </div>
    <div className="panel">
      <div className="filters">
        <div className="search"><Search size={17} />
          <input aria-label="Buscar ordens de serviço" placeholder="Buscar OS, cliente ou placa" value={query} onChange={e => onQuery(e.target.value)} />
          <span className="search-status" role="status" aria-live="polite">{loading ? 'Buscando…' : ''}</span>
        </div>
        <select aria-label="Filtrar por status" className={filter !== 'TODAS' ? 'filter-active' : ''} value={filter} onChange={e => onFilter(e.target.value)}>
          <option value="TODAS">Todos os status</option>
          {statuses.map(s => <option key={s}>{s}</option>)}
        </select>
        <select aria-label="Itens por página" value={limit} onChange={e => { onLimit(Number(e.target.value)); onOffset(0); }}>
          {[10, 25, 50, 100, 200].map(n => <option key={n} value={n}>{n} por página</option>)}
        </select>
        <button className="btn" onClick={exportCsv}><Download size={17} /> CSV</button>
      </div>
      <div className="table-wrap"><table className="orders-table">
        <thead><tr><th>OS</th><th>Data</th><th>Cliente / Veículo</th><th>Placa</th><th>Status</th>
          {can('finance.read') && <th>Total</th>}<th>Ações</th></tr></thead>
        <tbody>{orders.map(o => <tr key={o.numero} className="order-row" onClick={() => onOpen(o)}>
          <td data-label="OS" className="bold-cell">#{o.numero}</td>
          <td data-label="Data">{formatDate(o.data) || '—'}</td>
          <td data-label="Cliente"><strong className="clip" title={o.cliente_nome}>{o.cliente_nome || '—'}</strong>
            <small className="clip" title={`${o.veic_marca} ${o.veic_modelo}`}>{o.veic_marca} {o.veic_modelo}</small></td>
          <td data-label="Placa">{o.veic_placa || '—'}</td>
          <td data-label="Status"><Status status={o.status} /></td>
          {can('finance.read') && <td data-label="Total">{brl(o.total)}</td>}
          <td data-label="Ações" className="actions-cell"><div className="cell-actions" onClick={e => e.stopPropagation()}>
            <button className="icon-button" title="Abrir OS" aria-label={`Abrir OS ${o.numero}`} onClick={() => onOpen(o)}><Pencil size={17} /></button>
            {can('os.delete') && <button className="icon-button red" title="Excluir OS" aria-label={`Excluir OS ${o.numero}`}
              onClick={() => { if (confirm(`Excluir OS ${o.numero}?`)) onDelete(String(o.numero)); }}><Trash2 size={17} /></button>}
          </div></td>
        </tr>)}</tbody>
      </table>{orders.length === 0 && !loading && <div className="empty">Nenhuma ordem encontrada.{filtering && <> <button className="link-button" type="button" onClick={clearFilters}>Limpar filtros</button></>}</div>}</div>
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
