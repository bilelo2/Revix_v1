import { brl, formatDate, type Branding, type Item as LinhaOs, type Order } from './types';
import { fetchPhoto } from './api';
import { achados, estadoNome, itensCatalogo, resumo, type CabecalhoOs, type Catalogo, type Dados } from './checklistTypes';

export const esc = (v: unknown) => String(v ?? '').replace(/[&<>"']/g, c => ({
  '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
}[c]!));

const CSS = `@page{size:A4;margin:12mm}*{box-sizing:border-box}html,body{margin:0;padding:0}
body{font:11px Arial,sans-serif;color:#1c273b;background:#fff;-webkit-print-color-adjust:exact;print-color-adjust:exact}
.header{display:flex;gap:14px;align-items:center;border-bottom:2px solid #c81f27;padding-bottom:8px;margin-bottom:10px}
.logo{width:74px;height:54px;object-fit:contain;background:#111d32;border-radius:6px;padding:5px}
.header strong{font-size:18px}.header p{margin:2px 0;color:#606979}.sub{color:#c81f27!important;font-weight:bold}
h2{font-size:20px;margin:6px 0 10px}h3{font-size:12px;margin:14px 0 6px;text-transform:uppercase}
table{width:100%;border-collapse:collapse;margin-bottom:8px}th{background:#111d32;color:#fff;text-align:left;padding:5px 6px;font-size:10px}
td{padding:4px 6px;border-bottom:1px solid #e2e5e9;vertical-align:top;overflow-wrap:anywhere}tr{break-inside:avoid}
.ficha td:nth-child(odd){background:#eef2f7;font-weight:bold;width:18%}.ficha td:nth-child(even){width:32%}
.c{text-align:center;width:26px}.num{text-align:right;white-space:nowrap}
.r{color:#b3161d;font-weight:bold}.a{color:#855410;font-weight:bold}
.totals{margin:6px 0 0 auto;width:260px}.totals div{display:flex;justify-content:space-between;margin:3px 0}
.grand{font-size:15px;font-weight:bold;border-top:2px solid #1c273b;padding-top:5px}
.fotos{display:grid;grid-template-columns:1fr 1fr;gap:12px}figure{margin:0;break-inside:avoid;text-align:center}
figure img{width:100%;height:210px;object-fit:contain;background:#f1f3f6;border-radius:4px}figcaption{margin-top:4px;text-align:left}
figcaption b{color:#c81f27;margin-right:5px}
.signs{display:flex;gap:40px;margin-top:42px;break-inside:avoid}.signs div{flex:1;border-top:1px solid #555;text-align:center;padding-top:5px}
.nota{margin-top:14px;font-size:9px;color:#6b7280}.pagina{break-before:page}
@media screen{body{background:#eef1f5;padding:20px}main{background:#fff;max-width:210mm;margin:0 auto;padding:12mm;box-shadow:0 6px 30px #0002}}`;

export type Contexto = {
  catalogo: Catalogo; os: CabecalhoOs; dados: Dados; branding?: Branding | null;
};

