import { html, icon, badge, date, empty, number } from './ui.js'
import { admin } from './pages.js'
/** @import { Replacement, ReplacementSummary, ReplaceJob } from './types' */

const error = html`<p class="error" role="alert" hidden></p>`
export const replaceStates = {
  preview:['Backup e prévia','violet'], approved:['Confirmada, não executada','amber'], executing:['Em execução','amber'],
  completed:['Restaurada','green'], failed:['Recusada sem alterações','amber'], partial:['Restauração pendente','red'],
  uncertain:['Resultado incerto','red'], recovery:['Retomada confirmada','amber'], rejected:['Rejeitada','red'],
  cancelled:['Cancelada',''], expired:['Expirada',''], resolved:['Encerrada manualmente','']
}
const stateBadge = s => badge(replaceStates[s]?.[0] ?? s, replaceStates[s]?.[1] ?? '')
const situations = { original:'Igual ao backup', removed:'ONU desautorizada', registered_empty:'Cadastrada, sem serviço',
  partial:'Serviço incompleto', foreign:'Outro equipamento ou configuração diferente' }

export function maintenance(data,user) {
  if (!admin(user)) return null
  const online = data.olts.filter(o=>o.status==='online')
  return html`<section class="card setup"><div class="section-head"><h2>Reprovisionamento individual</h2></div>
    <p class="info">${icon('alert',16)} Desautorizar derruba o cliente até a restauração. ${data.simulated
      ? 'Laboratório: somente o simulador é alterado.'
      : data.read_only===false ? 'ESCRITA HABILITADA somente para a ONU de teste autorizada no servidor.'
      : 'READ_ONLY=true: gera backup e prévia por leitura; nada é alterado na OLT.'}</p>
    <form id="replace-form" method="post"><div class="fields">
      <label>OLT<select name="olt_id" required>${online.map(o=>html`<option value="${o.id}">${o.name}</option>`)}</select></label>
      <label>Serial<input name="serial" required autocomplete="off" spellcheck="false" maxlength="12"></label>
      <label>Porta GPON<input name="pon" required autocomplete="off" placeholder="1/8/16" maxlength="11"></label>
      <label>ONU ID<input name="onu_id" required type="number" min="1" max="128"></label>
    </div>${error}<footer class="form-footer"><button type="submit" class="primary">${icon('eye',17)}Gerar backup e prévia</button></footer></form>
    <div id="replace-job" role="status" aria-live="polite"></div>
    <div id="replacement"></div><div id="replacements">Carregando…</div></section>`
}

