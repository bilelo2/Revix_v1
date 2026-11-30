import React from 'react';
import type { Order, Branding } from './types';

export default function WhatsAppOrder({ order, branding }: { order: Order; branding?: Branding | null }) {
  const digits = (order.cliente_tel || '').replace(/\D/g, '');
  const valid = digits.length === 10 || digits.length === 11;
  const nome = branding?.nome || 'Revix';
  const text = `Olá! Aqui é a ${nome}. A ordem de serviço ${order.numero || ''} do veículo ${order.veic_marca || ''} ${order.veic_modelo || ''} está com status: ${order.status}.\nEsta mensagem é informativa e não substitui documento fiscal.`;
  const url = valid ? `https://wa.me/55${digits}?text=${encodeURIComponent(text)}` : '';
  return <button className="btn" type="button" disabled={!valid || !order.numero}
    onClick={() => { if (window.confirm('Abrir o WhatsApp para você revisar e enviar esta mensagem ao cliente?')) window.open(url, '_blank', 'noopener,noreferrer'); }}
    title={!valid ? 'Cadastre o telefone do cliente com DDD' : ''}>WhatsApp cliente</button>;
}
