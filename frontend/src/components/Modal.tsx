import React, { useEffect, useRef } from 'react';

const FOCUSABLE = 'a[href],button:not([disabled]),input:not([disabled]):not([type=hidden]),select:not([disabled]),textarea:not([disabled]),[tabindex]:not([tabindex="-1"])';

// Diálogo acessível: role="dialog", aria-modal, Esc fecha, foco preso e devolvido.
export default function Modal({ titleId, onClose, className = '', children }: {
  titleId: string; onClose: () => void; className?: string; children: React.ReactNode;
}) {
  const ref = useRef<HTMLDivElement>(null);
  const closeRef = useRef(onClose);
  closeRef.current = onClose;

  useEffect(() => {
    const node = ref.current;
    if (!node) return;
    const previous = document.activeElement as HTMLElement | null;
    const items = () => Array.from(node.querySelectorAll<HTMLElement>(FOCUSABLE));
    const first = items().find(el => !el.hasAttribute('data-close')) || items()[0];
    (first || node).focus();
    // Com diálogos empilhados (ex.: visualizador de foto sobre a OS) só o do topo reage.
    const isTop = () => { const all = document.querySelectorAll('[role="dialog"][aria-modal="true"]'); return all[all.length - 1] === node; };
    const onKey = (e: KeyboardEvent) => {
      if (!isTop()) return;
      if (e.key === 'Escape') { e.stopPropagation(); closeRef.current(); return; }
      if (e.key !== 'Tab') return;
      const list = items();
      if (!list.length) { e.preventDefault(); return; }
      const head = list[0], tail = list[list.length - 1];
      if (e.shiftKey && (document.activeElement === head || !node.contains(document.activeElement))) { e.preventDefault(); tail.focus(); }
      else if (!e.shiftKey && (document.activeElement === tail || !node.contains(document.activeElement))) { e.preventDefault(); head.focus(); }
    };
    document.addEventListener('keydown', onKey);
    return () => { document.removeEventListener('keydown', onKey); previous?.focus?.(); };
  }, []);

  return <div className="modal-overlay" onMouseDown={e => { if (e.currentTarget === e.target) onClose(); }}>
    <div className={('modal ' + className).trim()} role="dialog" aria-modal="true" aria-labelledby={titleId} tabIndex={-1} ref={ref}>
      {children}
    </div>
  </div>;
}
