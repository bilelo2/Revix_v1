import React from 'react';
import { Plus, Wrench } from 'lucide-react';
import { BarChart, Bar, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { brl, statuses, type Order } from '../types';
import { Kpi, Status } from '../components/ui';
import { currentMonth, monthLabel, monthlyTotals } from '../ux';

export default function Dashboard({ payments = [], orders, total, truncated, summary, can, onNew, onOpen }: {
  payments?: { data?: string; valor?: number }[];
  orders: Order[];
  total: number;
  truncated: boolean;
  summary: Record<string, number>;
  can: (permission: string) => boolean;
  onNew: () => void;
  onOpen: (order: Order) => void;
}) {
  const statusCounts = statuses.map(s => ({
    name: s === 'EM EXECUÇÃO' ? 'EXECUÇÃO' : s === 'AGUARDANDO PEÇA' ? 'AGUARD. PEÇA' : s,
    count: orders.filter(o => o.status === s).length,
  }));
  const totalOpen = orders.filter(o => o.status !== 'FINALIZADA').length;

  return <>
    {truncated && <div className="alert">Indicadores parciais: carregadas {orders.length} de {total} ordens. Use a busca e os filtros em Ordens de serviço para consultar as demais.</div>}
    <div className="page-heading"><div><div className="eyebrow">CENTRAL DE CONTROLE</div>
      <h1>Visão geral</h1><p>Acompanhe os indicadores e o andamento da oficina.</p></div>
      {can('os.write') && <button className="btn primary" onClick={onNew}><Plus size={18} /> Nova OS</button>}
    </div>
    <div className="kpi-grid">
      <Kpi title="Total de OS" value={String(orders.length)} helper="Ordens registradas" />
      <Kpi title="Em aberto" value={String(totalOpen)} helper="Não finalizadas" />
      <Kpi title="Em execução" value={String(orders.filter(o => o.status === 'EM EXECUÇÃO').length)} helper="Na oficina" />
      <Kpi title="Prontas" value={String(orders.filter(o => o.status === 'PRONTO').length)} helper="Aguardando entrega" />
      {can('finance.read') && <>
        <Kpi title={'Recebido em ' + monthLabel(currentMonth())} value={brl(monthlyTotals(payments, [], [], currentMonth()).recebido)} helper="Faturamento do mês atual" />
        <Kpi title="Recebido em OS" value={brl(summary.recebido_os)} helper="Total acumulado" />
        <Kpi title="A receber" value={brl(summary.a_receber)} helper="OS aprovadas não quitadas" />
        <Kpi title="Saldo registrado" value={brl(summary.saldo_caixa)} helper="Recebido + outras entradas − saídas" />
      </>}
    </div>
    <div className="dashboard-grid">
      <div className="panel"><div className="panel-title"><h3>Distribuição das ordens</h3><span>Por status</span></div>
        <div style={{ width: '100%', height: 280 }}>
          <ResponsiveContainer><BarChart data={statusCounts} margin={{ top: 10, right: 15, left: -15, bottom: 25 }}>
            <CartesianGrid vertical={false} stroke="#e8ecf1" />
            <XAxis dataKey="name" tick={{ fontSize: 10 }} angle={-20} textAnchor="end" interval={0} />
            <YAxis allowDecimals={false} /><Tooltip />
            <Bar dataKey="count" fill="#3158cb" radius={[6, 6, 0, 0]} />
          </BarChart></ResponsiveContainer>
        </div>
      </div>
      <div className="panel"><div className="panel-title"><h3>Atividades recentes</h3><span>Últimas OS</span></div>
        <div className="recent-list">{orders.slice(0, 7).map(o => <button className="recent-row" key={o.numero} onClick={() => onOpen(o)}>
          <span className="recent-icon"><Wrench size={18} /></span>
          <span className="recent-content"><strong>OS {o.numero} · {o.cliente_nome || 'Serviço técnico'}</strong>
            <small>{o.veic_modelo} {o.veic_placa}</small></span>
          <Status status={o.status} />
        </button>)}{orders.length === 0 && <p className="muted">Nenhuma OS cadastrada.</p>}</div>
      </div>
    </div>
  </>;
}
