import React, { useState } from 'react';
import { Eye, EyeOff } from 'lucide-react';

// Campo de senha com botão mostrar/ocultar. O botão fica fora do <label> para
// não alterar o nome acessível do campo.
export default function PasswordField({ label, value, onChange, ...rest }: {
  label: string; value: string; onChange: (value: string) => void;
} & Omit<React.InputHTMLAttributes<HTMLInputElement>, 'value' | 'onChange' | 'type'>) {
  const [visible, setVisible] = useState(false);
  return <div className="pw-field">
    <label>{label}
      <input {...rest} type={visible ? 'text' : 'password'} value={value} onChange={e => onChange(e.target.value)} />
    </label>
    <button type="button" className="pw-toggle" aria-label={visible ? 'Ocultar senha' : 'Mostrar senha'} aria-pressed={visible}
      onClick={() => setVisible(v => !v)}>{visible ? <EyeOff size={18} /> : <Eye size={18} />}</button>
  </div>;
}
