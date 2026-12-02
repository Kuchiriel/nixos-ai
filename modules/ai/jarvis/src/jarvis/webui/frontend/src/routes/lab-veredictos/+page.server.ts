import { redirect } from '@sveltejs/kit';
// (02/12) rota legada: o canonico (com os veredictos novos, lidos de
// lab-ab-juiz-ia-verdicts*.json) eh /lab/veredictos, do herald. Redireciona
// em vez de servir SSR velho (a pagina legada media 4.651B sem os veredictos
// novos — inclusive a re-auditoria dos pares).
export function load() {
  throw redirect(308, '/lab/veredictos');
}