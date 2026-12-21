import type {
  User, TenantMeta, TenantCreateInput, TenantUpdateInput, Order, OrdersEnvelope,
  Branding, CepResponse, AuthSession, AllOrdersResult,
} from './types';

// Reexportações preservam os imports antigos (ex.: `import {type User} from './api'`).
export type {
  User, TenantMeta, TenantCreateInput, TenantUpdateInput, Item, Order, OrdersEnvelope,
  Branding, CepResponse, AuthSession, AllOrdersResult,
} from './types';
export {
  brl, dateToday, sugerirSlug, formatDate, phoneMask, cepMask, emptyOrder,
  statuses, profiles, movementCats, toCsv,
} from './types';

// Access token e refresh token vivem apenas na sessão da aba (sessionStorage).
// Nunca persistimos refresh token em localStorage.
const TOKEN = 'bg-auth-token';
const REFRESH = 'bg-auth-refresh-token';

export const auth = {
  get: (): string | null => { try { return sessionStorage.getItem(TOKEN); } catch { return null; } },
  getRefresh: (): string | null => { try { return sessionStorage.getItem(REFRESH); } catch { return null; } },
  // API antiga (auth.set(token)) continua válida; o segundo argumento guarda o refresh.
  set: (token: string, refresh?: string) => {
    try {
      sessionStorage.setItem(TOKEN, token);
      if (refresh) sessionStorage.setItem(REFRESH, refresh);
      else sessionStorage.removeItem(REFRESH);
    } catch { /* armazenamento indisponível */ }
  },
  setSession: (session: AuthSession) => auth.set(session.token, session.refresh_token),
  clear: () => {
    try { sessionStorage.removeItem(TOKEN); sessionStorage.removeItem(REFRESH); } catch { /* vazio */ }
  },
};

// Apenas o slug da última oficina é persistido. Nunca senha ou token.
const LAST_TENANT_SLUG = 'bg-last-tenant-slug';
export const lastTenantSlug = {
  get: () => { try { return localStorage.getItem(LAST_TENANT_SLUG) || ''; } catch { return ''; } },
  set: (slug: string) => {
    try { slug ? localStorage.setItem(LAST_TENANT_SLUG, slug) : localStorage.removeItem(LAST_TENANT_SLUG); } catch { /* vazio */ }
  },
  clear: () => { try { localStorage.removeItem(LAST_TENANT_SLUG); } catch { /* vazio */ } },
};

export class ApiError extends Error {
  constructor(public readonly status: number, message: string, public readonly path?: string) {
    super(message);
    this.name = 'ApiError';
  }
}

// Development: Vite faz proxy de /api para localhost:8000.
// Production: VITE_API_BASE_URL é a origem HTTPS pública (sem /api), nunca uma chave.
const apiOrigin = (import.meta.env.VITE_API_BASE_URL || '').trim().replace(/\/+$/, '');
const API_BASE = apiOrigin ? apiOrigin + '/api' : '/api';

// Rotas de autenticação não devem disparar refresh: um 401 ali é credencial inválida.
const NO_REFRESH_PATHS = new Set([
  '/auth/login', '/platform/login', '/auth/refresh', '/auth/recovery/confirm', '/setup',
]);

// Um 401 nessas rotas é credencial inválida, não sessão expirada: a UI deve
// mostrar o erro sem descartar o cache nem o estado do formulário de login.
export const isAuthEntryPath = (path?: string | null): boolean => !!path && NO_REFRESH_PATHS.has(path);

const detailText = (detail: unknown): string => {
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail)) return detail.map(d => typeof d === 'string' ? d
    : (d?.loc?.length ? `${d.loc.join('.')}: ` : '') + (d?.msg || '')).filter(Boolean).join(' | ');
  if (detail && typeof detail === 'object') return JSON.stringify(detail);
  return '';
};

