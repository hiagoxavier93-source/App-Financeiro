// Testes das regras do Firestore (firestore.rules) contra o emulador.
// Rodar:  npm run test:regras   (precisa de Java e de `npm install`)
import { readFileSync } from "node:fs";
import { initializeTestEnvironment, assertSucceeds, assertFails } from "@firebase/rules-unit-testing";
import { doc, getDoc, setDoc, updateDoc, deleteDoc, collection, getDocs, query, where, arrayUnion, arrayRemove, deleteField } from "firebase/firestore";

const env = await initializeTestEnvironment({
  projectId: "demo-caixa",
  firestore: { rules: readFileSync(new URL("../firestore.rules", import.meta.url), "utf8"), host: "127.0.0.1", port: 8080 },
});
const user = (uid, email, verified = true) => env.authenticatedContext(uid, { email, email_verified: verified }).firestore();
const hiago = user("hiago", "hiago@x.com"), ana = user("ana", "ana@x.com"), anaNaoConf = user("ana", "ana@x.com", false);
const intruso = user("intruso", "intruso@x.com"), anon = env.unauthenticatedContext().firestore();

let ok = 0, falhas = 0;
async function t(nome, fn) {
  try { await fn(); ok++; console.log("ok    " + nome); }
  catch (e) { falhas++; console.log("FALHA " + nome + ": " + (e.message || e)); }
}
const casa = (db, id = "c1") => doc(db, "casas", id);
const novaCasa = { dono: "hiago", membros: ["hiago"], emails: [], pessoas: { hiago: { nome: "Hiago", email: "hiago@x.com" } } };
async function reset(dados) {
  await env.clearFirestore();
  if (dados) await env.withSecurityRulesDisabled(async c => {
    const db = c.firestore();
    await setDoc(doc(db, "casas", "c1"), dados);
    await setDoc(doc(db, "casas/c1/lancamentos/l1"), { data: "2026-12-01", valor: 10, desc: "Pão", cat: "mercado", por: "hiago" });
  });
}

await reset();
await t("cria a própria casa", () => assertSucceeds(setDoc(casa(hiago), novaCasa)));
await t("não cria casa em nome de outro", () => assertFails(setDoc(casa(intruso, "c2"), { ...novaCasa })));
await t("não cria casa já com outro membro", () => assertFails(setDoc(casa(hiago, "c3"), { ...novaCasa, membros: ["hiago", "intruso"] })));
await t("anônimo não lê casa", () => assertFails(getDoc(casa(anon))));

await reset({ ...novaCasa, emails: ["ana@x.com"] });
await t("dono lê e grava lançamentos", async () => { await assertSucceeds(getDoc(doc(hiago, "casas/c1/lancamentos/l1"))); await assertSucceeds(setDoc(doc(hiago, "casas/c1/lancamentos/l2"), { valor: 5 })); });
await t("intruso não lê a casa", () => assertFails(getDoc(casa(intruso))));
await t("intruso não lê lançamentos", () => assertFails(getDoc(doc(intruso, "casas/c1/lancamentos/l1"))));
await t("intruso não lista lançamentos", () => assertFails(getDocs(collection(intruso, "casas/c1/lancamentos"))));
await t("intruso não grava lançamento", () => assertFails(setDoc(doc(intruso, "casas/c1/lancamentos/x"), { valor: 1 })));
await t("intruso não se coloca na casa", () => assertFails(updateDoc(casa(intruso), { membros: arrayUnion("intruso") })));
await t("coleção desconhecida bloqueada até para o dono", () => assertFails(setDoc(doc(hiago, "casas/c1/outra/x"), { a: 1 })));
await t("convidado sem e-mail confirmado não vê o convite", () => assertFails(getDocs(query(collection(anaNaoConf, "casas"), where("emails", "array-contains", "ana@x.com")))));
await t("convidado sem e-mail confirmado não entra", () => assertFails(updateDoc(casa(anaNaoConf), { membros: arrayUnion("ana"), "pessoas.ana": { nome: "Ana", email: "ana@x.com" } })));
await t("convidado confirmado vê o convite (consulta)", () => assertSucceeds(getDocs(query(collection(ana, "casas"), where("emails", "array-contains", "ana@x.com")))));
await t("convidado ainda não lê lançamentos", () => assertFails(getDoc(doc(ana, "casas/c1/lancamentos/l1"))));
await t("convidado não muda o dono ao entrar", () => assertFails(updateDoc(casa(ana), { membros: arrayUnion("ana"), dono: "ana" })));
await t("convidado não traz mais alguém junto", () => assertFails(updateDoc(casa(ana), { membros: ["hiago", "ana", "intruso"] })));
await t("convidado não mexe nos convites", () => assertFails(updateDoc(casa(ana), { membros: arrayUnion("ana"), emails: ["ana@x.com", "intruso@x.com"] })));
await t("convidado não muda o nome de outra pessoa", () => assertFails(updateDoc(casa(ana), { membros: arrayUnion("ana"), "pessoas.hiago.nome": "X" })));
await t("convidado confirmado entra", () => assertSucceeds(updateDoc(casa(ana), { membros: arrayUnion("ana"), "pessoas.ana": { nome: "Ana", email: "ana@x.com" } })));
await t("membro lê e grava lançamentos", async () => { await assertSucceeds(getDocs(collection(ana, "casas/c1/lancamentos"))); await assertSucceeds(setDoc(doc(ana, "casas/c1/lancamentos/l3"), { valor: 7, por: "ana" })); await assertSucceeds(deleteDoc(doc(ana, "casas/c1/lancamentos/l1"))); });
await t("membro grava configuração", () => assertSucceeds(setDoc(doc(ana, "casas/c1/config/main"), { limite: 0.6 })));
await t("membro muda o próprio nome", () => assertSucceeds(updateDoc(casa(ana), { "pessoas.ana.nome": "Ana Paula" })));
await t("membro não muda o nome do outro", () => assertFails(updateDoc(casa(ana), { "pessoas.hiago.nome": "X" })));
await t("membro não convida ninguém", () => assertFails(updateDoc(casa(ana), { emails: arrayUnion("intruso@x.com") })));
await t("membro não remove o dono", () => assertFails(updateDoc(casa(ana), { membros: arrayRemove("hiago") })));
await t("membro não vira dono", () => assertFails(updateDoc(casa(ana), { dono: "ana" })));
await t("membro não apaga a casa", () => assertFails(deleteDoc(casa(ana))));
await t("dono convida e cancela convite", async () => { await assertSucceeds(updateDoc(casa(hiago), { emails: arrayUnion("mae@x.com") })); await assertSucceeds(updateDoc(casa(hiago), { emails: arrayRemove("mae@x.com") })); });
await t("dono não sai da própria lista", () => assertFails(updateDoc(casa(hiago), { membros: arrayRemove("hiago") })));
await t("dono não passa de 10 convites", () => assertFails(updateDoc(casa(hiago), { emails: Array.from({ length: 11 }, (_, i) => `p${i}@x.com`) })));
await t("membro sai da casa", () => assertSucceeds(updateDoc(casa(ana), { membros: arrayRemove("ana") })));
await t("quem saiu não lê mais lançamentos", () => assertFails(getDoc(doc(ana, "casas/c1/lancamentos/l3"))));

