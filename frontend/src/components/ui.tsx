export function Kpi({ title, value, helper }: { title: string; value: string; helper?: string }) {
  return <div className="kpi"><span>{title}</span><strong>{value}</strong>{helper && <small>{helper}</small>}</div>;
}

export function Status({ status }: { status: string }) {
  const color = status === 'FINALIZADA' ? 'green'
    : status === 'ORÇAMENTO' ? 'gray'
      : status === 'PRONTO' ? 'blue'
        : status === 'AGUARDANDO PEÇA' ? 'orange' : 'purple';
  return <span className={'status ' + color}>{status}</span>;
}