const newIdempotencyKey = () => {
  const uuid = (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function')
    ? crypto.randomUUID()
    : `${Date.now()}-${Math.random().toString(36).slice(2)}-${Math.floor(Math.random() * 1e9)}`;
  return `revix-${uuid}`;
};

let refreshInFlight: Promise<string | null> | null = null;

async function refreshAccessToken(): Promise<string | null> {
  const refresh = auth.getRefresh();
  if (!refresh) return null;
  if (!refreshInFlight) {
    refreshInFlight = (async () => {
      try {
        // Terceiro argumento false: /auth/refresh nunca tenta se renovar.
        const session = await request<AuthSession>('/auth/refresh', {
          method: 'POST', body: JSON.stringify({ refresh_token: refresh }),
        }, false);
        auth.setSession(session);
        if (typeof window !== 'undefined') {
          window.dispatchEvent(new CustomEvent('bg-auth-refreshed', { detail: session }));
        }
        return session.token;
      } catch {
        auth.clear();
        return null;
      }
    })();
    void refreshInFlight.finally(() => { refreshInFlight = null; });
  }
  return refreshInFlight;
}

function buildHeaders(path: string, options: RequestInit, method: string): Record<string, string> {
  const headers: Record<string, string> = {};
  if (options.headers) {
    if (typeof Headers !== 'undefined' && options.headers instanceof Headers) {
      options.headers.forEach((value, key) => { headers[key] = value; });
    } else {
      Object.assign(headers, options.headers as Record<string, string>);
    }
  }
  const hasContentType = Object.keys(headers).some(k => k.toLowerCase() === 'content-type');
  const isForm = typeof FormData !== 'undefined' && options.body instanceof FormData;
  if (options.body && !isForm && !hasContentType) headers['Content-Type'] = 'application/json';
  // O backend aceita Idempotency-Key em POST/PUT de OS, pagamento e work.
  // Geramos uma chave nova por escrita; ela é reutilizada no retry após 401.
  const hasKey = Object.keys(headers).some(k => k.toLowerCase() === 'idempotency-key');
  if (method !== 'GET' && method !== 'HEAD' && !hasKey) headers['Idempotency-Key'] = newIdempotencyKey();
  // Rotas de autenticação (login/refresh/recuperação/setup) nunca devem reenviar
  // um access token antigo: refresh se autentica apenas pelo refresh token.
  const token = auth.get();
  if (token && !NO_REFRESH_PATHS.has(path) && !Object.keys(headers).some(k => k.toLowerCase() === 'authorization')) {
    headers['Authorization'] = 'Bearer ' + token;
  }
  return headers;
}

async function attempt<T>(path: string, options: RequestInit, headers: Record<string, string>): Promise<T> {
  let response: Response;
  if (import.meta.env.PROD && !apiOrigin) throw new ApiError(0, 'VITE_API_BASE_URL não configurada neste build. Defina a URL pública do Railway na Vercel e publique novamente.', path);
  try {
    response = await fetch(API_BASE + path, { ...options, headers });
  } catch {
    throw new ApiError(0, 'Não foi possível conectar à API. Verifique a URL do backend e a configuração CORS.', path);
  }
  const contentType = response.headers.get('content-type') || '';
  if (!contentType.includes('application/json')) {
    throw new ApiError(response.status, 'A API retornou uma resposta inesperada. Confira VITE_API_BASE_URL na Vercel (URL pública da Railway) e publique novamente.', path);
  }
  const body = await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail = detailText(body?.detail);
    const message = response.status === 401
      ? (isAuthEntryPath(path) ? (detail || 'Usuário, senha ou código da oficina incorretos.') : 'Sua sessão expirou. Entre novamente para continuar.')
      : response.status === 403
        ? `Acesso negado. Verifique as permissões da sua conta ou troque a senha provisória. ${detail}`
        : detail || `Erro na solicitação (${response.status}).`;
    throw new ApiError(response.status, message.trim(), path);
  }
  return body as T;
}

// Qualquer 401 de rota autenticada que o refresh não resolva derruba a sessão na UI,
// mesmo quando o componente que chamou captura o erro por conta própria.
function notifySessionExpired() {
  auth.clear();
  if (typeof window !== 'undefined') window.dispatchEvent(new Event('bg-session-expired'));
}

