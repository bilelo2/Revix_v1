import React from 'react';
import { ChevronRight } from 'lucide-react';
import PasswordField from '../components/PasswordField';
import { sugerirSlug, type Branding, type LoginFormState } from '../types';

export type LoginFlags = {
  needsSetup: boolean;
  platformMode: boolean;
  recovery: boolean;
  slugEdited: boolean;
};

type Props = {
  state: LoginFormState;
  setState: (value: LoginFormState) => void;
  flags: LoginFlags;
  setFlags: (value: LoginFlags) => void;
  recoveryCode: string;
  setRecoveryCode: (value: string) => void;
  recoveryPassword: string;
  setRecoveryPassword: (value: string) => void;
  recoveryMessage: string;
  error: string;
  branding?: Branding | null;
  onSubmit: (event: React.FormEvent) => void;
  onRecovery: () => Promise<void>;
};

export default function Login({ state, setState, flags, setFlags, recoveryCode, setRecoveryCode, recoveryPassword,
  setRecoveryPassword, recoveryMessage, error, branding, onSubmit, onRecovery }: Props) {
  const { needsSetup, platformMode, recovery, slugEdited } = flags;
  const changeFlags = (patch: Partial<LoginFlags>) => setFlags({ ...flags, ...patch });
  const title = needsSetup ? 'Configurar administrador' : platformMode ? 'Acesso da plataforma' : 'Bem-vindo de volta';
  const description = needsSetup ? 'Crie a primeira conta de administrador e da oficina.'
    : platformMode ? 'Entre com a conta de administrador da plataforma para gerenciar as oficinas.'
      : 'Entre para acessar o painel da oficina.';

  return <div className="login-layout">
    <div className="login-brand">
      <img className="login-logo" src="/logo-revix.png" alt="Revix — ERP para oficinas" />
      <p>Gestão de oficina de um jeito mais inteligente.</p>
      <div className="login-feature">Ordens de serviço • Operação • Financeiro</div>
    </div>
    <form className="login-card" onSubmit={onSubmit}>
      <div className="eyebrow">ACESSO SEGURO</div>
      <h2>{title}</h2>
      <p>{description}</p>

      {platformMode && !needsSetup && <p className="muted">Não informe o código da oficina neste acesso.</p>}

      {(!platformMode || needsSetup) && <label>Código da oficina
        <input required value={state.tenant} onChange={e => {
          changeFlags({ slugEdited: true });
          setState({ ...state, tenant: e.target.value.toLowerCase().replace(/[^a-z0-9-]/g, '').slice(0, 31) });
        }} placeholder="ex.: minhaoficina" />
        {!needsSetup && <small className="muted">O código foi informado no cadastro da oficina. Depois de entrar, ele aparece no menu.</small>}
      </label>}
      {needsSetup && <>
        <label>Nome da oficina<input required value={state.tenantNome} onChange={e => {
          const value = e.target.value;
          setState({ ...state, tenantNome: value, tenant: slugEdited ? state.tenant : sugerirSlug(value) });
        }} placeholder="Ex.: Oficina Centro" /></label>
        <label>E-mail para recuperação<input type="email" value={state.email} onChange={e => setState({ ...state, email: e.target.value })} /></label>
        <label>Nome completo<input required value={state.name} onChange={e => setState({ ...state, name: e.target.value })} /></label>
      </>}

      <label>{platformMode ? 'Usuário da plataforma' : 'Usuário'}
        <input required autoComplete="username" value={state.username} onChange={e => setState({ ...state, username: e.target.value })} />
      </label>
      <PasswordField label={platformMode ? 'Senha da plataforma' : 'Senha'} required minLength={needsSetup ? 4 : undefined} maxLength={256}
        autoComplete={needsSetup ? 'new-password' : 'current-password'} value={state.password}
        onChange={password => setState({ ...state, password })} />
      {!needsSetup && !platformMode && <button type="button" className="link-button" aria-expanded={recovery} onClick={() => {
        changeFlags({ recovery: !recovery });
      }}>Esqueci minha senha</button>}
      {recovery && !needsSetup && !platformMode && <div className="recovery-section">
        <h3>Recuperação por chave</h3>
        <p>Solicite ao administrador uma chave de uso único e informe seu usuário.</p>
        <label>Chave de recuperação<input autoComplete="off" placeholder="XXXXXX-XXXXXX-XXXXXX-XXXXXX" maxLength={27}
          value={recoveryCode} onChange={e => setRecoveryCode(e.target.value.toUpperCase().replace(/[^0-9A-F-]/g, '').slice(0, 27))} /></label>
        <PasswordField label="Nova senha" minLength={4} maxLength={256} value={recoveryPassword}
          onChange={setRecoveryPassword} autoComplete="new-password" />
        <button type="button" className="btn primary full" onClick={() => void onRecovery()}>Redefinir senha</button>
      </div>}
      {recoveryMessage && <div className="notice" role="status">{recoveryMessage}</div>}
      {error && <div className="alert" role="alert">{error}</div>}
      <button className="btn primary full" type="submit">
        {needsSetup ? 'Criar administrador' : platformMode ? 'Entrar na plataforma' : 'Entrar'} <ChevronRight size={17} />
      </button>
      {!needsSetup && <div className="login-alt"><span>{platformMode ? 'Acesso da oficina?' : 'Sou da equipe Revix:'}</span>
        <button type="button" className="link-button" onClick={() => changeFlags({ platformMode: !platformMode, recovery: false })}>
          {platformMode ? 'Voltar ao acesso da oficina' : 'Acesso da plataforma'}</button></div>}
      <small>Sessão autenticada no servidor com controle de permissões.</small>
    </form>
  </div>;
}
