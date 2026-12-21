import React, { useEffect, useRef, useState } from 'react';
import { Check, Plus, Trash2, X } from 'lucide-react';
import { api, consultarCep, ordersApi } from '../api';
import { brl, cepMask, phoneMask, statuses, type Branding, type Item, type Order } from '../types';
import { printOrder } from '../printOrder';
import WhatsAppOrder from '../WhatsAppOrder';
import Modal from './Modal';
import PhotoGallery from './PhotoGallery';
import { clearOrderDraft, plateMask, saveOrderDraft, validateOrder } from '../ux';

export type SaveResult = { ok: true } | { ok: false; error?: string };

type Props = {
  order: Order;
  can: (permission: string) => boolean;
  branding?: Branding | null;
  onClose: () => void;
  tenantSlug?: string | null;
  onSave: (order: Order) => Promise<SaveResult>;
  onWork: (data: { diagnostico: string; status: string; versao: number }) => Promise<SaveResult>;
  onAssign: (data: { responsavel_id: number | null; versao: number }) => Promise<SaveResult>;
  onReceive?: (numero: string) => void;
  onNotify?: (message: string) => void;
};

export default function OrderModal({ order, can, branding, tenantSlug, onClose, onSave, onWork, onAssign, onReceive, onNotify }: Props) {
  const [data, setData] = useState<Order>({ ...order, pecas_lista: [...(order.pecas_lista || [])], servicos_lista: [...(order.servicos_lista || [])] });
  const [mechanics, setMechanics] = useState<any[]>([]);
  const [mechanic, setMechanic] = useState(String(order.responsavel_id || ''));
  const [busy, setBusy] = useState(false);
  const [errors, setErrors] = useState<Record<string, string>>({}), [formError, setFormError] = useState('');
  const bodyRef = useRef<HTMLDivElement>(null);
  const isNew = !order.numero;
  // O mecânico consulta OS finalizada, mas não altera.
  const somenteConsulta = !can('os.write') && order.status === 'FINALIZADA';
  const podeFotos = (can('os.write') || can('os.work')) && !somenteConsulta;
  // Rascunho da nova OS: sobrevive a sessão expirada, F5 e fechamento acidental.
  useEffect(() => { if (isNew) saveOrderDraft(tenantSlug, data); }, [data]);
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

  const removePhoto = async (id: string) => {
    if (!data.numero) return;
    setPhotoBusy(true); setPhotoError('');
    try {
      const result = await ordersApi.removePhoto(data.numero, id);
      setData(old => ({ ...old, fotos: result.fotos }));
      onNotify?.('Foto removida da OS.');
    } catch (e) { setPhotoError(e instanceof Error ? e.message : 'Falha ao remover a foto.'); }
    finally { setPhotoBusy(false); }
  };

  const sumItems = (arr: Item[]) => arr.reduce((s, i) => s + (i.qtd || 0) * (i.valor_unitario || 0), 0);
  const sub = sumItems(data.pecas_lista || []) + sumItems(data.servicos_lista || []);
  const discountValue = Math.max(0, Number(data.desconto_valor) || 0);
  const discount = data.desconto_tipo === 'percentual' ? sub * Math.min(100, discountValue) / 100 : Math.min(sub, discountValue);
  const finalTotal = Math.max(0, Math.round((sub - discount) * 100) / 100);

  const field = (key: keyof Order, label: string, wide = false, extra: { maxLength?: number; transform?: (v: string) => string; placeholder?: string; autoCapitalize?: string } = {}) => {
    const err = errors[key as string];
    return <label className={wide ? 'wide' : ''}>{label}
      <input name={key as string} value={String(data[key] ?? '')} disabled={!can('os.write') && !(key === 'diagnostico' && can('os.work') && !somenteConsulta)} maxLength={extra.maxLength ?? 120}
        placeholder={extra.placeholder} autoCapitalize={extra.autoCapitalize} aria-invalid={err ? true : undefined}
        aria-describedby={err ? `err-${key as string}` : undefined}
        onChange={e => { setData({ ...data, [key]: extra.transform ? extra.transform(e.target.value) : e.target.value }); if (err) setErrors({ ...errors, [key as string]: '' }); }} />
      {err && <small className="field-error" id={`err-${key as string}`} role="alert">{err}</small>}
    </label>;
  };
  const confirmRemove = (item: Item) => !(item.descricao.trim() || item.valor_unitario > 0) || window.confirm(`Remover "${item.descricao || 'item'}" da OS?`);
  const adjust = (type: 'pecas_lista' | 'servicos_lista', index: number, key: keyof Item, value: string) => {
    const copy = data[type].map(i => ({ ...i }));
    (copy[index] as any)[key] = key === 'descricao' ? value : Number(value);
    setData({ ...data, [type]: copy });
  };
  const submit = async (e: React.FormEvent) => {
    e.preventDefault(); setFormError('');
    if (can('os.write')) {
      const found = validateOrder(data);
      if (Object.keys(found).length) {
        setErrors(found); setFormError('Corrija os campos destacados para salvar.');
        window.setTimeout(() => bodyRef.current?.querySelector<HTMLElement>('[aria-invalid="true"]')?.focus(), 0);
        return;
      }
    }
    setErrors({}); setBusy(true);
    try {
      let result: SaveResult | undefined;
      if (can('os.write')) result = await onSave(data);
      else if (can('os.work') && data.versao !== undefined) result = await onWork({ diagnostico: data.diagnostico, status: data.status, versao: data.versao });
      if (result?.ok) { if (isNew) clearOrderDraft(tenantSlug); onClose(); }
      else if (result?.error) setFormError(result.error);
    } finally { setBusy(false); }
  };
  const assign = async () => {
    if (data.versao === undefined) return;
    setFormError('');
    const result = await onAssign({ responsavel_id: mechanic ? Number(mechanic) : null, versao: data.versao });
    if (result.ok) onClose(); else if (result.error) setFormError(result.error);
  };
  const cancel = () => { if (isNew) clearOrderDraft(tenantSlug); onClose(); };
  const hasAddress = !!(data.cliente_documento || data.cliente_cep || data.cliente_rua || data.cliente_num || data.cliente_bairro || data.cliente_cidade || data.cliente_uf);

  return <Modal titleId="os-modal-title" onClose={onClose}>
      <div className="modal-header"><div><div className="eyebrow">ORDENS DE SERVIÇO</div>
        <h2 id="os-modal-title">{data.numero ? 'OS #' + data.numero : 'Nova ordem de serviço'}</h2>
      </div><button type="button" data-close className="icon-button" aria-label="Fechar" title="Fechar" onClick={onClose}><X /></button></div>
      <form onSubmit={submit} noValidate>
        <div className="modal-body" ref={bodyRef}><div className="form-grid">
          <label>Status<select value={data.status} disabled={!can('os.write') && (!can('os.work') || somenteConsulta)} onChange={e => setData({ ...data, status: e.target.value })}>
            {(can('os.write') ? statuses : somenteConsulta ? ['FINALIZADA'] : data.status === 'ORÇAMENTO' ? ['ORÇAMENTO'] : ['EM EXECUÇÃO', 'AGUARDANDO PEÇA', 'PRONTO']).map(s => <option key={s}>{s}</option>)}
          </select>{somenteConsulta && <small>OS finalizada: somente consulta.</small>}{!can('os.write') && data.status === 'ORÇAMENTO' && <small>Em orçamento: o diagnóstico é salvo e o status não muda.</small>}</label>
          {field('cliente_nome', 'Nome do cliente *')}
          <label>Telefone<input type="tel" inputMode="numeric" placeholder="(86) 99999-9999" maxLength={15} disabled={!can('os.write')}
            value={phoneMask(data.cliente_tel)} onChange={e => setData({ ...data, cliente_tel: phoneMask(e.target.value) })} /></label>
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
          {field('veic_placa', 'Placa', false, { maxLength: 9, transform: plateMask, placeholder: 'ABC1D23', autoCapitalize: 'characters' })}{field('veic_cor', 'Cor', false, { maxLength: 40 })}{field('veic_km', 'Quilometragem', false, { maxLength: 12 })}
          {field('defeito', 'Defeito relatado', true, { maxLength: 500 })}{field('diagnostico', 'Diagnóstico', true, { maxLength: 1000 })}
        </div>
        <details className="more-data" open={hasAddress}>
          <summary>Mais dados do cliente (CPF/CNPJ e endereço)</summary>
          <div className="form-grid">
            <label>CPF/CNPJ do cliente (opcional)<input inputMode="numeric" placeholder="CPF ou CNPJ" maxLength={18} disabled={!can('os.write')}
              value={data.cliente_documento || ''} onChange={e => setData({ ...data, cliente_documento: e.target.value })} /></label>
          <label>CEP {cepBusy ? '(consultando...)' : ''}<input inputMode="numeric" placeholder="00000-000" maxLength={9} disabled={!can('os.write')}
            value={cepMask(data.cliente_cep)}
            onChange={e => { const v = cepMask(e.target.value); setData({ ...data, cliente_cep: v }); if (v.replace(/\D/g, '').length === 8) void lookupCep(v); }}
            onBlur={e => void lookupCep(e.target.value)} />
            {cepError && <small className="field-error">{cepError}</small>}
          </label>
          {field('cliente_rua', 'Rua')}{field('cliente_num', 'Número', false, { maxLength: 15 })}{field('cliente_bairro', 'Bairro')}
          {field('cliente_cidade', 'Cidade')}{field('cliente_uf', 'UF', false, { maxLength: 2, transform: v => v.toUpperCase().replace(/[^A-Z]/g, '') })}
          </div>
        </details>

        {can('os.write') && (['pecas_lista', 'servicos_lista'] as const).map(type => <div className="items-section" key={type}>
          <div className="panel-title"><h3>{type === 'pecas_lista' ? 'Peças' : 'Serviços'} · {brl(sumItems(data[type]))}</h3>
            <button className="btn small" type="button" onClick={() => setData({ ...data, [type]: [...data[type], { descricao: '', qtd: 1, valor_unitario: 0 }] })}>
              <Plus size={15} /> Adicionar
            </button>
          </div>
          {data[type].length > 0 && <div className="item-row item-head" aria-hidden="true"><span>Descrição</span><span>Qtd.</span><span>Valor unit. (R$)</span><span /></div>}
          {data[type].map((item, i) => <div className="item-row" key={i}>
            <input placeholder="Descrição" aria-label={`Descrição do item ${i + 1}`} maxLength={160} required value={item.descricao} onChange={e => adjust(type, i, 'descricao', e.target.value)} />
            <input type="number" aria-label={`Quantidade do item ${i + 1}`} min="0.01" step="0.01" value={item.qtd} onChange={e => adjust(type, i, 'qtd', e.target.value)} />
            <input type="number" aria-label={`Valor unitário do item ${i + 1}`} min="0" step="0.01" value={item.valor_unitario} onChange={e => adjust(type, i, 'valor_unitario', e.target.value)} />
            <button type="button" className="icon-button red" aria-label={`Remover item ${i + 1}`} title="Remover item"
              onClick={() => { if (confirmRemove(item)) setData({ ...data, [type]: data[type].filter((_, j) => i !== j) }); }}><Trash2 size={18} /></button>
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

        {data.numero && (can('os.write') || can('os.work') || (data.fotos?.length || 0) > 0) && <div className="items-section">
          <div className="panel-title"><h3>Fotos técnicas</h3><span>{data.fotos?.length || 0} anexada(s)</span></div>
          {podeFotos && <label className="btn small">Anexar fotos<input type="file" accept="image/png,image/jpeg" multiple hidden disabled={photoBusy} onChange={e => void uploadPhotos(e)} /></label>}
          {photoBusy && <small className="muted"> Enviando…</small>}
          {photoError && <small className="field-error">{photoError}</small>}
          <PhotoGallery fotos={data.fotos || []} onRemove={podeFotos && !photoBusy ? id => void removePhoto(id) : undefined} />
        </div>}

        {can('os.assign') && data.numero && <div className="assign-row"><label>Mecânico responsável<select value={mechanic} onChange={e => setMechanic(e.target.value)}>
          <option value="">Não atribuído</option>
          {mechanics.map(m => <option key={m.id} value={m.id}>{m.name}</option>)}
        </select></label>
          <button className="btn" type="button" onClick={() => void assign()}>Atribuir mecânico</button>
        </div>}
        <div role="alert" className="modal-error">{formError && <div className="alert">{formError}</div>}</div>
        </div>

        <div className="modal-footer">
          {(can('os.write') || can('finance.read')) && <>
            <WhatsAppOrder order={data} branding={branding} />
            <button className="btn" type="button" onClick={() => printOrder(data, branding)}>Imprimir OS</button>
          </>}
          {onReceive && data.numero && data.status !== 'ORÇAMENTO' && can('finance.write') &&
            <button className="btn" type="button" onClick={() => onReceive(String(data.numero))}>Receber</button>}
          <button className="btn" type="button" onClick={cancel}>Cancelar</button>
          {(can('os.write') || can('os.work')) && !somenteConsulta && <button className="btn primary" disabled={busy}>
            <Check size={17} /> {busy ? (isNew ? 'Criando…' : 'Salvando…') : (isNew ? 'Criar OS' : 'Salvar alterações')}
          </button>}
        </div>
      </form>
  </Modal>;
}