async function request<T>(path: string, options: RequestInit = {}, allowRefresh = true): Promise<T> {
  const method = (options.method || 'GET').toUpperCase();
  const headers = buildHeaders(path, options, method);
  try {
    return await attempt<T>(path, options, headers);
  } catch (error) {
    if (!(error instanceof ApiError) || error.status !== 401 || !allowRefresh || NO_REFRESH_PATHS.has(path)) throw error;
    const fresh = await refreshAccessToken();
    if (!fresh) { notifySessionExpired(); throw error; }
    headers['Authorization'] = 'Bearer ' + fresh;
    try {
      return await attempt<T>(path, options, headers); // retry único
    } catch (retryError) {
      if (retryError instanceof ApiError && retryError.status === 401) notifySessionExpired();
      throw retryError;
    }
  }
}

// GET autenticado de um binário (ex.: foto). Reusa token, apiOrigin e o refresh único em 401.
export async function apiBlob(path: string): Promise<Blob> {
  if (import.meta.env.PROD && !apiOrigin) throw new ApiError(0, 'VITE_API_BASE_URL não configurada neste build.', path);
  const run = async (headers: Record<string, string>) => {
    let response: Response;
    try { response = await fetch(API_BASE + path, { method: 'GET', headers }); }
    catch { throw new ApiError(0, 'Não foi possível conectar à API.', path); }
    if (!response.ok) throw new ApiError(response.status, response.status === 404 ? 'Foto não encontrada.' : `Erro ao carregar (${response.status}).`, path);
    return response.blob();
  };
  const headers = buildHeaders(path, {}, 'GET');
  try {
    return await run(headers);
  } catch (error) {
    if (!(error instanceof ApiError) || error.status !== 401) throw error;
    const fresh = await refreshAccessToken();
    if (!fresh) { notifySessionExpired(); throw error; }
    headers['Authorization'] = 'Bearer ' + fresh;
    try { return await run(headers); }
    catch (retryError) {
      if (retryError instanceof ApiError && retryError.status === 401) notifySessionExpired();
      throw retryError;
    }
  }
}

// Identificador de foto "<tenant>/<arquivo>" -> rota autenticada do backend.
export const photoPath = (id: string): string =>
  '/photos/' + id.split('/').filter(Boolean).map(encodeURIComponent).join('/');
export const fetchPhoto = (id: string): Promise<Blob> => apiBlob(photoPath(id));

export async function api<T = any>(path: string, options: RequestInit = {}): Promise<T> {
  return request<T>(path, options);
}

export const post = <T = any>(path: string, data: unknown): Promise<T> =>
  api<T>(path, { method: 'POST', body: JSON.stringify(data) });
export const patch = <T = any>(path: string, data: unknown): Promise<T> =>
  api<T>(path, { method: 'PATCH', body: JSON.stringify(data) });
export const put = <T = any>(path: string, data: unknown): Promise<T> =>
  api<T>(path, { method: 'PUT', body: JSON.stringify(data) });
export const del = <T = any>(path: string): Promise<T> => api<T>(path, { method: 'DELETE' });

// Login/setup sempre carregam o tenant. Nenhuma chamada deve usar o formato antigo.
// O body é aditivo: token + refresh_token + expires_in + user.
export const login = (tenant: string, username: string, password: string) => {
  const slug = tenant.trim().toLowerCase();
  if (!slug) throw new Error('Informe o código da oficina.');
  return post<AuthSession>('/auth/login', { tenant: slug, username: username.trim().toLowerCase(), password });
};
// Login da plataforma não tem tenant: a conta é is_platform e não pertence a uma oficina.
export const platformLogin = (username: string, password: string) =>
  post<AuthSession>('/platform/login', { username: username.trim().toLowerCase(), password });
export const setupTenant = (tenant: { slug: string; nome: string }, admin: { username: string; name: string; password: string; email: string }) => {
  const slug = tenant.slug.trim().toLowerCase();
  if (!slug) throw new Error('Informe o código da oficina.');
  return post<{ ok: boolean }>('/setup', {
    tenant: { slug, nome: tenant.nome.trim() },
    admin: { username: admin.username.trim().toLowerCase(), name: admin.name.trim(), password: admin.password, email: admin.email.trim() },
  });
};
export const confirmRecovery = (tenant: string, username: string, code: string, new_password: string) =>
  post<{ ok: boolean }>('/auth/recovery/confirm', { tenant: tenant.trim().toLowerCase(), username: username.trim().toLowerCase(), code, new_password });

