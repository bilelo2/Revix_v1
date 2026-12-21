import { describe, expect, it } from 'vitest';
import { achados, completar, resumo, type Catalogo } from '../checklistTypes';
import { corpoChecklist, corpoRelatorio } from '../printChecklist';
import type { Order } from '../types';

const catalogo: Catalogo = {
  formulario: 'IG-01', revisao: '01', conclusoes: { reparo_prioritario: 'Reparo prioritário' },
  secoes: [{ codigo: '05', titulo: 'Freios', grupos: [{ nome: 'Freios', itens: [{ n: 1, nome: 'Pastilhas' }, { n: 2, nome: 'Discos' }] }] }],
};
const os = { numero: '7', status: 'APROVADO', data: '', cliente_nome: '<b>Ana</b>', veic_marca: 'VW', veic_modelo: 'Gol', veic_placa: 'PAN3G26', veic_cor: '', veic_km: '', defeito: '', fotos: [] };
const dados = completar({
  itens: { '1': { estado: 'A', obs: 'no fim', local: 'DE' }, '2': { estado: 'C', obs: '', local: '' } },
  extras: [{ secao: '', nome: 'Engate', estado: 'R', obs: '', local: '' }],
  fotos: [{ ident: '1/a.jpg', tipo: 'problema', legenda: 'Pastilha gasta', item: null }],
});

describe('checklist', () => {
  it('resume e ordena os achados com reparo primeiro', () => {
    expect(resumo(catalogo, dados)).toMatchObject({ A: 1, C: 1, pendentes: 0 });
    expect(achados(catalogo, dados).map(i => i.nome)).toEqual(['Engate', 'Pastilhas']);
  });

  it('escapa o texto digitado no documento impresso', () => {
    const html = corpoChecklist({ catalogo, os, dados });
    expect(html).toContain('&lt;b&gt;Ana&lt;/b&gt;');
    expect(html).not.toContain('<b>Ana</b>');
  });

  it('monta o relatório com orçamento, total com desconto e fotos numeradas', () => {
    const order = { pecas_lista: [{ descricao: 'Jogo de pastilhas', qtd: 1, valor_unitario: 200 }], servicos_lista: [], total: 180 } as unknown as Order;
    const html = corpoRelatorio({ catalogo, os, dados }, order, { '1/a.jpg': 'data:image/jpeg;base64,AA' });
    expect(html).toContain('Jogo de pastilhas');
    expect(html).toContain('180,00');
    expect(html).toContain('FOTO 01');
    expect(html).toContain('Pastilha gasta');
  });
});
