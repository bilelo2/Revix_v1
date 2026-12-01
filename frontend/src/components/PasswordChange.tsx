import React from 'react';
import { Lock } from 'lucide-react';
import type { Branding, User } from '../types';

export default function PasswordChange({ user, branding, passwords, setPasswords, error, onSubmit, onLogout }: {
  user: User;
  branding?: Branding | null;
  passwords: { old_password: string; new_password: string };
  setPasswords: (value: { old_password: string; new_password: string }) => void;
  error: string;
  onSubmit: (event: React.FormEvent) => void;
  onLogout: () => void;
}) {
  return <div className="login-layout">
    <div className="login-brand"><img className="revix-brand-logo" src="/revix-logo.svg" alt="Revix" /><span className="revix-brand-tagline">ERP PARA OFICINAS</span>{branding?.nome && <h1 className="workshop-name">{branding.nome}</h1>}<p>Proteção da sua conta</p></div>
    <form className="login-card" onSubmit={onSubmit}>
      <Lock />
      <h2>Troque sua senha provisória</h2>
      <label>Senha atual<input required type="password" autoComplete="current-password"
        onChange={e => setPasswords({ ...passwords, old_password: e.target.value })} /></label>
      <label>Nova senha (mínimo de 4 caracteres)<input required minLength={4} maxLength={256} type="password" autoComplete="new-password"
        onChange={e => setPasswords({ ...passwords, new_password: e.target.value })} /></label>
      {error && <div className="alert">{error}</div>}
      <button className="btn primary full">Atualizar senha</button>
      <button type="button" className="btn full" onClick={onLogout}>Sair</button>
      <small>Usuário: {user.username}</small>
    </form>
  </div>;
}
