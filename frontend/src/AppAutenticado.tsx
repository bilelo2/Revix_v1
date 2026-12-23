import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  api, post, put, del, auth, lastTenantSlug, login as loginTenant, platformLogin, setupTenant,
  confirmRecovery, logout as logoutApi, getBranding, ordersApi, ApiError, isAuthEntryPath, emptyOrder, dateToday,
  type AuthSession, type Branding, type Order, type User,
} from './api';
import type { LoginFormState } from './types';
import Login, { type LoginFlags } from './pages/Login';
import PasswordChange from './components/PasswordChange';
import OrderModal, { type SaveResult } from './components/OrderModal';
import { loadOrderDraft, pageFromHash, resolvePage, errMsg } from './ux';
import Shell from './components/Shell';
import Dashboard from './pages/Dashboard';
import Orders from './pages/Orders';
import Finance from './pages/Finance';
import UsersPage from './pages/Users';
import Checklist from './pages/Checklist';
import Estoque from './pages/Estoque';
import Audit from './pages/Audit';
import PlatformTenants from './pages/PlatformTenants';
import { PlatformAdmins, PlatformAssinaturas, PlatformDetalhe } from './pages/PlatformPainel';
import Suporte from './pages/Suporte';

// Aplicação autenticada: carregada apenas fora de /v/ (ver App.tsx).
const blankEntry = () => ({ tipo: 'SAÍDA', categoria: 'Peças / Insumos', descricao: '', valor: 0, data: dateToday() });
const blankPayment = () => ({ numero_os: '', valor: 0, metodo: 'PIX', data: dateToday() });

