import React, { useEffect, useState } from 'react';
import { Check, Copy, Plus } from 'lucide-react';
import { post, put } from '../api';
import { profiles } from '../types';
import { roleLabel } from '../ux';
import Modal from '../components/Modal';
import PasswordField from '../components/PasswordField';

type NewPerson = { username: string; name: string; role: string; password: string; email: string };
export type RunResult = { ok: true } | { ok: false; error?: string };

const blank = (): NewPerson => ({ username: '', name: '', role: 'atendimento', password: '', email: '' });

function EditUserModal({ person, isSelf, run, notify, onClose }: {
  person: any;
  isSelf: boolean;
  run: (fn: () => Promise<unknown>, success: string) => Promise<RunResult>;
  notify: (message: string) => void;
  onClose: () => void;
}) {
  const [name, setName] = useState<string>(person.name || '');
  const [email, setEmail] = useState<string>(person.email || '');
  const [role, setRole] = useState<string>(person.role);
  const [active, setActive] = useState<boolean>(!!person.active);
  const [password, setPassword] = useState('');
  const [oldPassword, setOldPassword] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [key, setKey] = useState('');
  const [showKey, setShowKey] = useState(false);

  const exec = async (fn: () => Promise<unknown>, success: string, closeAfter = false) => {
    setError(''); setBusy(true);
    const result = await run(fn, success);
    setBusy(false);
    if (result.ok) { if (closeAfter) onClose(); return true; }
    if (result.error) setError(result.error);
    return false;
  };
  const save = (e: React.FormEvent) => {
    e.preventDefault();
    if (!name.trim()) { setError('Informe o nome do usuário.'); return; }
    void exec(() => put(`/users/${person.id}`, { name, role, active, email }), 'Usuário atualizado', true);
  };
  const reset = async () => {
    if (password.length < 4 || password.length > 256) { setError('A senha deve ter entre 4 e 256 caracteres.'); return; }
    if (isSelf && !oldPassword) { setError('Informe sua senha atual para redefinir a própria senha.'); return; }
    const body = isSelf ? { password, old_password: oldPassword } : { password };
    if (await exec(() => post(`/users/${person.id}/reset-password`, body), 'Senha redefinida')) { setPassword(''); setOldPassword(''); }
  };
  const generateKey = async () => {
    setError(''); setBusy(true);
    const result = await run(async () => {
      const r = await post<{ key: string }>(`/users/${person.id}/recovery-key`, {});
      setKey(r.key); setShowKey(false);
    }, 'Chave gerada. Entregue-a ao usuário em segurança.');
    setBusy(false);
    if (!result.ok && result.error) setError(result.error);
  };
  const copy = async () => {
    try { await navigator.clipboard.writeText(key); notify('Chave copiada.'); }
    catch { setShowKey(true); setError('Não foi possível copiar automaticamente. Selecione e copie a chave exibida.'); }
  };

  return <Modal titleId="user-edit-title" onClose={onClose} className="modal-small">
    <div className="modal-header"><div><div className="eyebrow">USUÁRIOS</div>
      <h2 id="user-edit-title">Editar @{person.username}</h2></div>
      <button type="button" className="icon-button" data-close aria-label="Fechar" onClick={onClose}>×</button></div>
    <div className="modal-body">
      <form onSubmit={save}>
        <div className="form-grid">
          <label>Nome<input required maxLength={120} value={name} onChange={e => setName(e.target.value)} /></label>
          <label>E-mail de recuperação<input type="email" maxLength={160} value={email} onChange={e => setEmail(e.target.value)} /></label>
          <label>Perfil<select value={role} onChange={e => setRole(e.target.value)}>
            {profiles.map(p => <option key={p} value={p}>{roleLabel(p)}</option>)}
          </select></label>
          <label className="switch-label"><span>Situação</span>
            <span className="switch-row"><input type="checkbox" role="switch" checked={active} onChange={e => setActive(e.target.checked)} />
              {active ? 'Ativo' : 'Inativo'}</span></label>
        </div>
        <button className="btn primary" disabled={busy}><Check size={17} /> Salvar alterações</button>
      </form>
      <div className="items-section">
        <h3>Redefinir senha</h3>
        {isSelf && <PasswordField label="Sua senha atual" autoComplete="current-password" value={oldPassword} onChange={setOldPassword} />}
        <div className="inline-row">
          <PasswordField label="Nova senha provisória (mínimo de 4 caracteres)" minLength={4} maxLength={256} autoComplete="new-password"
            value={password} onChange={setPassword} />
          <button type="button" className="btn" disabled={busy || !password} onClick={() => void reset()}>Redefinir senha</button>
        </div>
      </div>
      <div className="items-section">
        <h3>Chave de recuperação</h3>
        <p className="muted">Chave de uso único, válida por 30 minutos. Entregue ao usuário por um canal seguro; ela só aparece agora.</p>
        <button type="button" className="btn" disabled={busy || !active} onClick={() => void generateKey()}>Gerar chave de recuperação</button>
        {key && <div className="key-box">
          <input readOnly aria-label="Chave de recuperação gerada" type={showKey ? 'text' : 'password'} value={key} />
          <button type="button" className="btn small" aria-pressed={showKey} onClick={() => setShowKey(v => !v)}>{showKey ? 'Ocultar' : 'Mostrar'}</button>
          <button type="button" className="btn small" onClick={() => void copy()}><Copy size={14} /> Copiar</button>
        </div>}
      </div>
      <div role="alert" className="modal-error">{error && <div className="alert">{error}</div>}</div>
    </div>
    <div className="modal-footer"><button type="button" className="btn" onClick={onClose}>Fechar</button></div>
  </Modal>;
}

