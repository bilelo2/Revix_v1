import React, { useEffect, useState } from 'react';
import { formatMoneyInput, parseMoney } from '../money';

type Props = Omit<React.InputHTMLAttributes<HTMLInputElement>, 'value' | 'onChange' | 'type'> & {
  value: number;
  onValue: (value: number) => void;
};

// Campo de valor em reais: aceita vírgula (10,21), mostra com vírgula e entrega número.
export default function MoneyInput({ value, onValue, onBlur, ...rest }: Props) {
  const [text, setText] = useState(() => formatMoneyInput(value));
  // Valor alterado por fora (ex.: saldo sugerido) atualiza o texto; digitação não.
  useEffect(() => {
    if ((parseMoney(text) ?? 0) !== (value || 0)) setText(formatMoneyInput(value));
  }, [value]);
  return <input {...rest} type="text" inputMode="decimal" autoComplete="off" value={text}
    onChange={e => {
      const next = e.target.value.replace(/[^\d.,]/g, '');
      setText(next);
      onValue(parseMoney(next) ?? 0);
    }}
    onBlur={e => { setText(formatMoneyInput(parseMoney(text) ?? 0)); onBlur?.(e); }} />;
}