export default function AppAutenticado() {
  const [tokenUser, setTokenUser] = useState<User | null>(null);
  const [detalheId, setDetalheId] = useState<number | null>(null);
  const [assinatura, setAssinatura] = useState<{ situacao: string; dias_para_vencer?: number; bloquear_atraso?: boolean } | null>(null);
  const [needsSetup, setNeedsSetup] = useState(false), [loading, setLoading] = useState(true);
  const [page, setPage] = useState(() => pageFromHash(window.location.hash) || 'dashboard'), [error, setError] = useState(''), [toast, setToast] = useState(''), [menu, setMenu] = useState(false);
  const [orders, setOrders] = useState<Order[]>([]), [allOrders, setAllOrders] = useState<Order[]>([]);
  const [allOrdersTotal, setAllOrdersTotal] = useState(0), [ordersTruncated, setOrdersTruncated] = useState(false);
  const [ordersTotal, setOrdersTotal] = useState(0), [ordersLimit, setOrdersLimit] = useState(50), [ordersOffset, setOrdersOffset] = useState(0);
  const [queryInput, setQueryInput] = useState(''), [query, setQuery] = useState(''), [filter, setFilter] = useState('TODAS');
  const [ordersTick, setOrdersTick] = useState(0), [ordersLoading, setOrdersLoading] = useState(false);
  const [entries, setEntries] = useState<any[]>([]), [payments, setPayments] = useState<any[]>([]);
  const [summary, setSummary] = useState<Record<string, number>>({}), [people, setPeople] = useState<any[]>([]), [events, setEvents] = useState<any[]>([]);
  const [editing, setEditing] = useState<Order | null>(null), [showOrder, setShowOrder] = useState(false);
  const [branding, setBranding] = useState<Branding | null>(null);
  const [loginForm, setLoginForm] = useState<LoginFormState>({
    tenant: lastTenantSlug.get(), tenantNome: '', username: '', password: '', name: '', email: '',
  });
  const [loginFlags, setLoginFlags] = useState<LoginFlags>({ needsSetup: false, platformMode: false, recovery: false, slugEdited: false });
  const [recoveryCode, setRecoveryCode] = useState(''), [recoveryPassword, setRecoveryPassword] = useState(''), [recoveryMessage, setRecoveryMessage] = useState('');
  const [passwords, setPasswords] = useState({ old_password: '', new_password: '' });
  const [newEntry, setNewEntry] = useState(blankEntry), [newPayment, setNewPayment] = useState(blankPayment);
  const activeSlugRef = useRef<string | null>(null);
  const userRef = useRef<User | null>(null);
  userRef.current = tokenUser;
  const generationRef = useRef(0); // invalida respostas em voo da oficina anterior
  const permissions = useMemo(() => new Set(tokenUser?.permissions || []), [tokenUser]);
  const can = (permission: string) => permissions.has(permission);
  useEffect(() => {
    if (!tokenUser || tokenUser.is_platform || tokenUser.must_change) { setAssinatura(null); return; }
    api<typeof assinatura>('/assinatura').then(setAssinatura).catch(() => setAssinatura(null));
  }, [tokenUser?.id, tokenUser?.tenant_slug]);
  const notify = (message: string) => { setToast(message); window.setTimeout(() => setToast(''), 3500); };
  const isCurrent = (generation: number, slug: string | null) => generationRef.current === generation && activeSlugRef.current === slug;
  // Limpa TODO o estado em cache da oficina: token, dados carregados, filtros,
  // formulários, navegação e mensagens. Nada sobrevive à troca de oficina.
  const clearTenantCache = (clearToken = true) => {
    generationRef.current += 1;
    if (clearToken) auth.clear();
    setTokenUser(null); setBranding(null);
    setOrders([]); setAllOrders([]); setAllOrdersTotal(0); setOrdersTruncated(false);
    setOrdersTotal(0); setOrdersLimit(50); setOrdersOffset(0);
    setEntries([]); setPayments([]); setSummary({}); setPeople([]); setEvents([]);
    setQueryInput(''); setQuery(''); setFilter('TODAS'); setEditing(null); setShowOrder(false);
    setNewEntry(blankEntry()); setNewPayment(blankPayment());
    setPage('dashboard'); setMenu(false); setToast('');
    setLoginFlags({ needsSetup: false, platformMode: false, recovery: false, slugEdited: false });
    setRecoveryCode(''); setRecoveryPassword(''); setRecoveryMessage('');
    setPasswords({ old_password: '', new_password: '' });
    setLoginForm(old => ({ tenant: old.tenant, tenantNome: '', username: '', password: '', name: '', email: '' }));
  };
  // Erro de credencial (login, plataforma, recuperação, setup): apenas mostra a
  // mensagem. Não pode apagar token, modo plataforma, painel de recuperação ou o
  // que o usuário digitou.
  const handleAuthError = (e: unknown) => { setError(errMsg(e)); };
  const handleError = (e: unknown) => {
    setError(errMsg(e));
    // Somente 401 de endpoint autenticado invalida a sessão. 401 de login ou
    // recuperação é credencial errada e já é tratado por handleAuthError.
    if (e instanceof ApiError && e.status === 401 && !isAuthEntryPath(e.path)) {
      auth.clear(); clearTenantCache(false); activeSlugRef.current = null; setTokenUser(null);
    }
  };
  const loadBranding = async () => {
    const slug = activeSlugRef.current;
    try {
      const data = await getBranding();
      if (slug && activeSlugRef.current === slug) setBranding(data);
    } catch { /* mantém o fallback visual */ }
  };
  // Dados de domínio (exceto a página de OS, que tem paginação própria).
  const load = async (u: User) => {
    if (u.is_platform) return;
    const generation = generationRef.current, slug = activeSlugRef.current;
    const current = () => isCurrent(generation, slug);
    const has = (permission: string) => new Set(u.permissions || []).has(permission);
    const req = [
      has('os.read') ? ordersApi.listAll().then(result => {
        if (current()) {
          setAllOrders(result.items); setAllOrdersTotal(result.total); setOrdersTruncated(result.truncated);
        }
      }) : Promise.resolve(),
      has('finance.read') ? Promise.all([
        api<{ summary: Record<string, number> }>('/finance/summary').then(v => { if (current()) setSummary(v.summary); }),
        api<any[]>('/finance/entries').then(rows => { if (current()) setEntries(Array.isArray(rows) ? rows : []); }),
        api<any[]>('/finance/payments').then(rows => { if (current()) setPayments(Array.isArray(rows) ? rows : []); }),
      ]) : Promise.resolve(),
      u.role === 'administrador' ? api<any[]>('/users').then(rows => { if (current()) setPeople(Array.isArray(rows) ? rows : []); }) : Promise.resolve(),
      has('backup') ? api<any[]>('/audit/events').then(rows => { if (current()) setEvents(Array.isArray(rows) ? rows : []); }) : Promise.resolve(),
    ];
    await Promise.all(req);
  };
  const refresh = async (u = tokenUser) => {
    if (!u) return;
    setError('');
    setOrdersTick(t => t + 1);
    try { await load(u); } catch (e) { handleError(e); }
  };
  // Identidade visível também no título da aba quando o branding está disponível.
  const displayName = branding?.nome || tokenUser?.tenant_nome || 'Revix';
  useEffect(() => { document.title = `${displayName} | Gestão de Oficina`; }, [displayName]);
  // Busca com debounce; troca de filtro/página volta ao início da listagem.
  useEffect(() => {
    const timer = window.setTimeout(() => { setQuery(queryInput); setOrdersOffset(0); }, 300);
    return () => window.clearTimeout(timer);
  }, [queryInput]);
  useEffect(() => {
    const u = tokenUser;
    if (!u || u.is_platform || u.must_change || !new Set(u.permissions || []).has('os.read')) return;
    const generation = generationRef.current, slug = activeSlugRef.current;
    const current = () => isCurrent(generation, slug);
    setOrdersLoading(true);
    ordersApi.list({ limit: ordersLimit, offset: ordersOffset, q: query, status: filter === 'TODAS' ? '' : filter })
      .then(env => {
        if (!current()) return;
        setOrders(env.items); setOrdersTotal(env.total); setOrdersLimit(env.limit); setOrdersOffset(env.offset);
      })
      .catch(e => { if (current()) handleError(e); })
      .finally(() => { if (current()) setOrdersLoading(false); });
  }, [tokenUser, ordersLimit, ordersOffset, query, filter, ordersTick]);
  // Sessão expirada detectada em qualquer componente: volta ao login com aviso amigável.
  useEffect(() => {
    const onExpired = () => {
      if (!userRef.current) return;
      auth.clear(); clearTenantCache(false); activeSlugRef.current = null;
      setError('Sua sessão expirou. Entre novamente para continuar.');
    };
    window.addEventListener('bg-session-expired', onExpired);
    return () => window.removeEventListener('bg-session-expired', onExpired);
  }, []);
  // Navegação por hash: F5, voltar/avançar e links mantêm a tela.
  useEffect(() => {
    const onHash = () => { const u = userRef.current; if (u) setPage(old => resolvePage(u, pageFromHash(window.location.hash), old)); };
    window.addEventListener('hashchange', onHash);
    return () => window.removeEventListener('hashchange', onHash);
  }, []);
  // Um refresh automático em 401 troca o par de tokens; mantemos o user em sincronia.
  useEffect(() => {
    const onRefresh = (event: Event) => {
      const session = (event as CustomEvent<AuthSession>).detail;
      if (session?.user && session.user.tenant_slug === activeSlugRef.current) setTokenUser(session.user);
    };
    window.addEventListener('bg-auth-refreshed', onRefresh);
    return () => window.removeEventListener('bg-auth-refreshed', onRefresh);
  }, []);
  useEffect(() => {
    (async () => {
      try {
        const health = await api<{ initialized: boolean }>('/health');
        setNeedsSetup(!health.initialized);
        if (auth.get()) {
          const u = await api<User>('/auth/me');
          const slug = u.tenant_slug || '';
          // Sessão restaurada: o token é atual, mas o slug lembrado pode ser outro.
          if (lastTenantSlug.get() && lastTenantSlug.get() !== slug) clearTenantCache(false);
          activeSlugRef.current = slug;
          if (slug) { lastTenantSlug.set(slug); setLoginForm(old => ({ ...old, tenant: slug })); }
          setTokenUser(u);
          setPage(resolvePage(u, pageFromHash(window.location.hash)));
          if (!u.must_change) {
            if (!u.is_platform) await loadBranding();
            await load(u);
          }
        }
      } catch { auth.clear(); clearTenantCache(false); activeSlugRef.current = null; }
      finally { setLoading(false); }
    })();
  }, []);
  const signIn = async (e: React.FormEvent) => {
    e.preventDefault(); setError(''); setRecoveryMessage('');
    try {
      if (needsSetup) {
        await setupTenant({ slug: loginForm.tenant, nome: loginForm.tenantNome },
          { username: loginForm.username, name: loginForm.name, password: loginForm.password, email: loginForm.email });
        lastTenantSlug.set(loginForm.tenant.trim().toLowerCase()); activeSlugRef.current = null;
        setNeedsSetup(false); setLoginForm(old => ({ ...old, password: '' }));
        notify('Oficina criada. Entre com o administrador criado.');
        return;
      }
      // A plataforma não envia tenant; a oficina sempre envia o slug.
      const result = loginFlags.platformMode
        ? await platformLogin(loginForm.username, loginForm.password)
        : await loginTenant(loginForm.tenant, loginForm.username, loginForm.password);
      const u = result.user;
      const slug = (u.tenant_slug || '').trim().toLowerCase();
      // Toda autenticação — em especial a troca de slug — descarta o cache anterior.
      clearTenantCache();
      activeSlugRef.current = slug;
      auth.setSession(result);
      if (!u.is_platform) {
        lastTenantSlug.set(slug);
        setLoginForm(old => ({ ...old, tenant: slug, password: '' }));
      }
      setTokenUser(u);
      setPage(resolvePage(u, pageFromHash(window.location.hash)));
      if (!u.is_platform) await loadBranding();
      if (!u.must_change) await load(u);
    } catch (e) { handleAuthError(e); }
  };
  const logout = async () => {
    const slug = tokenUser?.tenant_slug;
    try { await logoutApi(); } catch { /* sessão já inválida */ }
    clearTenantCache(); activeSlugRef.current = null; setTokenUser(null); setError('');
    sessionStorage.removeItem('revix:rascunho-os:' + (slug || '_'));
    window.history.replaceState(null, '', window.location.pathname + window.location.search);
  };

  const changePassword = async (e: React.FormEvent) => {
    e.preventDefault(); setError('');
    try {
      await post('/auth/password', passwords);
      clearTenantCache(); activeSlugRef.current = null; setTokenUser(null);
      setLoginForm({ username: tokenUser?.username || '', tenant: tokenUser?.tenant_slug || '', tenantNome: '', password: '', name: '', email: '' });
      setRecoveryMessage('Senha atualizada. Entre novamente com a nova senha.');
    } catch (e) { handleError(e); }
  };

  const recoverPassword = async () => {
    setError('');
    try {
      await confirmRecovery(loginForm.tenant, loginForm.username, recoveryCode, recoveryPassword);
      setLoginFlags(old => ({ ...old, recovery: false }));
      setRecoveryMessage('Senha redefinida. Faça login.');
      setRecoveryPassword(''); setRecoveryCode('');
    } catch (e) { handleAuthError(e); }
  };

  const action = async (fn: () => Promise<unknown>, success = 'Operação realizada') => {
    setError('');
    try { await fn(); notify(success); await refresh(); } catch (e) { handleError(e); }
  };

  // Execução dentro de modal: o erro volta ao modal (não ao banner escondido atrás dele).
  const runInModal = async (fn: () => Promise<unknown>, success: string): Promise<SaveResult> => {
    setError('');
    try { await fn(); notify(success); await refresh(); return { ok: true }; }
    catch (e) {
      if (e instanceof ApiError && e.status === 401 && !isAuthEntryPath(e.path)) { handleError(e); return { ok: false }; }
      return { ok: false, error: errMsg(e) };
    }
  };
  const selectPage = (nextPage: string) => {
    setPage(nextPage); setMenu(false); setError('');
    if (window.location.hash !== '#/' + nextPage) window.location.hash = '#/' + nextPage;
  };
  const openNew = () => {
    setError('');
    const draft = loadOrderDraft(tokenUser?.tenant_slug);
    if (draft) notify('Rascunho da nova OS recuperado.');
    setEditing(draft ? { ...draft } : { ...emptyOrder }); setShowOrder(true);
  };
  // A lista do mecânico vem sem contato e sem itens; a janela da OS espera todos os campos.
  const openOrder = (o: Order) => {
    setError('');
    const order = { ...emptyOrder, ...o };
    // O mecânico não grava "APROVADO": o que a janela mostra precisa ser o que será salvo.
    if (tokenUser?.role === 'mecanico' && order.status === 'APROVADO') order.status = 'EM EXECUÇÃO';
    setEditing(order); setShowOrder(true);
  };

  // Mesmo se /tenant/branding falhar, a identidade da oficina vem do próprio login.
  const activeBranding: Branding | null = branding || (tokenUser?.tenant_nome
    ? { nome: tokenUser.tenant_nome, telefone: '', endereco: '', logo: '/logo.png' }
    : null);

  if (loading) return <div className="loading">Carregando {displayName}…</div>;
  if (!tokenUser) return <Login state={loginForm} setState={setLoginForm} flags={{ ...loginFlags, needsSetup }}
    setFlags={setLoginFlags} recoveryCode={recoveryCode} setRecoveryCode={setRecoveryCode}
    recoveryPassword={recoveryPassword} setRecoveryPassword={setRecoveryPassword}
    recoveryMessage={recoveryMessage} error={error} branding={branding}
    onSubmit={signIn} onRecovery={recoverPassword} />;
  if (tokenUser.must_change) return <PasswordChange user={tokenUser} branding={branding}
    passwords={passwords} setPasswords={setPasswords} error={error} onSubmit={changePassword} onLogout={() => void logout()} />;

  return <>
    <Shell user={tokenUser} branding={activeBranding} page={page} menu={menu} can={can}
      onNavigate={selectPage} onToggleMenu={() => setMenu(!menu)} onRefresh={() => void refresh()}
      onLogout={() => void logout()}>
      {error && <div className="alert err-banner" role="alert">{error}<button aria-label="Fechar aviso" onClick={() => setError('')}>×</button></div>}
      <div className="toast-region" role="status" aria-live="polite">{toast && <div className="notice">✓ {toast}</div>}</div>
      {assinatura && (assinatura.situacao === 'ATRASADA' || assinatura.situacao === 'VENCE_EM_BREVE') &&
        <div className={'faixa-assinatura ' + (assinatura.situacao === 'ATRASADA' ? 'red' : 'orange')} role="status">
          {assinatura.situacao === 'ATRASADA'
            ? `Assinatura em atraso há ${Math.abs(assinatura.dias_para_vencer ?? 0)} dia(s).${assinatura.bloquear_atraso ? ' O acesso poderá ser bloqueado.' : ''} Fale com a plataforma para regularizar.`
            : `Sua assinatura vence em ${assinatura.dias_para_vencer} dia(s).`}</div>}
      {page === 'dashboard' && <Dashboard payments={payments} orders={allOrders} total={allOrdersTotal} truncated={ordersTruncated} summary={summary} can={can}
        onNew={openNew}
        onOpen={openOrder} />}
      {page === 'orders' && can('os.read') && <Orders orders={orders} total={ordersTotal} limit={ordersLimit} offset={ordersOffset}
        query={queryInput} onQuery={setQueryInput} filter={filter}
        onFilter={value => { setFilter(value); setOrdersOffset(0); }}
        loading={ordersLoading || queryInput !== query} onLimit={setOrdersLimit} onOffset={setOrdersOffset} can={can}
        onNew={openNew}
        onOpen={openOrder}
        onDelete={numero => void action(() => del('/orders/' + numero), 'OS excluída')} />}
      {page === 'checklist' && can('os.read') && <Checklist can={can} role={tokenUser.role} userName={tokenUser.name} branding={activeBranding} notify={notify} />}
      {page === 'estoque' && can('estoque.read') && <Estoque can={can} notify={notify} />}
      {page === 'finance' && can('finance.read') && <Finance isAdmin={tokenUser.role === 'administrador'} summary={summary} entries={entries} payments={payments}
        orders={allOrders} total={allOrdersTotal} truncated={ordersTruncated} can={can} newEntry={newEntry} setNewEntry={setNewEntry}
        newPayment={newPayment} setNewPayment={setNewPayment} action={action} />}
      {page === 'users' && tokenUser.role === 'administrador' && <UsersPage people={people} currentUserId={tokenUser.id} run={runInModal} notify={notify} />}
      {page === 'audit' && can('backup') && <Audit events={events} />}
      {page === 'tenants' && tokenUser.is_platform && <>
        {detalheId != null && <PlatformDetalhe key={detalheId} id={detalheId} onClose={() => setDetalheId(null)} notify={notify} />}
        <PlatformTenants isPlatform={!!tokenUser.is_platform} onDetalhe={setDetalheId} onError={handleError} onNotify={notify} /></>}
      {page === 'assinaturas' && tokenUser.is_platform && <PlatformAssinaturas notify={notify} onAbrirOficina={id => { setDetalheId(id); selectPage('tenants'); }} />}
      {page === 'admins' && tokenUser.is_platform && <PlatformAdmins notify={notify} />}
      {page === 'suporte' && (tokenUser.is_platform || ['administrador', 'gerente'].includes(tokenUser.role)) &&
        <Suporte modo={tokenUser.is_platform ? 'plataforma' : 'oficina'} notify={notify} />}
    </Shell>
    {showOrder && editing && <OrderModal key={editing.numero || 'new'} order={editing} can={can} branding={activeBranding}
      tenantSlug={tokenUser.tenant_slug}
      onClose={() => { setShowOrder(false); setError(''); }}
      onSave={data => runInModal(async () => {
        if (data.numero) await put('/orders/' + data.numero, data);
        else await post('/orders', data);
      }, 'OS salva')}
      onWork={data => runInModal(() => put('/orders/' + editing.numero + '/work', data), 'Trabalho atualizado')}
      onAssign={data => runInModal(() => put('/orders/' + editing.numero + '/assign', data), 'OS atribuída')}
      onReceive={numero => {
        setNewPayment({ ...blankPayment(), numero_os: numero, valor: 0 });
        setShowOrder(false); selectPage('finance');
      }}
      onNotify={notify} />}
  </>;
}
