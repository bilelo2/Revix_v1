// Helpers puros de usabilidade (sem React): máscara de placa, perfis, mês,
// saldo de OS, rascunho da nova OS e navegação por hash.
import type { Order, User } from './types';

// ---- Placa ---------------------------------------------------------------
// Maiúsculas, sem traço/espaços, no máximo 7 caracteres (ABC1D23 ou ABC1234).
export const plateMask = (value: string): string =>
  String(value || '').toUpperCase().replace(/[^A-Z0-9]/g, '').slice(0, 7);

// ---- Perfis --------------------------------------------------------------
// Os valores enviados ao backend continuam sendo os de `profiles` (types.ts).
const ROLE_LABELS: Record<string, string> = {
  administrador: 'Administrador',
  gerente: 'Gerente',
  atendimento: 'Atendimento',
  mecanico: 'Mecânico',
  financeiro: 'Financeiro',
};
export const roleLabel = (role: string): string => ROLE_LABELS[role] || role;

// ---- Mês / financeiro ----------------------------------------------------
export const currentMonth = (now = new Date()): string =>
  `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}`;

export const shiftMonth = (key: string, delta: number): string => {
  const [y, m] = key.split('-').map(Number);
  const d = new Date(y, (m || 1) - 1 + delta, 1);
  return currentMonth(d);
};

export const monthLabel = (key: string): string => {
  const [y, m] = key.split('-').map(Number);
  return new Intl.DateTimeFormat('pt-BR', { month: 'long', year: 'numeric' }).format(new Date(y, (m || 1) - 1, 1));
};

export const inMonth = (date: unknown, key: string): boolean => String(date ?? '').startsWith(key);

const round2 = (n: number) => Math.round(n * 100) / 100;

type Row = { data?: string; valor?: number; tipo?: string };
export type MonthTotals = { recebido: number; entradas: number; saidas: number; saldo: number; osCriadas: number };

export const monthlyTotals = (payments: Row[], entries: Row[], orders: { data?: string }[], key: string): MonthTotals => {
  const recebido = round2(payments.filter(p => inMonth(p.data, key)).reduce((s, p) => s + Number(p.valor || 0), 0));
  const mine = entries.filter(e => inMonth(e.data, key));
  const entradas = round2(mine.filter(e => e.tipo === 'ENTRADA').reduce((s, e) => s + Number(e.valor || 0), 0));
  const saidas = round2(mine.filter(e => e.tipo !== 'ENTRADA').reduce((s, e) => s + Number(e.valor || 0), 0));
  return {
    recebido, entradas, saidas, saldo: round2(recebido + entradas - saidas),
    osCriadas: orders.filter(o => inMonth(o.data, key)).length,
  };
};

// Saldo de uma OS = total - recebimentos já registrados (nunca negativo).
export const orderBalance = (order: { numero?: string; total?: number } | undefined,
  payments: { numero_os?: string | number; valor?: number }[]): number => {
  if (!order) return 0;
  const paid = payments.filter(p => String(p.numero_os) === String(order.numero))
    .reduce((s, p) => s + Number(p.valor || 0), 0);
  return Math.max(0, round2(Number(order.total || 0) - paid));
};

// ---- Validação e rascunho da nova OS --------------------------------------
export const validateOrder = (order: Pick<Order, 'cliente_nome'>): Record<string, string> => {
  const errors: Record<string, string> = {};
  if (!String(order.cliente_nome || '').trim()) errors.cliente_nome = 'Informe o nome do cliente.';
  return errors;
};

const draftKey = (slug?: string | null) => `revix:rascunho-os:${slug || '_'}`;

const hasContent = (o: Order) => !!(String(o.cliente_nome || '').trim() || String(o.cliente_tel || '').trim()
  || String(o.veic_placa || '').trim() || String(o.defeito || '').trim() || String(o.veic_marca || '').trim()
  || (o.pecas_lista || []).length || (o.servicos_lista || []).length);

export const saveOrderDraft = (slug: string | null | undefined, order: Order) => {
  try {
    if (hasContent(order)) sessionStorage.setItem(draftKey(slug), JSON.stringify(order));
    else sessionStorage.removeItem(draftKey(slug));
  } catch { /* armazenamento indisponível */ }
};

export const loadOrderDraft = (slug: string | null | undefined): Order | null => {
  try {
    const raw = sessionStorage.getItem(draftKey(slug));
    if (!raw) return null;
    const order = JSON.parse(raw) as Order;
    return order && typeof order === 'object' && !order.numero ? order : null;
  } catch { return null; }
};

export const clearOrderDraft = (slug: string | null | undefined) => {
  try { sessionStorage.removeItem(draftKey(slug)); } catch { /* ignora */ }
};

// ---- Navegação por hash (#/orders) ----------------------------------------
const PAGES = ['dashboard', 'orders', 'checklist', 'estoque', 'finance', 'users', 'audit', 'tenants', 'admins', 'assinaturas', 'suporte'];

export const pageFromHash = (hash: string): string | null => {
  const m = /^#\/?([a-z]+)$/.exec(hash || '');
  return m && PAGES.includes(m[1]) ? m[1] : null;
};

export const pageAllowed = (user: User, page: string): boolean => {
  const perms = new Set(user.permissions || []);
  if (page === 'tenants' || page === 'admins' || page === 'assinaturas') return !!user.is_platform;
  if (page === 'suporte') return !!user.is_platform || user.role === 'administrador' || user.role === 'gerente';
  if (user.is_platform) return false;
  if (page === 'dashboard' || page === 'orders' || page === 'checklist') return perms.has('os.read');
  if (page === 'estoque') return perms.has('estoque.read');
  if (page === 'finance') return perms.has('finance.read');
  if (page === 'users') return user.role === 'administrador';
  if (page === 'audit') return perms.has('backup');
  return false;
};

export const resolvePage = (user: User, wanted: string | null, fallback?: string): string => {
  if (wanted && pageAllowed(user, wanted)) return wanted;
  return fallback && pageAllowed(user, fallback) ? fallback : user.is_platform ? 'tenants' : 'dashboard';
};

// Texto de erro para a UI, sem o prefixo técnico "ApiError:".
export const errMsg = (e: unknown): string =>
  (e instanceof Error ? e.message : String(e)).replace(/^\w*Error:\s*/, '');

// ---- Auditoria -------------------------------------------------------------
// Data em UTC/ISO (com ou sem fuso) -> dd/mm/aaaa HH:mm no fuso local.
export const formatDateTime = (value?: string | null): string => {
  if (!value) return '—';
  const text = String(value).trim();
  const hasZone = /(Z|[+-]\d{2}:?\d{2})$/.test(text);
  const d = new Date(/^\d{4}-\d{2}-\d{2}[ T]\d/.test(text) && !hasZone ? text.replace(' ', 'T') + 'Z' : text);
  if (isNaN(d.getTime())) return text;
  const p = (n: number) => String(n).padStart(2, '0');
  return `${p(d.getDate())}/${p(d.getMonth() + 1)}/${d.getFullYear()} ${p(d.getHours())}:${p(d.getMinutes())}`;
};
