/* Simula window.claude.use("db") para rodar o app fora do Claude (testes).
   Uso: antes de carregar a página, injete este script com os dados iniciais:
     window.__SEED = {cfg:{...}, lancamentos:{id:{...}}, entradas:{id:{...}}} */
(() => {
  const seed = window.__SEED || {};
  const store = { config: { main: seed.cfg }, lancamentos: seed.lancamentos || {}, entradas: seed.entradas || {} };
  const subs = [];
  const snapDoc = (id, d) => ({ id, exists: d !== undefined, data: () => d, metadata: {} });
  const db = {
    doc(p) { const [c, i] = p.split("/"); return {
      onSnapshot(n) { const f = () => n(snapDoc(i, store[c] && store[c][i])); f(); subs.push(f); return () => {}; },
      async set(d) { store[c] = store[c] || {}; store[c][i] = JSON.parse(JSON.stringify(d)); subs.forEach(s => s()); },
      async delete() { delete store[c][i]; subs.forEach(s => s()); } }; },
    collection(c) { return { onSnapshot(n) {
      const f = () => { const ds = Object.entries(store[c] || {}).map(([i, d]) => snapDoc(i, d)); n({ docs: ds, size: ds.length }); };
      f(); subs.push(f); return () => {}; } }; }
  };
  window.claude = { use: async n => (n === "db" ? db : null) };
  window.__store = store;
})();