/** @param {Replacement} op */
export function replacementView(op) {
  const b = op.backup, open = ['partial','uncertain'].includes(op.state), done = op.result.verification
  const restore = [...op.commands.register, ...op.commands.service]
  const confirm = op.state==='preview' || open
  return html`<div class="preview replace"><div class="section-head"><h3>${b.serial} · ${b.pon}:${b.onu_id}</h3>${stateBadge(op.state)}</div>
    <dl class="facts">${[['Nome',b.name],['Modelo',b.model],['Template',b.template],['VLAN',`${b.vlan} (user ${b.user_vlan})`],
      ['Upload',b.upload],['Download',b.download],['Estado no backup',b.gpon_state],
      ['Rx no backup',Number.isFinite(b.onu_rx)?`${number(b.onu_rx)} dBm`:'—']].map(([k,v])=>html`<div><small>${k}</small><strong>${v}</strong></div>`)}</dl>
    ${op.result.message ? html`<p class="info">${op.result.message}</p>` : null}
    <h4>Backup da configuração original (${date(b.taken_at)})</h4>
    <pre>${[b.registration,`interface gpon-onu_${b.pon}:${b.onu_id}`,...b.interface.map(l=>' '+l),`pon-onu-mng gpon-onu_${b.pon}:${b.onu_id}`,...b.omci.map(l=>' '+l)].join('\n')}</pre>
    <h4>1. Desautorização</h4><pre class="danger">${op.commands.deprovision.join('\n')}</pre>
    <h4>2. Descoberta</h4><p class="sub">A mesma execução espera o serial reaparecer como pendente na porta ${b.pon} (até 2 minutos) antes de recadastrar.</p>
    <h4>3. Reautorização</h4><pre>${restore.join('\n')}</pre>
    <p class="sub">Sem <code>write</code>. Outra ONU da porta mudando durante a operação interrompe tudo.</p>
    ${confirm ? html`<form id="replace-approve-form" method="post" class="confirm">
      <h4>${open ? 'Confirmar retomada da restauração' : 'Confirmação administrativa'}</h4><div class="fields">
        <label>Digite o serial<input name="serial" required autocomplete="off" spellcheck="false"></label>
        <label>Digite o ONU ID<input name="onu_id" required type="number" min="1" max="128"></label>
        <label>Sua senha do painel<input name="password" type="password" required maxlength="128" autocomplete="current-password"></label></div>
      <label class="check"><input type="checkbox" name="accept_outage" required>O cliente pode ficar sem conexão e há alguém no local.</label>
      ${error}<footer class="form-footer">${op.state==='preview' ? html`<button type="button" data-action="replace-cancel">Cancelar prévia</button>` : null}
        <button type="submit" class="primary">${icon('check',17)}${open?'Confirmar retomada':'Confirmar operação'}</button></footer></form>` : null}
    ${['approved','recovery'].includes(op.state) ? html`<div class="confirm">
      <p>${op.released ? `Liberação temporária ativa até ${date(new Date(op.release_until*1000).toISOString())}.`
        : 'Falta a liberação temporária, criada somente no servidor (uso único, este equipamento, 10 minutos):'}</p>
      ${op.released ? null : html`<pre>docker compose exec panel python -m premium release ${op.op_id}</pre>`}
      <footer class="form-footer"><button type="button" data-action="replace-cancel">Cancelar</button>
        <button type="button" data-action="replace-open">Atualizar</button>
        ${op.executable ? html`<button type="button" class="primary" data-action="replace-run">${op.simulated ? 'Executar no simulador' : 'Desautorizar e reautorizar'}</button>`
          : html`<p class="info">${icon('lock',16)} Execução bloqueada por READ_ONLY=true.</p>`}</footer></div>` : null}
    ${done && op.state==='completed' ? html`<p class="info">Configuração igual ao backup. GPON ${done.gpon_state}. Rx ${Number.isFinite(done.onu_rx)?`${number(done.onu_rx)} dBm`:'sem leitura'}. Internet do cliente não verificada.</p>` : null}
    ${op.result.preservation ? op.result.preservation.changed
      ? html`<p class="warnings">Atenção: ${op.result.preservation.changed} alteração(ões) fora do alvo: ${op.result.preservation.others.join(', ')}.</p>`
      : html`<p class="info">Demais ONUs: ${op.result.preservation.preserved} cadastros sem alteração (${date(op.result.preservation.at)}).</p>` : null}
    ${op.result.reconciliation ? html`<p class="info">Última leitura: ${situations[op.result.reconciliation.situation] ?? op.result.reconciliation.situation} (${date(op.result.reconciliation.at)}).</p>` : null}
    ${['completed','partial','uncertain'].includes(op.state) ? html`<button type="button" data-action="replace-check">Conferir por leitura</button>` : null}
    ${open ? html`<p class="warnings">O cliente pode estar sem conexão. Nada é repetido automaticamente.</p>` : null}
    ${open && op.result.reconciliation ? html`<form id="replace-resolve-form" method="post" class="inline">
      <label>O que foi conferido e corrigido<input name="note" required minlength="8" maxlength="200" autocomplete="off"></label>
      <button type="submit" class="small">Encerrar pendência</button>${error}</form>` : null}
    <h4>Auditoria</h4><div class="table-scroll"><table aria-label="Auditoria do reprovisionamento">
      <thead><tr>${['Quando','Quem','Passo','Resultado','Detalhe'].map(t=>html`<th>${t}</th>`)}</tr></thead>
      <tbody>${op.events.map(e=>html`<tr><td>${date(e.at)}</td><td>${e.actor}</td><td>${e.step}</td><td>${e.outcome}</td><td>${e.detail}</td></tr>`)}</tbody></table></div>
  </div>`
}

const jobKinds = { backup:'Gerando backup e prévia', confirm:'Conferindo na OLT antes de confirmar', check:'Conferindo a situação na OLT',
  execute:'Executando o reprovisionamento. Não desligue a ONU', authorize:'Autorizando a ONU' }

/** @param {ReplaceJob} job */
export function jobView(job) {
  if (!job) return null
  if (job.state==='failed') return html`<p class="error" role="alert">${job.error}</p>`
  if (job.state!=='running') return null
  return html`<div class="info job"><strong>${jobKinds[job.kind] ?? 'Lendo a OLT'}</strong>
    ${job.total ? html`<progress max="${job.total}" value="${job.done}" aria-label="Progresso da leitura"></progress>`
      : html`<progress aria-label="Progresso da leitura"></progress>`}
    <span>${job.step}${job.total ? ` · ${job.done} de ${job.total}` : ''} · ${job.seconds} s</span>
    <small>A operação continua no servidor. Não é preciso repetir o pedido, mesmo que a página seja recarregada.</small></div>`
}

/** @param {ReplacementSummary[]} items */
export const replacementsList = items => items.length ? html`<div class="table-scroll"><table aria-label="Reprovisionamentos">
  <thead><tr>${['Criado','Serial','Porta','ID','Situação','Autor',''].map(t=>html`<th>${t}</th>`)}</tr></thead>
  <tbody>${items.map(o=>html`<tr><td>${date(o.created_at)}</td><td><code>${o.serial}</code></td><td>${o.pon}</td><td>${o.onu_id}</td>
    <td>${stateBadge(o.state)}</td><td>${o.actor}</td>
    <td><button type="button" class="small" data-action="replace-show" data-op="${o.op_id}">Abrir</button></td></tr>`)}</tbody></table></div>`
  : empty('Nenhum reprovisionamento preparado.','provision')