export default function Users({ people, currentUserId, run, notify, onChanged }: {
  people: any[];
  currentUserId?: number;
  run: (fn: () => Promise<unknown>, success: string) => Promise<RunResult>;
  notify: (message: string) => void;
  onChanged?: () => void;
}) {
  const [newPerson, setNewPerson] = useState<NewPerson>(blank);
  const [formError, setFormError] = useState('');
  const [editing, setEditing] = useState<any | null>(null);
  useEffect(() => { if (editing) setEditing(people.find(p => p.id === editing.id) ? editing : null); }, [people]);

  const create = async (e: React.FormEvent) => {
    e.preventDefault(); setFormError('');
    if (newPerson.password.length < 4 || newPerson.password.length > 256) { setFormError('A senha deve ter entre 4 e 256 caracteres.'); return; }
    const result = await run(() => post('/users', newPerson), 'Usuário criado');
    if (result.ok) { setNewPerson(blank()); onChanged?.(); } else if (result.error) setFormError(result.error);
  };

  return <>
    <div className="page-heading"><div><div className="eyebrow">ADMINISTRAÇÃO</div>
      <h1>Usuários</h1><p>Gerencie acesso e permissões.</p></div></div>
    <div className="dashboard-grid">
      <form className="panel" onSubmit={e => void create(e)}>
        <h3>Novo usuário</h3>
        <div className="form-grid">
          <label>Nome<input required aria-label="Nome" maxLength={120} value={newPerson.name} onChange={e => setNewPerson({ ...newPerson, name: e.target.value })} /></label>
          <label>Login<input required aria-label="Login" maxLength={60} autoComplete="off" value={newPerson.username} onChange={e => setNewPerson({ ...newPerson, username: e.target.value })} /></label>
          <label>E-mail de recuperação<input type="email" required maxLength={160} value={newPerson.email} onChange={e => setNewPerson({ ...newPerson, email: e.target.value })} /></label>
          <label>Perfil<select value={newPerson.role} onChange={e => setNewPerson({ ...newPerson, role: e.target.value })}>
            {profiles.map(p => <option key={p} value={p}>{roleLabel(p)}</option>)}
          </select></label>
          <PasswordField label="Senha provisória (mínimo de 4 caracteres)" required minLength={4} maxLength={256} autoComplete="new-password"
            value={newPerson.password} onChange={password => setNewPerson({ ...newPerson, password })} />
        </div>
        <div role="alert">{formError && <div className="alert">{formError}</div>}</div>
        <button className="btn primary"><Plus size={17} /> Criar usuário</button>
      </form>
      <div className="panel"><h3>Contas existentes</h3>
        <div className="people-list">{people.map(p => <div className="person" key={p.id}>
          <div className="user-circle">{p.name[0]?.toUpperCase()}</div>
          <div className="user-info"><strong>{p.name}</strong><small>@{p.username} · {roleLabel(p.role)} · {p.active ? 'Ativo' : 'Inativo'}</small></div>
          <button className="btn small" type="button" onClick={() => setEditing(p)}>Editar</button>
        </div>)}</div>
      </div>
    </div>
    {editing && <EditUserModal key={editing.id} person={editing} isSelf={editing.id === currentUserId} run={run} notify={notify} onClose={() => setEditing(null)} />}
  </>;
}
