import React from 'react';
import { Plus } from 'lucide-react';
import { post, put } from '../api';
import { profiles } from '../types';

type NewPerson = { username: string; name: string; role: string; password: string; email: string };

export default function Users({ people, newPerson, setNewPerson, action, notify, onError }: {
  people: any[];
  newPerson: NewPerson;
  setNewPerson: (value: NewPerson) => void;
  action: (fn: () => Promise<unknown>, success: string) => Promise<void>;
  notify: (message: string) => void;
  onError: (error: unknown) => void;
}) {
  const edit = (p: any) => {
    const name = window.prompt('Nome', p.name); if (name === null) return;
    const role = window.prompt('Perfil: ' + profiles.join(', '), p.role); if (role === null) return;
    const email = window.prompt('E-mail para recuperação', p.email || ''); if (email === null) return;
    const active = window.confirm('Manter usuário ativo?');
    void action(() => put(`/users/${p.id}`, { name, role, active, email }), 'Usuário atualizado');
  };
  const recoveryKey = async (p: any) => {
    try {
      const result = await post<{ key: string; expires_in_minutes: number }>(`/users/${p.id}/recovery-key`, {});
      window.prompt(`Chave de uso único para @${p.username} (30 minutos). Copie e entregue ao usuário por canal seguro. Ela só aparece agora:`, result.key);
      notify('Chave gerada. Entregue-a ao usuário em segurança.');
    } catch (e) { onError(e); }
  };
  const resetPassword = (p: any) => {
    const password = window.prompt('Nova senha provisória');
    if (password === null) return;
    if (password.length < 4 || password.length > 256) { alert('A senha deve ter entre 4 e 256 caracteres.'); return; }
    void action(() => post(`/users/${p.id}/reset-password`, { password }), 'Senha redefinida');
  };

  return <>
    <div className="page-heading"><div><div className="eyebrow">ADMINISTRAÇÃO</div>
      <h1>Usuários</h1><p>Gerencie acesso e permissões.</p></div></div>
    <div className="dashboard-grid">
      <form className="panel" onSubmit={e => { e.preventDefault(); void action(() => post('/users', newPerson), 'Usuário criado'); }}>
        <h3>Novo usuário</h3>
        <div className="form-grid">
          <label>Nome<input required value={newPerson.name} onChange={e => setNewPerson({ ...newPerson, name: e.target.value })} /></label>
          <label>Login<input required value={newPerson.username} onChange={e => setNewPerson({ ...newPerson, username: e.target.value })} /></label>
          <label>E-mail de recuperação<input type="email" required value={newPerson.email} onChange={e => setNewPerson({ ...newPerson, email: e.target.value })} /></label>
          <label>Perfil<select value={newPerson.role} onChange={e => setNewPerson({ ...newPerson, role: e.target.value })}>
            {profiles.map(p => <option key={p}>{p}</option>)}
          </select></label>
          <label>Senha provisória (mínimo de 4 caracteres)<input required minLength={4} maxLength={256} type="password" value={newPerson.password}
            onChange={e => setNewPerson({ ...newPerson, password: e.target.value })} /></label>
        </div>
        <button className="btn primary"><Plus size={17} /> Criar usuário</button>
      </form>
      <div className="panel"><h3>Contas existentes</h3>
        <div className="people-list">{people.map(p => <div className="person" key={p.id}>
          <div className="user-circle">{p.name[0]?.toUpperCase()}</div>
          <div className="user-info"><strong>{p.name}</strong><small>@{p.username} · {p.role} · {p.active ? 'Ativo' : 'Inativo'}</small></div>
          <button className="btn small" onClick={() => edit(p)}>Editar</button>
          <button className="btn small" type="button" onClick={() => void recoveryKey(p)}>Gerar chave</button>
          <button className="btn small" onClick={() => resetPassword(p)}>Senha</button>
        </div>)}</div>
      </div>
    </div>
  </>;
}
