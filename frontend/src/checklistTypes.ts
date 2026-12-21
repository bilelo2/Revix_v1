export type Estado = '' | 'C' | 'A' | 'R' | 'NA' | 'NV';
export const ESTADOS: { id: Exclude<Estado, ''>; nome: string }[] = [
  { id: 'C', nome: 'Conforme' }, { id: 'A', nome: 'Atenção' }, { id: 'R', nome: 'Reparo prioritário' },
  { id: 'NA', nome: 'Não aplicável' }, { id: 'NV', nome: 'Não verificado' },
];
export const estadoNome = (e: string) => ESTADOS.find(x => x.id === e)?.nome || '';

export type Item = { estado: Estado; obs: string; local: string };
export type Extra = Item & { secao: string; nome: string };
export type FotoChk = { ident: string; tipo: 'entrada' | 'problema'; legenda: string; item: number | null };
export type Dtc = { codigo: string; modulo: string; descricao: string; acao: string };
export type Plano = { item: string; servico: string; prioridade: '' | 'A' | 'R'; prazo: string };
export type Dados = {
  status: 'RASCUNHO' | 'CONCLUIDO';
  tecnico: string;
  identificacao: { ano_modelo: string; motor: string; combustivel: string; cambio: string; nivel_combustivel: string; entrada: string; queixa: string };
  itens: Record<string, Item>;
  extras: Extra[];
  fotos: FotoChk[];
  medicoes: Record<string, string>;
  dtcs: Dtc[];
  rodagem: { realizado: boolean | null; motivo: string; km_inicial: string; km_final: string; responsavel: string };
  plano: Plano[];
  conclusao: string;
  observacoes: string;
  restricoes: string;
  medicoes_adicionais: string;
};
export type Catalogo = {
  formulario: string; revisao: string; conclusoes: Record<string, string>;
  secoes: { codigo: string; titulo: string; grupos: { nome: string; itens: { n: number; nome: string }[] }[] }[];
};
export type CabecalhoOs = {
  numero: string; status: string; data: string; cliente_nome: string; cliente_tel?: string;
  veic_marca: string; veic_modelo: string; veic_placa: string; veic_cor: string; veic_km: string;
  defeito: string; fotos: string[];
};

export const dadosVazios = (): Dados => ({
  status: 'RASCUNHO', tecnico: '',
  identificacao: { ano_modelo: '', motor: '', combustivel: '', cambio: '', nivel_combustivel: '', entrada: '', queixa: '' },
  itens: {}, extras: [], fotos: [], medicoes: {}, dtcs: [],
  rodagem: { realizado: null, motivo: '', km_inicial: '', km_final: '', responsavel: '' },
  plano: [], conclusao: '', observacoes: '', restricoes: '', medicoes_adicionais: '',
});

/** Completa um documento salvo (ou vazio) com os campos padrão. */
export const completar = (salvo: Partial<Dados> | undefined): Dados => {
  const base = dadosVazios();
  const s = salvo || {};
  return { ...base, ...s, identificacao: { ...base.identificacao, ...s.identificacao }, rodagem: { ...base.rodagem, ...s.rodagem } };
};

export const itensCatalogo = (c: Catalogo) =>
  c.secoes.flatMap(s => s.grupos.flatMap(g => g.itens.map(i => ({ ...i, secao: s.titulo, grupo: g.nome }))));

/** Contagem por estado; itens sem marcação contam como pendentes. */
export const resumo = (c: Catalogo, dados: Dados) => {
  const r = { C: 0, A: 0, R: 0, NA: 0, NV: 0, pendentes: 0 };
  for (const i of itensCatalogo(c)) {
    const e = dados.itens[String(i.n)]?.estado;
    if (e) r[e] += 1; else r.pendentes += 1;
  }
  return r;
};

/** Itens em atenção ou reparo (do formulário e extras), reparo primeiro. */
export const achados = (c: Catalogo, dados: Dados) => [
  ...itensCatalogo(c).map(i => ({ secao: i.secao, nome: i.nome, ...(dados.itens[String(i.n)] || { estado: '' as Estado, obs: '', local: '' }) })),
  ...dados.extras.map(x => ({ secao: x.secao || 'Itens extras', nome: x.nome, estado: x.estado, obs: x.obs, local: x.local })),
].filter(i => i.estado === 'A' || i.estado === 'R').sort((a, b) => (a.estado === b.estado ? 0 : a.estado === 'R' ? -1 : 1));
