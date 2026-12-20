import React from 'react';
import { formatDateTime } from '../ux';

export default function Audit({ events }: { events: any[] }) {
  return <>
    <div className="page-heading"><div><div className="eyebrow">SEGURANÇA</div>
      <h1>Auditoria de operações</h1><p>Últimas ações registradas no sistema.</p></div>
    </div>
    <div className="panel"><div className="table-wrap"><table>
      <thead><tr><th>Data e hora</th><th>Usuário</th><th>Ação</th><th>Alvo</th></tr></thead>
      <tbody>{events.map((e, i) => <tr key={i}>
        <td>{formatDateTime(e.data_utc || e.data || e.criado_em)}</td>
        <td>{e.usuario_nome || e.usuario || e.nome || (e.usuario_id != null ? 'Usuário #' + e.usuario_id : '—')}</td>
        <td>{e.acao}</td><td>{e.alvo}</td></tr>)}</tbody>
    </table>{events.length === 0 && <div className="empty">Nenhum evento registrado.</div>}</div></div>
  </>;
}
