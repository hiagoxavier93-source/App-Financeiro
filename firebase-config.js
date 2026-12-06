/* Configuração do Firebase para a casa compartilhada (contas do casal em tempo real).
   null = o app funciona só neste aparelho, sem conta.
   Projeto atual: caixa-e-reserva.
   Para ativar: cole aqui o objeto firebaseConfig do console do Firebase
   (Configurações do projeto > Seus apps > App da Web). Exemplo:
     window.FIREBASE_CONFIG = { apiKey: "...", authDomain: "...", projectId: "...", appId: "..." };
   Esses valores não são segredo; quem protege os dados são as regras em firestore.rules. */
window.FIREBASE_CONFIG = {
  apiKey: "AIzaSyDKgpiSMTL4CuPfQaeM25DT4COcMx31zcI",
  authDomain: "caixa-e-reserva.firebaseapp.com",
  projectId: "caixa-e-reserva",
  storageBucket: "caixa-e-reserva.firebasestorage.app",
  messagingSenderId: "959325378777",
  appId: "1:959325378777:web:5fc09a5a92d09d5a0a06c8"
};
