import { afterEach, describe, expect, it } from 'vitest';
import { cleanup, render, screen, fireEvent } from '@testing-library/react';
import { useState } from 'react';
import { parseMoney, formatMoneyInput } from '../money';
import MoneyInput from '../components/MoneyInput';

describe('parseMoney', () => {
  it('aceita vírgula, milhar e ponto', () => {
    expect(parseMoney('10,21')).toBe(10.21);
    expect(parseMoney('1.234,56')).toBe(1234.56);
    expect(parseMoney('10.21')).toBe(10.21);
    expect(parseMoney('R$ 1.234,56')).toBe(1234.56);
    expect(parseMoney('12')).toBe(12);
    expect(parseMoney('0,5')).toBe(0.5);
  });
  it('lixo vira null e arredonda em centavos', () => {
    expect(parseMoney('')).toBeNull();
    expect(parseMoney('abc')).toBeNull();
    expect(parseMoney('10,999')).toBe(11);
    expect(parseMoney('-5')).toBeNull();
  });
  it('formata com vírgula', () => {
    expect(formatMoneyInput(10.21)).toBe('10,21');
    expect(formatMoneyInput(1234.5)).toBe('1234,50');
    expect(formatMoneyInput(0)).toBe('');
  });
});

function Host({ start = 0 }: { start?: number }) {
  const [v, setV] = useState(start);
  return <><MoneyInput aria-label="valor" value={v} onValue={setV} /><output>{v}</output></>;
}

describe('MoneyInput', () => {
  afterEach(cleanup);
  it('digitar 10,21 entrega 10.21 e mantém a vírgula na tela', () => {
    render(<Host />);
    const input = screen.getByLabelText('valor') as HTMLInputElement;
    fireEvent.change(input, { target: { value: '10,21' } });
    expect(screen.getByRole('status').textContent).toBe('10.21');
    expect(input.value).toBe('10,21');
    fireEvent.blur(input);
    expect(input.value).toBe('10,21');
  });
  it('bloqueia letras e mostra valor inicial com vírgula', () => {
    render(<Host start={5.5} />);
    const input = screen.getByLabelText('valor') as HTMLInputElement;
    expect(input.value).toBe('5,50');
    fireEvent.change(input, { target: { value: '7a,2b' } });
    expect(input.value).toBe('7,2');
  });
});