await reset({ ...novaCasa, membros: ["hiago", "ana"], emails: ["ana@x.com"] });
await t("dono remove membro (e o convite)", () => assertSucceeds(updateDoc(casa(hiago), { membros: arrayRemove("ana"), emails: arrayRemove("ana@x.com") })));
await t("removido não lê mais nada", async () => { await assertFails(getDoc(casa(ana))); await assertFails(getDoc(doc(ana, "casas/c1/lancamentos/l1"))); });

// Quem foi removido não volta: o app cancela o convite pelo e-mail guardado em pessoas, então a pessoa não pode trocá-lo nem apagá-lo.
const comAna = { ...novaCasa, membros: ["hiago", "ana"], emails: ["ana@x.com"], pessoas: { ...novaCasa.pessoas, ana: { nome: "Ana", email: "ana@x.com" } } };
await reset(comAna);
await t("membro não troca o e-mail registrado", () => assertFails(updateDoc(casa(ana), { "pessoas.ana.email": "outro@x.com" })));
await t("membro não apaga o e-mail registrado", () => assertFails(updateDoc(casa(ana), { "pessoas.ana": { nome: "Ana" } })));
await t("membro não apaga o próprio registro", () => assertFails(updateDoc(casa(ana), { "pessoas.ana": deleteField() })));
const anaOutraConta = user("ana", "ana2@x.com");
await t("membro que trocou o e-mail da conta não troca o registrado", () => assertFails(updateDoc(casa(anaOutraConta), { "pessoas.ana.email": "ana2@x.com" })));
await t("membro que trocou o e-mail da conta ainda muda o nome", () => assertSucceeds(updateDoc(casa(anaOutraConta), { "pessoas.ana.nome": "Aninha" })));
await t("removido pelo app não volta sozinho", async () => {
  const c = (await getDoc(casa(hiago))).data();
  await assertSucceeds(updateDoc(casa(hiago), { membros: arrayRemove("ana"), emails: arrayRemove(c.pessoas.ana.email) }));
  await assertFails(updateDoc(casa(ana), { membros: arrayUnion("ana"), "pessoas.ana": { nome: "Ana", email: "ana@x.com" } }));
});
await t("removido e convidado de novo volta", async () => {
  await assertSucceeds(updateDoc(casa(hiago), { emails: arrayUnion("ana@x.com") }));
  await assertSucceeds(updateDoc(casa(ana), { membros: arrayUnion("ana"), "pessoas.ana": { nome: "Ana", email: "ana@x.com" } }));
});
await reset({ ...novaCasa, emails: ["ana@x.com"] });
await t("convidado não entra com o e-mail de outro", () => assertFails(updateDoc(casa(ana), { membros: arrayUnion("ana"), "pessoas.ana": { nome: "Ana", email: "outro@x.com" } })));
await t("convidado não entra sem registrar o e-mail", () => assertFails(updateDoc(casa(ana), { membros: arrayUnion("ana") })));
await reset({ ...comAna, pessoas: novaCasa.pessoas });
await t("membro antigo sem registro põe o próprio e-mail", () => assertSucceeds(updateDoc(casa(ana), { "pessoas.ana": { nome: "Ana", email: "ana@x.com" } })));

await t("usuário lê e grava o próprio perfil", () => assertSucceeds(setDoc(doc(ana, "usuarios/ana"), { casa: "c1" })));
await t("usuário não lê o perfil de outro", () => assertFails(getDoc(doc(intruso, "usuarios/ana"))));
await t("usuário não grava o perfil de outro", () => assertFails(setDoc(doc(intruso, "usuarios/ana"), { casa: "x" })));

await env.cleanup();
console.log(`\n${ok} ok, ${falhas} falha(s)`);
process.exit(falhas ? 1 : 0);