// Logout escopado à família do refresh desta sessão (backend aceita refresh_token).
// Sem refresh não chamamos a API: um body {} revogaria TODAS as sessões do
// usuário no backend ("logout everywhere"). A limpeza local é feita pelo App.
export const logout = (): Promise<{ ok: boolean } | null> => {
  const refresh = auth.getRefresh();
  if (!refresh) return Promise.resolve(null);
  return post<{ ok: boolean }>('/auth/logout', { refresh_token: refresh });
};

// Plataforma: somente metadados de tenants; exige is_platform no token.
export const listarTenants = () => api<TenantMeta[]>('/platform/tenants');
export const criarTenant = (data: TenantCreateInput) => post<TenantMeta>('/platform/tenants', {
  nome: data.nome.trim(),
  ...(data.slug?.trim() ? { slug: data.slug.trim().toLowerCase() } : {}),
  admin: { username: data.admin.username.trim().toLowerCase(), nome: data.admin.nome.trim(), email: data.admin.email.trim(), password: data.admin.password },
});
// Nunca enviar `slug` no PATCH: o backend rejeita até slug=null explícito.
export const atualizarTenant = (id: number, data: TenantUpdateInput) => patch<TenantMeta>(`/platform/tenants/${id}`, data);
export const tenantsApi = { listar: listarTenants, criar: criarTenant, atualizar: atualizarTenant };

// Fase 3: envelope canônico de OS, branding, CEP e upload multipart.
export const ordersApi = {
  list: (params: { limit?: number; offset?: number; q?: string; status?: string } = {}) => {
    const query = new URLSearchParams();
    if (params.limit !== undefined) query.set('limit', String(params.limit));
    if (params.offset !== undefined) query.set('offset', String(params.offset));
    if (params.q) query.set('q', params.q);
    if (params.status) query.set('status', params.status);
    const suffix = query.toString();
    return api<OrdersEnvelope>('/orders' + (suffix ? '?' + suffix : ''));
  },
  // Carrega OS paginando de 200 em 200 (KPIs e seleção financeira).
  // Nunca corta em silêncio: `truncated=true` avisa que o total excedeu `max`.
  listAll: async (options: { max?: number } = {}): Promise<AllOrdersResult> => {
    const teto = Math.max(1, Math.min(options.max ?? 2000, 10000));
    const all: Order[] = [];
    let offset = 0;
    let total = 0;
    let truncated = false;
    while (true) {
      const envelope = await ordersApi.list({ limit: 200, offset, q: '', status: '' });
      total = envelope.total;
      if (!envelope.items.length) break;
      const espaco = teto - all.length;
      if (envelope.items.length > espaco) {
        all.push(...envelope.items.slice(0, espaco));
        truncated = true;
        break;
      }
      all.push(...envelope.items);
      offset += envelope.items.length;
      if (offset >= total) break;
      if (all.length >= teto) { truncated = true; break; }
    }
    return { items: all, total, truncated, limit: all.length };
  },
  removePhoto: (numero: string, id: string) => del<{ numero: string; fotos: string[]; total: number }>(
    `/orders/${encodeURIComponent(numero)}/photos/${encodeURIComponent(id.split('/').pop() || '')}`),
  photos: (numero: string, files: File[]) => {
    const form = new FormData();
    files.forEach(file => form.append('files', file, file.name));
    return api<{ numero: string; fotos: string[]; total: number }>(
      `/orders/${encodeURIComponent(numero)}/photos`, { method: 'POST', body: form });
  },
};

export const getBranding = () => api<Branding>('/tenant/branding');
export const consultarCep = (cep: string) => api<CepResponse>('/cep/' + encodeURIComponent(cep.replace(/\D/g, '')));