const cabecalho = ({ os, branding }: Contexto, titulo: string) => {
  const nome = esc(branding?.nome || 'Revix');
  const logo = String(branding?.logo || '/logo.png').trim();
  const url = /^(https?:|data:)/i.test(logo) ? logo : window.location.origin + '/' + logo.replace(/^\//, '');
  return `<div class="header"><img class="logo" src="${esc(url)}" alt="${nome}"><div><strong>${nome}</strong>
  <p>${esc([branding?.endereco, branding?.telefone].filter(Boolean).join(' · '))}</p>
  <p class="sub">${esc(titulo)} / ${esc([os.veic_marca, os.veic_modelo].filter(Boolean).join(' '))} / ${esc(os.veic_placa)}</p></div></div>`;
};

const ficha = ({ os, dados }: Contexto) => {
  const id = dados.identificacao;
  const linhas: [string, string, string, string][] = [
    ['Cliente', os.cliente_nome, 'Telefone', os.cliente_tel || ''],
    ['Veículo', [os.veic_marca, os.veic_modelo].filter(Boolean).join(' '), 'Placa', os.veic_placa],
    ['Cor', os.veic_cor, 'Ano/modelo', id.ano_modelo],
    ['Quilometragem', os.veic_km, 'OS nº', os.numero],
    ['Motor', id.motor, 'Combustível', id.combustivel],
    ['Câmbio', id.cambio, 'Nível de combustível', id.nivel_combustivel],
    ['Técnico', dados.tecnico, 'Entrada', id.entrada || formatDate(os.data)],
  ];
  return `<table class="ficha">${linhas.map(l => `<tr><td>${l[0]}</td><td>${esc(l[1])}</td><td>${l[2]}</td><td>${esc(l[3])}</td></tr>`).join('')}</table>
  ${id.queixa || os.defeito ? `<p><b>Queixa / serviço solicitado:</b> ${esc(id.queixa || os.defeito)}</p>` : ''}`;
};

const assinaturas = (dados: Dados) => `<div class="signs"><div>${esc(dados.tecnico ? dados.tecnico + ' · ' : '')}Técnico responsável / data</div>
<div>Cliente · ciência das recomendações</div></div>
<p class="nota">Inspeção limitada aos itens e métodos registrados; não equivale a certificação de segurança nem autoriza reparos.
Serviços adicionais dependem de autorização do cliente.</p>`;

/** Fotos viram data URL: o documento impresso não consegue enviar o token. */
async function carregarFotos(dados: Dados): Promise<Record<string, string>> {
  const saida: Record<string, string> = {};
  await Promise.all(dados.fotos.map(async f => {
    try {
      const blob = await fetchPhoto(f.ident);
      saida[f.ident] = await new Promise<string>((ok, erro) => {
        const leitor = new FileReader();
        leitor.onload = () => ok(String(leitor.result));
        leitor.onerror = () => erro(leitor.error);
        leitor.readAsDataURL(blob);
      });
    } catch { saida[f.ident] = ''; }
  }));
  return saida;
}

export const blocoFotos = (dados: Dados, imagens: Record<string, string>) => {
  let numero = 0;
  return ([['entrada', 'Como o veículo chegou'], ['problema', 'Problemas encontrados']] as const).map(([tipo, titulo]) => {
    const lista = dados.fotos.filter(f => f.tipo === tipo);
    if (!lista.length) return '';
    return `<h3>${titulo}</h3><div class="fotos">${lista.map(f => {
      numero += 1;
      return `<figure>${imagens[f.ident] ? `<img src="${esc(imagens[f.ident])}" alt="">` : '<p>Foto indisponível</p>'}
      <figcaption><b>FOTO ${String(numero).padStart(2, '0')}</b>${esc(f.legenda)}</figcaption></figure>`;
    }).join('')}</div>`;
  }).join('');
};

export function corpoChecklist(ctx: Contexto, imagens: Record<string, string> = {}): string {
  const { catalogo, dados } = ctx;
  const marca = (e: string | undefined, alvo: string) => `<td class="c ${alvo === 'R' ? 'r' : alvo === 'A' ? 'a' : ''}">${e === alvo ? '✔' : ''}</td>`;
  const linha = (rotulo: string | number, nome: string, i?: { estado: string; obs: string; local: string }) =>
    `<tr><td class="c">${rotulo}</td><td>${esc(nome)}</td>${['C', 'A', 'R', 'NA', 'NV'].map(a => marca(i?.estado, a)).join('')}<td>${esc([i?.local, i?.obs].filter(Boolean).join(' · '))}</td></tr>`;
  const thead = '<thead><tr><th>Nº</th><th>Item / condição a verificar</th><th>C</th><th>A</th><th>R</th><th>NA</th><th>NV</th><th>Observações / localização</th></tr></thead>';
  const secoes = catalogo.secoes.map(s => `<h3>${esc(s.codigo)} | ${esc(s.titulo)}</h3>${s.grupos.map(g =>
    `<table>${thead}<tbody>${g.itens.map(i => linha(i.n, i.nome, dados.itens[String(i.n)])).join('')}</tbody></table>`).join('')}`).join('');
  const extras = dados.extras.length ? `<h3>Itens extras</h3><table>${thead}<tbody>${dados.extras.map((x, n) => linha('E' + (n + 1), x.nome, x)).join('')}</tbody></table>` : '';
  const m = dados.medicoes;
  const medicoes = `<h3>Medições por roda</h3><table><thead><tr><th>Medição</th><th>DE</th><th>DD</th><th>TE</th><th>TD</th></tr></thead><tbody>
  ${[['sulco', 'Sulco do pneu (mm)'], ['pressao', 'Pressão (psi)'], ['pastilha', 'Pastilha (mm)'], ['disco', 'Disco (mm)']].map(([k, n]) =>
    `<tr><td>${n}</td>${['DE', 'DD', 'TE', 'TD'].map(r => `<td>${esc(m[`${k}_${r}`])}</td>`).join('')}</tr>`).join('')}</tbody></table>
  <p>Bateria em repouso: ${esc(m.tensao_repouso)} V · Na partida: ${esc(m.tensao_partida)} V · Carga: ${esc(m.tensao_carga)} V</p>
  <p>Histórico óleo / distribuição: ${esc(m.historico_oleo)}</p>`;
  const dtcs = dados.dtcs.length ? `<h3>Códigos de falha (DTC)</h3><table><thead><tr><th>Código</th><th>Módulo / status</th><th>Descrição / evidência</th><th>Ação</th></tr></thead><tbody>
  ${dados.dtcs.map(d => `<tr><td>${esc(d.codigo)}</td><td>${esc(d.modulo)}</td><td>${esc(d.descricao)}</td><td>${esc(d.acao)}</td></tr>`).join('')}</tbody></table>` : '';
  const r = dados.rodagem;
  const rodagem = `<h3>Teste de rodagem</h3><p>${r.realizado === true ? 'Realizado' : r.realizado === false ? 'Não realizado' : 'Não informado'}${r.motivo ? ' · Motivo: ' + esc(r.motivo) : ''}
  · Km inicial: ${esc(r.km_inicial)} · Km final: ${esc(r.km_final)} · Responsável: ${esc(r.responsavel)}</p>`;
  const plano = dados.plano.length ? `<h3>Plano de intervenção</h3><table><thead><tr><th>Item</th><th>Falha / serviço recomendado</th><th>Prioridade</th><th>Prazo / km</th></tr></thead><tbody>
  ${dados.plano.map(p => `<tr><td>${esc(p.item)}</td><td>${esc(p.servico)}</td><td>${esc(p.prioridade)}</td><td>${esc(p.prazo)}</td></tr>`).join('')}</tbody></table>` : '';
  const textos = [['Conclusão', catalogo.conclusoes[dados.conclusao]], ['Observações complementares', dados.observacoes],
    ['Restrições / não verificados', dados.restricoes], ['Medições adicionais', dados.medicoes_adicionais]]
    .filter(([, v]) => v).map(([t, v]) => `<h3>${t}</h3><p>${esc(v)}</p>`).join('');
  return `${cabecalho(ctx, 'INSPEÇÃO GERAL ' + catalogo.formulario)}<h2>Checklist de inspeção</h2>
  <p>C = Conforme | A = Atenção | R = Reparo prioritário | NA = Não aplicável | NV = Não verificado</p>
  ${ficha(ctx)}${secoes}${extras}${medicoes}${dtcs}${rodagem}${plano}${textos}
  ${dados.fotos.length ? `<div class="pagina"></div>${cabecalho(ctx, 'REGISTRO FOTOGRÁFICO')}${blocoFotos(dados, imagens)}` : ''}${assinaturas(dados)}`;
}

export function corpoRelatorio(ctx: Contexto, order: Order, imagens: Record<string, string>): string {
  const { catalogo, dados } = ctx;
  const tabela = (itens: LinhaOs[], titulo: string) => itens.length ? `<table><thead><tr><th>${titulo}</th><th class="num">Qtd.</th><th class="num">Unit.</th><th class="num">Total</th></tr></thead><tbody>
  ${itens.map(i => `<tr><td>${esc(i.descricao)}</td><td class="num">${esc(i.qtd)}</td><td class="num">${brl(Number(i.valor_unitario || 0))}</td><td class="num">${brl(Number(i.qtd || 0) * Number(i.valor_unitario || 0))}</td></tr>`).join('')}</tbody></table>` : '';
  const sub = [...(order.pecas_lista || []), ...(order.servicos_lista || [])]
    .reduce((n, i) => n + Number(i.qtd || 0) * Number(i.valor_unitario || 0), 0);
  const total = Number((order as { total?: number }).total ?? sub);
  const lista = achados(catalogo, dados);
  const r = resumo(catalogo, dados);
  const conformes = catalogo.secoes.map(s => {
    const nomes = itensCatalogo(catalogo).filter(i => i.secao === s.titulo && dados.itens[String(i.n)]?.estado === 'C').map(i => i.nome);
    return nomes.length ? `<tr><td><b>${esc(s.titulo)}</b></td><td>${nomes.map(esc).join('; ')}</td></tr>` : '';
  }).join('');
  return `${cabecalho(ctx, 'INSPEÇÃO GERAL E ORÇAMENTO')}<h2>Relatório do veículo</h2>${ficha(ctx)}
  <h3>Orçamento</h3>${tabela(order.pecas_lista || [], 'Peças')}${tabela(order.servicos_lista || [], 'Serviços') || (order.pecas_lista?.length ? '' : '<p>Orçamento ainda sem itens.</p>')}
  <div class="totals"><div><span>Subtotal</span><b>${brl(sub)}</b></div><div><span>Desconto</span><b>− ${brl(Math.max(0, sub - total))}</b></div><div class="grand"><span>TOTAL</span><span>${brl(total)}</span></div></div>
  <h3>O que precisa de atenção</h3>${lista.length ? `<table><thead><tr><th>Sistema</th><th>Componente</th><th>Condição encontrada</th><th>Indicação</th></tr></thead><tbody>
  ${lista.map(i => `<tr><td>${esc(i.secao)}</td><td>${esc(i.nome)}</td><td>${esc([i.local, i.obs].filter(Boolean).join(' · '))}</td><td class="${i.estado === 'R' ? 'r' : 'a'}">${estadoNome(i.estado)}</td></tr>`).join('')}</tbody></table>` : '<p>Nenhum item marcado como atenção ou reparo.</p>'}
  ${dados.plano.length ? `<h3>Serviços recomendados</h3><table><thead><tr><th>Item</th><th>Serviço</th><th>Prazo / km</th></tr></thead><tbody>${dados.plano.map(p => `<tr><td>${esc(p.item)}</td><td>${esc(p.servico)}</td><td>${esc(p.prazo)}</td></tr>`).join('')}</tbody></table>` : ''}
  <h3>Itens checados e conformes</h3><p>${r.C} conformes · ${r.A} em atenção · ${r.R} para reparo · ${r.NA} não aplicáveis · ${r.NV} não verificados · ${r.pendentes} sem marcação</p>
  ${conformes ? `<table><tbody>${conformes}</tbody></table>` : ''}
  ${dados.conclusao ? `<h3>Conclusão</h3><p>${esc(catalogo.conclusoes[dados.conclusao])}</p>` : ''}
  ${dados.fotos.length ? `<div class="pagina"></div>${cabecalho(ctx, 'REGISTRO FOTOGRÁFICO')}${blocoFotos(dados, imagens)}` : ''}
  ${assinaturas(dados)}`;
}

/** A janela é aberta antes de qualquer await para não ser bloqueada como pop-up. */
export async function imprimir(tipo: 'checklist' | 'relatorio', ctx: Contexto, buscarOs?: () => Promise<Order>) {
  const popup = window.open('', '_blank', 'width=860,height=950');
  if (!popup) { alert('Permita pop-ups para imprimir.'); return; }
  popup.document.write('<p style="font:14px Arial">Preparando documento…</p>');
  let corpo: string;
  try {
    const imagens = await carregarFotos(ctx.dados);
    corpo = tipo === 'relatorio' && buscarOs ? corpoRelatorio(ctx, await buscarOs(), imagens) : corpoChecklist(ctx, imagens);
  } catch (erro) { popup.close(); throw erro; }
  popup.document.open();
  popup.document.write(`<!DOCTYPE html><html lang="pt-BR"><head><meta charset="utf-8"><title>${tipo === 'relatorio' ? 'Relatório' : 'Checklist'} OS ${esc(ctx.os.numero)} ${esc(ctx.os.veic_placa)}</title><style>${CSS}</style></head><body><main>${corpo}</main>
  <script>addEventListener('load',()=>{focus();print()})<\/script></body></html>`);
  popup.document.close();
}
