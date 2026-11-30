import { brl, formatDate, type Order, type Item, type Branding } from './types';

const esc = (v: unknown) => String(v ?? '').replace(/[&<>"']/g, c => ({
  '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
}[c]!));
const subtotal = (arr: Item[]) => arr.reduce((n, i) => n + Number(i.qtd || 0) * Number(i.valor_unitario || 0), 0);

export function printOrder(order: Order, branding?: Branding | null) {
  const popup = window.open('', '_blank', 'width=860,height=950');
  if (!popup) { alert('Permita pop-ups para imprimir a ordem de serviço.'); return; }

  // Identidade da oficina da sessão; nunca dados fiscais.
  const nome = esc(branding?.nome || 'Revix');
  const telefone = String(branding?.telefone || '').trim();
  const endereco = String(branding?.endereco || '').trim();
  const logoBruto = String(branding?.logo || '/logo.png').trim();
  const logoUrl = /^https?:\/\//i.test(logoBruto)
    ? logoBruto : logoBruto.startsWith('/') ? logoBruto : window.location.origin + '/' + logoBruto;

  const sub = subtotal(order.pecas_lista || []) + subtotal(order.servicos_lista || []);
  const val = Math.max(0, Number(order.desconto_valor) || 0);
  const disc = Math.min(sub, order.desconto_tipo === 'percentual' ? sub * Math.min(val, 100) / 100 : val);
  const total = Math.max(0, Math.round((sub - disc) * 100) / 100);
  const tbl = (items: Item[], label: string) => `<h3>${label}</h3><table><thead><tr><th>Descrição</th><th class="num">Qtd.</th><th class="num">Unit.</th><th class="num">Total</th></tr></thead><tbody>${items.map(i => `<tr><td>${esc(i.descricao)}</td><td class="num">${esc(i.qtd)}</td><td class="num">${brl(Number(i.valor_unitario || 0))}</td><td class="num">${brl(Number(i.qtd || 0) * Number(i.valor_unitario || 0))}</td></tr>`).join('') || '<tr><td colspan="4">Nenhum item</td></tr>'}</tbody></table>`;

  popup.document.open();
  popup.document.write(`<!DOCTYPE html><html lang="pt-BR"><head><meta charset="utf-8"><title>OS ${esc(order.numero || 'Nova')} | ${nome}</title><style>
  @page{size:A4;margin:12mm}*{box-sizing:border-box}html,body{margin:0;padding:0}body{font:11px Arial,sans-serif;color:#202936;background:white}main{width:100%;margin:0 auto}.header{display:flex;gap:14px;align-items:center;border-bottom:2px solid #be202b;padding-bottom:10px;margin-bottom:12px}.logo{width:95px;height:64px;object-fit:contain;background:#152037;border-radius:7px;padding:6px;print-color-adjust:exact;-webkit-print-color-adjust:exact}.company{flex:1}.company strong{font-size:19px}.muted{color:#606979}.title{text-align:right}h2{font-size:15px;margin:0}h3{font-size:12px;margin:13px 0 5px;background:#f0f2f5;padding:6px}section{break-inside:avoid}.info{display:grid;grid-template-columns:1fr 1fr;gap:5px 14px}p{margin:4px 0;line-height:1.45;overflow-wrap:anywhere}table{width:100%;border-collapse:collapse;table-layout:fixed}th,td{border-bottom:1px solid #e2e5e9;padding:6px;text-align:left;overflow-wrap:anywhere}th:first-child{width:55%}.num{text-align:right}.totals{margin:13px 0 0 auto;max-width:290px}.sum{display:flex;justify-content:space-between;margin:5px 0}.grand{font-size:15px;font-weight:bold;border-top:2px solid #202936;padding-top:7px}.signs{display:flex;gap:30px;margin-top:35px}.signs div{flex:1;border-top:1px solid #636363;text-align:center;padding-top:6px}tr{break-inside:avoid}footer{margin-top:15px;text-align:center;font-size:9px;color:#6b7280}@media screen{body{background:#eef1f5;padding:20px}main{background:white;max-width:210mm;padding:12mm;box-shadow:0 6px 30px #0002}}@media print{body{background:#fff;padding:0}main{padding:0;box-shadow:none}header,section,.totals{break-inside:avoid}}</style></head><body><main>
  <div class="header"><img class="logo" src="${esc(logoUrl)}" alt="${nome}"><div class="company"><strong>${nome}</strong>${endereco ? `<p>${esc(endereco)}</p>` : ''}${telefone ? `<p>Telefone: ${esc(telefone)}</p>` : ''}</div><div class="title"><h2>ORDEM DE SERVIÇO</h2><p><b>Nº ${esc(order.numero || 'NOVA')}</b></p><p>${esc(formatDate(order.data) || new Date().toLocaleDateString('pt-BR'))}</p><p>${esc(order.status)}</p></div></div>
  <section><h3>CLIENTE</h3><div class="info"><p><b>Nome:</b> ${esc(order.cliente_nome)}</p><p><b>Telefone:</b> ${esc(order.cliente_tel)}</p><p><b>Endereço:</b> ${esc([order.cliente_rua, order.cliente_num, order.cliente_bairro].filter(Boolean).join(', '))}</p><p><b>Cidade/UF:</b> ${esc([order.cliente_cidade, order.cliente_uf].filter(Boolean).join('/'))} · <b>CEP:</b> ${esc(order.cliente_cep)}</p></div></section>
  <section><h3>VEÍCULO</h3><div class="info"><p><b>Veículo:</b> ${esc([order.veic_marca, order.veic_modelo].join(' '))}</p><p><b>Placa:</b> ${esc(order.veic_placa)}</p><p><b>Cor:</b> ${esc(order.veic_cor)}</p><p><b>Km:</b> ${esc(order.veic_km)}</p></div></section>
  <section><h3>RELATO E DIAGNÓSTICO</h3><p><b>Defeito:</b> ${esc(order.defeito)}</p><p><b>Diagnóstico:</b> ${esc(order.diagnostico)}</p></section>
  ${tbl(order.pecas_lista || [], 'PEÇAS')}${tbl(order.servicos_lista || [], 'SERVIÇOS')}
  <div class="totals"><div class="sum"><span>Subtotal</span><b>${brl(sub)}</b></div><div class="sum"><span>Desconto ${order.desconto_tipo === 'percentual' ? '(' + val + '%)' : ''}</span><b>− ${brl(disc)}</b></div><div class="sum grand"><span>TOTAL</span><span>${brl(total)}</span></div></div>
  <div class="signs"><div>Assinatura do cliente</div><div>Responsável pela oficina</div></div><footer>Documento da ordem de serviço. Não substitui documento fiscal.</footer></main><script>window.addEventListener('load',()=>{const img=document.querySelector('.logo');const run=()=>{window.focus();window.print()};if(img&&!img.complete){img.onload=run;img.onerror=run}else run()});<\/script></body></html>`);
  popup.document.close();
}
