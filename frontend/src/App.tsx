import React from 'react';

// Decisão de rota isolada: nenhum módulo autenticado (api.ts, sessão, painéis)
// é importado estaticamente aqui. Cada bundle só é baixado na sua própria rota.
const AppAutenticado = React.lazy(() => import('./AppAutenticado'));
const PublicPortal = React.lazy(() => import('./pages/PublicPortal'));

export default function App() {
  const publico = typeof window !== 'undefined'
    && window.location.pathname.startsWith('/v/');
  return <React.Suspense fallback={<div className="loading">Carregando…</div>}>
    {publico ? <PublicPortal /> : <AppAutenticado />}
  </React.Suspense>;
}
