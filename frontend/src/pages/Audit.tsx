import React from 'react';
import { api, post } from '../api';

type BackupFile = { arquivo: string; tamanho: number; modificado_utc: string };

export default function Audit({ backupFiles, events, isCurrent, onError, onClearError, onNotify, onBackups }: {
  backupFiles: BackupFile[];
  events: any[];
  isCurrent: () => boolean;
  onError: (error: unknown) => void;
  onClearError: () => void;
  onNotify: (message: string) => void;
  onBackups: (files: BackupFile[]) => void;
}) {
  const createBackup = async () => {
    onClearError();
    const current = isCurrent();
    try {
      await post('/admin/backups', {});
      const files = await api<BackupFile[]>('/admin/backups');
      if (current) { onBackups(files); onNotify('Backup criado com sucesso'); }
    } catch (e) { if (current) onError(e); }
  };

  return <>
    <div className="page-heading"><div><div className="eyebrow">SEGURANÇA</div>
      <h1>Auditoria de operações</h1><p>Últimas ações registradas no sistema.</p></div>
      <button type="button" className="btn primary" onClick={() => void createBackup()}>Criar backup agora</button>
    </div>
    <div className="panel"><h3>Backups armazenados no servidor</h3>
      <p className="muted">O agendamento diário é configurado no Windows; esta lista não substitui o teste de restauração.</p>
      <div className="table-wrap"><table><thead><tr><th>Arquivo</th><th>Tamanho</th><th>Data UTC</th></tr></thead>
        <tbody>{backupFiles.map(b => <tr key={b.arquivo}><td>{b.arquivo}</td><td>{(b.tamanho / 1024).toFixed(1)} KB</td>
          <td>{b.modificado_utc ? new Date(b.modificado_utc).toLocaleString('pt-BR') : '—'}</td></tr>)}</tbody></table></div>
    </div>
    <div className="panel"><div className="table-wrap"><table>
      <thead><tr><th>Data UTC</th><th>Usuário ID</th><th>Ação</th><th>Alvo</th></tr></thead>
      <tbody>{events.map((e, i) => <tr key={i}><td>{e.data_utc || '—'}</td><td>{e.usuario_id}</td>
        <td>{e.acao}</td><td>{e.alvo}</td></tr>)}</tbody>
    </table></div></div>
  </>;
}
