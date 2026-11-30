// Tipos e helpers puros compartilhados entre API, páginas e componentes.
// As rotas da API usam datas ISO (yyyy-MM-dd); a apresentação é sempre pt-BR.

export type User = {
  id: number;
  username: string;
  name: string;
  role: string;
  must_change: boolean;
  permissions?: string[];
  tenant_id: number | null;
  tenant_slug: string | null;
  tenant_nome: string | null;
  is_platform: boolean;
};

export type TenantMeta = { id: number; slug: string; nome: string; ativo: boolean; criado_em: string };
export type TenantCreateInput = { nome: string; slug?: string; admin: { username: string; nome: string; email: string; password: string } };
export type TenantUpdateInput = { nome?: string; ativo?: boolean };

export type Item = { descricao: string; qtd: number; valor_unitario: number; total?: number };
export type Order = {
  id?: number;
  numero?: string;
  versao?: number;
  data?: string;
  status: string;
  cliente_nome: string;
  cliente_tel: string;
  cliente_cep: string;
  cliente_num: string;
  cliente_bairro: string;
  cliente_rua: string;
  cliente_cidade: string;
  cliente_uf: string;
  cliente_documento?: string;
  veic_marca: string;
  veic_modelo: string;
  veic_placa: string;
  veic_cor: string;
  veic_km: string;
  defeito: string;
  diagnostico: string;
  pecas_lista: Item[];
  servicos_lista: Item[];
  fotos: string[];
  valor_pecas?: number;
  valor_servicos?: number;
  total?: number;
  subtotal?: number;
  desconto_tipo?: 'valor' | 'percentual';
  desconto_valor?: number;
  desconto_aplicado?: number;
  responsavel_id?: number | null;
};

// Contrato Fase 3: GET /api/tenant/branding (sem dados fiscais).
export type Branding = { nome: string; telefone: string; endereco: string; logo: string; slug?: string };

// GET /api/orders devolve SEMPRE este envelope (padrão 50, máximo 200).
export type OrdersEnvelope = { items: Order[]; total: number; limit: number; offset: number };

// Resultado da leitura completa usada por KPIs/financeiro: nunca trunca em silêncio.
export type AllOrdersResult = { items: Order[]; total: number; truncated: boolean; limit: number };

// GET /api/cep/{cep} devolve este contrato estável.
export type CepResponse = {
  cep: string;
  logradouro: string;
  complemento: string;
  bairro: string;
  localidade: string;
  uf: string;
  ibge: string;
};

// Login de oficina/plataforma e /auth/refresh devolvem o mesmo par rotacionável.
export type AuthSession = { token: string; refresh_token: string; expires_in: number; user: User };

export type LoginFormState = {
  tenant: string;
  tenantNome: string;
  username: string;
  password: string;
  name: string;
  email: string;
};

export const emptyOrder: Order = {
  status: 'ORÇAMENTO',
  desconto_tipo: 'valor',
  desconto_valor: 0,
  cliente_nome: '', cliente_tel: '', cliente_cep: '', cliente_num: '', cliente_bairro: '',
  cliente_rua: '', cliente_cidade: '', cliente_uf: '', cliente_documento: '',
  veic_marca: '', veic_modelo: '', veic_placa: '', veic_cor: '', veic_km: '',
  defeito: '', diagnostico: '', pecas_lista: [], servicos_lista: [], fotos: [],
};

export const statuses = ['ORÇAMENTO', 'APROVADO', 'EM EXECUÇÃO', 'AGUARDANDO PEÇA', 'PRONTO', 'FINALIZADA'];
export const profiles = ['administrador', 'gerente', 'atendimento', 'mecanico', 'financeiro'];
export const movementCats: Record<string, string[]> = {
  'ENTRADA': ['Serviço Avulso', 'Venda de Peça Balcão', 'Rendimento / Aporte', 'Outras Entradas'],
  'SAÍDA': ['Peças / Insumos', 'Ferramentas / Equipamentos', 'Impostos/Tributos', 'Água / Luz / Internet', 'Aluguel', 'Salários / Comissões', 'Outros Custos'],
};

export const brl = (amount: number = 0) => new Intl.NumberFormat('pt-BR', { style: 'currency', currency: 'BRL' }).format(amount);

// Entradas de formulário em ISO, como o banco e a API esperam (migração 003).
export const dateToday = () => {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
};

// Exibição: converte ISO (yyyy-MM-dd, com ou sem hora) para dd/mm/aaaa.
// Valores já formatados e textos livres passam intactos.
export const formatDate = (value?: string | null): string => {
  if (value === null || value === undefined) return '';
  const text = String(value).trim();
  const iso = /^(\d{4})-(\d{2})-(\d{2})/.exec(text);
  return iso ? `${iso[3]}/${iso[2]}/${iso[1]}` : text;
};

export const sugerirSlug = (nome: string) => nome.normalize('NFD').replace(/[\u0300-\u036f]/g, '')
  .replace(/[^a-zA-Z0-9]+/g, '-').replace(/^-+|-+$/g, '').toLowerCase().slice(0, 31).replace(/-+$/, '');

export const phoneMask = (v: string) => {
  const d = v.replace(/\D/g, '').slice(0, 11);
  return d.length > 7 ? `(${d.slice(0, 2)}) ${d.slice(2, 7)}-${d.slice(7)}`
    : d.length > 2 ? `(${d.slice(0, 2)}) ${d.slice(2)}` : d.length ? '(' + d : d;
};

export const cepMask = (v: string) => {
  const d = v.replace(/\D/g, '').slice(0, 8);
  return d.length > 5 ? d.slice(0, 5) + '-' + d.slice(5) : d;
};

export const toCsv = (rows: Record<string, unknown>[], filename: string) => {
  if (!rows.length) return;
  const keys = Object.keys(rows[0]);
  const content = [keys, ...rows.map(r => keys.map(k => String(r[k] ?? '')))]
    .map(line => line.map(s => '"' + s.replace(/"/g, '""') + '"').join(';')).join('\n');
  const blob = new Blob(['\ufeff' + content], { type: 'text/csv;charset=utf-8' });
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = filename;
  a.click();
  URL.revokeObjectURL(a.href);
};
