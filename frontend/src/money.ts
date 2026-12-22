// Valores em reais: a tela aceita "10,21", "1.234,56" e "10.21".
export function parseMoney(text: string): number | null {
  const limpo = String(text ?? '').replace(/R\$/gi, '').replace(/\s/g, '');
  if (!limpo || !/^\d[\d.,]*$/.test(limpo)) return null;
  const normal = limpo.includes(',') ? limpo.replace(/\./g, '').replace(',', '.') : limpo;
  const n = Number(normal);
  if (!Number.isFinite(n)) return null;
  return Math.round(n * 100) / 100;
}

export function formatMoneyInput(value: number): string {
  if (!value) return '';
  return value.toFixed(2).replace('.', ',');
}

// Quantidades: até 3 casas, também aceita vírgula (0,5).
export function parseQty(text: string): number | null {
  const limpo = String(text ?? '').replace(/\s/g, '');
  if (!limpo || !/^\d+([.,]\d{1,3})?$/.test(limpo)) return null;
  return Number(limpo.replace(',', '.'));
}
