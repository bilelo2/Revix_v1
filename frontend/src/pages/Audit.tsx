import React from 'react';

export default function Audit({ events }: { events: any[] }) {
  return <>
    <div className="page-heading"><div><div className="eyebrow">SEGURANÇA</div>
      <h1>Auditoria de operações</h1><p>Últimas ações registradas no sistema.</p></div>
    </div>
    <div className="panel"><div className="table-wrap"><table>
      <thead><tr><th>Data UTC</th><th>Usuário ID</th><th>Ação</th><th>Alvo</th></tr></thead>
      <tbody>{events.map((e, i) => <tr key={i}><td>{e.data_utc || '—'}</td><td>{e.usuario_id}</td>
        <td>{e.acao}</td><td>{e.alvo}</td></tr>)}</tbody>
    </table></div></div>
  </>;
}
