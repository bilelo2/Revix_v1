import React, { useEffect, useState } from 'react';
import { Check, Plus, Trash2, X } from 'lucide-react';
import { api, consultarCep, ordersApi } from '../api';
import { brl, cepMask, phoneMask, statuses, type Branding, type Item, type Order } from '../types';
import { printOrder } from '../printOrder';
import WhatsAppOrder from '../WhatsAppOrder';

type Props = {
  order: Order;
  can: (permission: string) => boolean;
  branding?: Branding | null;
  onClose: () => void;
  onSave: (order: Order) => Promise<void>;
  onWork: (data: { diagnostico: string; status: string; versao: number }) => Promise<void>;
  onAssign: (data: { responsavel_id: number | null; versao: number }) => Promise<void>;
  onNotify?: (message: string) => void;
};

export default function OrderModal({ order, can, branding, onClose, onSave, onWork, onAssign, onNotify }: Props) {
  const [data, setData] = useState<Order>({ ...order, pecas_lista: [...(order.pecas_lista || [])], servicos_lista: [...(order.servicos_lista || [])] });
  const [mechanics, setMechanics] = useState<any[]>([]);
  const [mechanic, setMechanic] = useState(String(order.responsavel_id || ''));
  const [busy, setBusy] = useState(false);
  const [cepBusy, setCepBusy] = useState(false), [cepError, setCepError] = useState('');
  const [photoBusy, setPhotoBusy] = useState(false), [photoError, setPhotoError] = useState('');
  const [brands, setBrands] = useState<{ code: string; name: string }[]>([]);
  const [models, setModels] = useState<{ code: string; name: string }[]>([]);
  const [brandCode, setBrandCode] = useState('');
  const [vehicleError, setVehicleError] = useState('');
  const [catalogRetry, setCatalogRetry] = useState(0), [catalogLoading, setCatalogLoading] = useState(false);

  useEffect(() => { if (can('os.assign')) api<any[]>('/mechanics').then(setMechanics).catch(() => {}); }, []);
  useEffect(() => {
    let active = true;
    setCatalogLoading(true); setVehicleError('');
    api<{ code: string; name: string }[]>('/vehicles/brands')
      .then(rows => {
        if (!active) return;
        setBrands(rows);
        const match = rows.find(x => x.name.toLowerCase() === (order.veic_marca || '').toLowerCase());
        if (match) setBrandCode(match.code);
      })
      .catch(e => {
        if (active) { setBrands([]); setVehicleError('Falha ao carregar marcas: ' + (e instanceof Error ? e.message : 'erro de conexão')); }
      })
      .finally(() => { if (active) setCatalogLoading(false); });
    return () => { active = false; };
  }, [catalogRetry]);
  useEffect(() => {
    if (!brandCode) { setModels([]); return; }
    let active = true;
    api<{ code: string; name: string }[]>(`/vehicles/brands/${encodeURIComponent(brandCode)}/models`)
      .then(rows => { if (active) setModels(rows); })
      .catch(() => { if (active) setVehicleError('Não foi possível carregar modelos; digite manualmente.'); });
    return () => { active = false; };
  }, [brandCode]);

  // CEP via proxy autenticado do backend (substitui ViaCEP direto do navegador).
  const lookupCep = async (value: string) => {
    const digits = value.replace(/\D/g, '');
    if (digits.length !== 8) return;
    setCepBusy(true); setCepError('');
    try {
      const v = await consultarCep(digits);
      setData(old => old.cliente_cep.replace(/\D/g, '') === digits ? {
        ...old,
        cliente_rua: v.logradouro || old.cliente_rua,
        cliente_bairro: v.bairro || old.cliente_bairro,
        cliente_cidade: v.localidade || '', cliente_uf: v.uf || '',
      } : old);
    } catch (e) { setCepError(e instanceof Error ? e.message : 'CEP indisponível'); }
    finally { setCepBusy(false); }
  };

  const uploadPhotos = async (event: React.ChangeEvent<HTMLInputElement>) => {
    const files = Array.from(event.target.files || []);
    if (!files.length || !data.numero) return;
    setPhotoBusy(true); setPhotoError('');
    try {
      const result = await ordersApi.photos(data.numero, files);
      setData(old => ({ ...old, fotos: [...new Set([...(old.fotos || []), ...result.fotos])] }));
      onNotify?.(`${result.total} foto(s) anexada(s) à OS.`);
    } catch (e) { setPhotoError(e instanceof Error ? e.message : 'Falha ao anexar fotos.'); }
    finally { setPhotoBusy(false); event.target.value = ''; }
  };

  const sumItems = (arr: Item[]) => arr.reduce((s, i) => s + (i.qtd || 0) * (i.valor_unitario || 0), 0);
  const sub = sumItems(data.pecas_lista || []) + sumItems(data.servicos_lista || []);
  const discountValue = Math.max(0, Number(data.desconto_valor) || 0);
  const discount = data.desconto_tipo === 'percentual' ? sub * Math.min(100, discountValue) / 100 : Math.min(sub, discountValue);
  const finalTotal = Math.max(0, Math.round((sub - discount) * 100) / 100);

  const field = (key: keyof Order, label: string, wide = false) => (
    <label className={wide ? 'wide' : ''}>{label}
      <input value={String(data[key] ?? '')} disabled={!can('os.write')} onChange={e => setData({ ...data, [key]: e.target.value })} />
    </label>
  );
  const adjust = (type: 'pecas_lista' | 'servicos_lista', index: number, key: keyof Item, value: string) => {
    const copy = data[type].map(i => ({ ...i }));
    (copy[index] as any)[key] = key === 'descricao' ? value : Number(value);
    setData({ ...data, [type]: copy });
  };
  const submit = async (e: React.FormEvent) => {
    e.preventDefault(); setBusy(true);
    try {
      if (can('os.write')) await onSave(data);
      else if (can('os.work') && data.versao !== undefined) await onWork({ diagnostico: data.diagnostico, status: data.status, versao: data.versao });
    } finally { setBusy(false); }
  };

  return <div className="modal-overlay" onMouseDown={e => { if (e.currentTarget === e.target) onClose(); }}>
    <div className="modal">
      <div className="modal-header"><div><div className="eyebrow">ORDENS DE SERVIÇO</div>
        <h2>{data.numero ? 'OS #' + data.numero : 'Nova ordem de serviço'}</h2>
      </div><button className="icon-button" onClick={onClose}><X /></button></div>
      <form onSubmit={submit}>
        <div className="modal-body"><div className="form-grid">
          <label>Status<select value={data.status} disabled={!can('os.write') && !can('os.work')} onChange={e => setData({ ...data, status: e.target.value })}>
            {(can('os.write') ? statuses : ['EM EXECUÇÃO', 'AGUARDANDO PEÇA', 'PRONTO']).map(s => <option key={s}>{s}</option>)}
          </select></label>
          {field('cliente_nome', 'Nome do cliente')}
          <label>CPF/CNPJ do cliente (opcional)<input inputMode="numeric" placeholder="CPF ou CNPJ" maxLength={18} disabled={!can('os.write')}
            value={data.cliente_documento || ''} onChange={e => setData({ ...data, cliente_documento: e.target.value })} /></label>
          <label>Telefone<input type="tel" inputMode="numeric" placeholder="(86) 99999-9999" maxLength={15} disabled={!can('os.write')}
            value={phoneMask(data.cliente_tel)} onChange={e => setData({ ...data, cliente_tel: phoneMask(e.target.value) })} /></label>
          <label>CEP {cepBusy ? '(consultando...)' : ''}<input inputMode="numeric" placeholder="00000-000" maxLength={9} disabled={!can('os.write')}
            value={cepMask(data.cliente_cep)}
            onChange={e => { const v = cepMask(e.target.value); setData({ ...data, cliente_cep: v }); if (v.replace(/\D/g, '').length === 8) void lookupCep(v); }}
            onBlur={e => void lookupCep(e.target.value)} />
            {cepError && <small className="field-error">{cepError}</small>}
          </label>
          {field('cliente_rua', 'Rua')}{field('cliente_num', 'Número')}{field('cliente_bairro', 'Bairro')}
          {field('cliente_cidade', 'Cidade')}{field('cliente_uf', 'Estado (UF)')}
          <label>Marca<select disabled={!can('os.write')} value={brandCode} onChange={e => {
            const code = e.target.value; setBrandCode(code);
            const item = brands.find(b => b.code === code);
            setData({ ...data, veic_marca: item?.name || '', veic_modelo: '' });
          }}>
            <option value="">{brands.length ? 'Selecione a marca' : catalogLoading ? 'Carregando marcas…' : 'Catálogo indisponível'}</option>
            {brands.map(b => <option key={b.code} value={b.code}>{b.name}</option>)}
          </select>
            {!brands.length && !catalogLoading && <button className="btn small" type="button" onClick={() => setCatalogRetry(n => n + 1)}>Tentar carregar marcas novamente</button>}
            {!brands.length && <input placeholder="Digite a marca" disabled={!can('os.write')} value={data.veic_marca}
              onChange={e => setData({ ...data, veic_marca: e.target.value })} />}
          </label>
          <label>Modelo<select disabled={!can('os.write') || !brandCode || !models.length}
            value={models.some(m => m.name === data.veic_modelo) ? data.veic_modelo : ''}
            onChange={e => setData({ ...data, veic_modelo: e.target.value })}>
            <option value="">Selecione o modelo</option>
            {models.map(m => <option key={m.code} value={m.name}>{m.name}</option>)}
          </select>
            <input placeholder="Ou informe manualmente" disabled={!can('os.write')} value={data.veic_modelo}
              onChange={e => setData({ ...data, veic_modelo: e.target.value })} />
            {vehicleError && <small className="field-error">{vehicleError}</small>}
          </label>
          {field('veic_placa', 'Placa')}{field('veic_cor', 'Cor')}{field('veic_km', 'Quilometragem')}
          {field('defeito', 'Defeito relatado', true)}{field('diagnostico', 'Diagnóstico', true)}
        </div>

        {can('os.write') && (['pecas_lista', 'servicos_lista'] as const).map(type => <div className="items-section" key={type}>
          <div className="panel-title"><h3>{type === 'pecas_lista' ? 'Peças' : 'Serviços'} · {brl(sumItems(data[type]))}</h3>
            <button className="btn small" type="button" onClick={() => setData({ ...data, [type]: [...data[type], { descricao: '', qtd: 1, valor_unitario: 0 }] })}>
              <Plus size={15} /> Adicionar
            </button>
          </div>
          {data[type].map((item, i) => <div className="item-row" key={i}>
            <input placeholder="Descrição" required value={item.descricao} onChange={e => adjust(type, i, 'descricao', e.target.value)} />
            <input type="number" aria-label="Quantidade" min="0.01" step="0.01" value={item.qtd} onChange={e => adjust(type, i, 'qtd', e.target.value)} />
            <input type="number" aria-label="Valor unitário" min="0" step="0.01" value={item.valor_unitario} onChange={e => adjust(type, i, 'valor_unitario', e.target.value)} />
            <button type="button" className="icon-button red" onClick={() => setData({ ...data, [type]: data[type].filter((_, j) => i !== j) })}><Trash2 size={18} /></button>
          </div>)}
        </div>)}

        {can('os.write') && <div className="discount-section"><div className="discount-fields">
          <label>Tipo de desconto<select value={data.desconto_tipo || 'valor'} onChange={e => setData({ ...data, desconto_tipo: e.target.value as 'valor' | 'percentual', desconto_valor: 0 })}>
            <option value="valor">Valor fixo (R$)</option><option value="percentual">Percentual (%)</option>
          </select></label>
          <label>Desconto<input type="number" min="0" max={data.desconto_tipo === 'percentual' ? 100 : sub} step="0.01"
            value={data.desconto_valor ?? 0} onChange={e => setData({ ...data, desconto_valor: Number(e.target.value) })} /></label>
        </div><div className="discount-summary"><span>Subtotal: {brl(sub)}</span><span>Desconto: − {brl(Math.min(discount, sub))}</span>
          <strong>Total da OS: {brl(finalTotal)}</strong></div></div>}

        {data.numero && (can('os.write') || can('os.work')) && <div className="items-section">
          <div className="panel-title"><h3>Fotos técnicas</h3><span>{data.fotos?.length || 0} anexada(s)</span></div>
          <label className="btn small">Anexar fotos<input type="file" accept="image/png,image/jpeg" multiple hidden disabled={photoBusy} onChange={e => void uploadPhotos(e)} /></label>
          {photoBusy && <small className="muted"> Enviando…</small>}
          {photoError && <small className="field-error">{photoError}</small>}
        </div>}

        {can('os.assign') && data.numero && <div className="assign-row"><label>Mecânico responsável<select value={mechanic} onChange={e => setMechanic(e.target.value)}>
          <option value="">Não atribuído</option>
          {mechanics.map(m => <option key={m.id} value={m.id}>{m.name}</option>)}
        </select></label>
          <button className="btn" type="button" onClick={() => { if (data.versao !== undefined) onAssign({ responsavel_id: mechanic ? Number(mechanic) : null, versao: data.versao }); }}>Atribuir</button>
        </div>}
        </div>

        <div className="modal-footer">
          <WhatsAppOrder order={data} branding={branding} />
          <button className="btn" type="button" onClick={() => printOrder(data, branding)}>Imprimir OS</button>
          <button className="btn" type="button" onClick={onClose}>Cancelar</button>
          {(can('os.write') || can('os.work')) && <button className="btn primary" disabled={busy}>
            <Check size={17} /> {busy ? 'Salvando…' : 'Salvar alterações'}
          </button>}
        </div>
      </form>
    </div>
  </div>;
}
