import { html, icon, badge, date, empty, number } from './ui.js'
import { admin } from './pages.js'
/** @import { Replacement, ReplacementSummary, ReplaceJob } from './types' */

const error = html`<p class="error" role="alert" hidden></p>`
export const replaceStates = {
  preview:['Aguardando confirmação','violet'], approved:['Aguardando confirmação','amber'], executing:['Em execução','amber'],
  completed:['Concluída','green'], failed:['Recusada sem alterações','amber'], partial:['Pendente: retomar','red'],
  uncertain:['Resultado incerto','red'], recovery:['Pendente: retomar','red'], rejected:['Rejeitada','red'],
  cancelled:['Cancelada',''], expired:['Expirada',''], resolved:['Encerrada manualmente','']
}
const stateBadge = s => badge(replaceStates[s]?.[0] ?? s, replaceStates[s]?.[1] ?? '')
export const kinds = { reprovision:'Reprovisionar', remove:'Excluir ONU', restore:'Restaurar', rename:'Alterar nome',
  speed:'Alterar velocidade', reboot:'Reiniciar' }
const effects = { reprovision:'A ONU é desautorizada, recadastrada e reconfigurada. O cliente fica sem conexão durante a operação. Se a OLT recusar o switchport-bind (63865), o painel para e pede sua confirmação antes de reiniciar a HGU.',
  remove:'Exclusão definitiva: o cadastro sai da OLT e do painel, sem backup e sem restauração. O cliente fica sem conexão até a ONU ser autorizada como nova.',
  restore:'A ONU é recadastrada no mesmo ID com a configuração do backup.',
  rename:'Altera apenas o cadastro. Não interrompe o cliente.',
  speed:'Troca os perfis de upload e download. Pode haver uma breve oscilação.',
  reboot:'O cliente fica sem conexão até a ONU voltar.' }
const situations = { original:'Igual ao backup', removed:'ONU desautorizada', registered_empty:'Cadastrada, sem serviço',
  partial:'Serviço incompleto', foreign:'Outro equipamento ou configuração diferente' }

export function maintenance(data,user) {
  if (!admin(user)) return null
  return html`<section class="card setup"><div class="section-head"><h2>Operações em ONUs autorizadas</h2>
      <a href="#onus">Pesquisar uma ONU</a></div>
    <p class="sub">Para desautorizar, reprovisionar, alterar ou reiniciar, abra a ONU em “ONUs autorizadas”. A desautorização é uma exclusão definitiva: para voltar, autorize como ONU nova.</p>
    <div id="replacements">Carregando…</div></section>`
}

export function onuActions(onu, user) {
  if (!admin(user) || onu.present===false) return null
  const button = (kind,label) => html`<button type="button" class="small" data-action="onu-act" data-kind="${kind}">${label}</button>`
  return html`<div class="onu-actions">${button('live','Consultar e sincronizar')}${button('rename','Alterar nome')}
    ${button('speed','Alterar velocidade')}${button('reboot','Reiniciar')}${button('reprovision','Reprovisionar')}
    ${button('remove','Desautorizar (excluir)')}</div>
  <div id="onu-panel"></div><div id="replace-job" role="status" aria-live="polite"></div><div id="replacement"></div>`
}

export const renameForm = onu => html`<form id="rename-form" method="post" class="confirm"><div class="fields">
  <label>Nome<input name="name" required maxlength="64" value="${onu.name ?? ''}" pattern="[A-Za-z0-9][A-Za-z0-9 _.\-]*"></label>
  <label>Descrição<input name="description" maxlength="128" value="${onu.description ?? ''}" pattern="[A-Za-z0-9 _.\-]*"></label></div>
  ${error}<footer class="form-footer"><button type="submit" class="primary">Preparar alteração</button></footer></form>`

export function speedForm(onu, profiles) {
  const select = (name,label,direction) => html`<label>${label}<select name="${name}" required>
    ${profiles.filter(p=>p.olt_id===onu.olt_id && p.direction===direction)
      .map(p=>html`<option value="${p.name}" ${p.name===onu[name] ? 'selected' : ''}>${p.name}</option>`)}</select></label>`
  return html`<form id="speed-form" method="post" class="confirm"><div class="fields">
    ${select('upload','Perfil de upload','up')}${select('download','Perfil de download','down')}</div>
    ${error}<footer class="form-footer"><button type="submit" class="primary">Preparar alteração</button></footer></form>`
}

export const liveView = r => html`<div class="preview"><p class="info">Lido agora (${date(r.at)}): ${r.state}, OMCC ${r.omcc},
  ONU Rx ${Number.isFinite(r.onu_rx)?`${number(r.onu_rx)} dBm`:'sem leitura'}, OLT Rx ${Number.isFinite(r.olt_rx)?`${number(r.olt_rx)} dBm`:'sem leitura'}.</p>
  <pre>${r.config}</pre></div>`

/** @param {Replacement} op */
export function replacementView(op) {
  const b = op.backup, open = ['partial','uncertain','recovery'].includes(op.state), done = op.result.verification
  const runnable = open || ['preview','approved'].includes(op.state)
  const steps = Object.entries(op.commands).map(([phase,lines])=>html`<h4>${
    {deprovision:'Desautorização',register:'Cadastro',service:'Serviço',change:'Comandos'}[phase]}</h4><pre class="${phase==='deprovision'?'danger':''}">${lines.join('\n')}</pre>`)
  return html`<div class="preview replace"><div class="section-head"><h3>${kinds[op.kind]} · ${b.name} · ${b.serial} · ${b.pon}:${b.onu_id}</h3>${stateBadge(op.state)}</div>
    <p class="info">${effects[op.kind]}</p>
    ${b.definitive || b.light ? null : html`<dl class="facts">${[['Modelo',b.model],['VLAN',`${b.vlan} (user ${b.user_vlan})`],['Upload',b.upload],['Download',b.download],
      ['Estado no backup',b.gpon_state],['Rx no backup',Number.isFinite(b.onu_rx)?`${number(b.onu_rx)} dBm`:'—']]
      .map(([k,v])=>html`<div><small>${k}</small><strong>${v}</strong></div>`)}</dl>`}
    ${op.result.message ? html`<p class="${op.state==='completed'?'info':'warnings'}">${op.result.message}</p>` : null}
    ${b.definitive ? html`<pre class="danger">${op.commands.deprovision.join('\n')}</pre>` : b.light ? html`<pre>${op.commands.change.join('\n')}</pre>` : html`<details><summary>Backup da configuração (${date(b.taken_at)}) e comandos</summary>
      <pre>${[b.registration,`interface gpon-onu_${b.pon}:${b.onu_id}`,...b.interface.map(l=>' '+l),`pon-onu-mng gpon-onu_${b.pon}:${b.onu_id}`,...b.omci.map(l=>' '+l)].join('\n')}</pre>
      ${steps}<p class="sub">Sem <code>write</code>. Outra ONU da porta mudando durante a operação interrompe tudo.</p></details>`}
    ${op.recoverable ? veipPanel(op, runnable) : null}
    ${runnable && !op.np_error ? op.executable ? html`<form id="replace-run-form" method="post" class="confirm">
      <h4>${open ? 'Retomar a operação (envia somente o que falta)' : 'Confirmar e executar'}</h4><div class="fields">
        <label>Digite o serial<input name="serial" required autocomplete="off" spellcheck="false"></label>
        <label>Sua senha do painel<input name="password" type="password" required maxlength="128" autocomplete="current-password"></label></div>
      ${error}<footer class="form-footer">${open ? null : html`<button type="button" data-action="replace-cancel">Cancelar</button>`}
        <button type="submit" class="primary">${icon('check',17)}${open?'Retomar':b.definitive?'Excluir definitivamente':kinds[op.kind]}</button></footer></form>`
      : html`<p class="info">${icon('lock',16)} Sistema em modo somente leitura.</p>` : null}
    ${done && op.state==='completed' && done.gpon_state!=='unknown' ? html`<p class="info">Leitura ao fim da operação (${date(op.updated_at)}): GPON ${done.gpon_state}, ONU Rx ${done.onu_rx>-3 ? 'inválida (descartada)' : Number.isFinite(done.onu_rx)?`${number(done.onu_rx)} dBm`:'sem leitura'}.</p>` : null}
    ${op.result.preservation ? op.result.preservation.changed
      ? html`<p class="warnings">Atenção: ${op.result.preservation.changed} alteração(ões) fora do alvo: ${op.result.preservation.others.join(', ')}.</p>`
      : html`<p class="info">Demais ONUs da porta ${b.pon}: ${op.result.preservation.preserved} cadastros sem alteração.</p>` : null}
    ${op.result.reconciliation ? html`<p class="info">Última leitura: ${situations[op.result.reconciliation.situation] ?? op.result.reconciliation.situation} (${date(op.result.reconciliation.at)}).</p>` : null}
    ${['completed','partial','uncertain'].includes(op.state) ? html`<button type="button" data-action="replace-check">Conferir por leitura</button>` : null}
    ${open && op.result.reconciliation ? html`<form id="replace-resolve-form" method="post" class="inline">
      <label>O que foi conferido e corrigido<input name="note" required minlength="8" maxlength="200" autocomplete="off"></label>
      <button type="submit" class="small">Encerrar pendência</button>${error}</form>` : null}
    <h4>Auditoria</h4><div class="table-scroll"><table aria-label="Auditoria da operação">
      <thead><tr>${['Quando','Quem','Passo','Resultado','Detalhe'].map(t=>html`<th>${t}</th>`)}</tr></thead>
      <tbody>${op.events.map(e=>html`<tr><td>${date(e.at)}</td><td>${e.actor}</td><td>${e.step}</td><td>${e.outcome}</td><td>${e.detail}</td></tr>`)}</tbody></table></div>
  </div>`
}

function veipPanel(op, runnable) {
  const d = op.result.diagnosis
  return html`${op.np_error && runnable ? html`<p class="warnings">A OLT recusou o switchport-bind (63865-GPONRM, Execute error in NP). Repetir o comando não resolve.</p>` : null}
    <button type="button" data-action="veip-diagnose">Diagnosticar VEIP</button>
    ${d ? html`<dl class="facts">${[['GPON',d.state],['OMCC',d.omcc],['VEIP declarada pela HGU',d.veip_number ?? 'não informada'],
      ['Portas Ethernet',d.eth_number ?? '—'],['Equipamento',d.equipment ?? '—'],['Config state (OLT)',d.config_state ?? '—'],
      ['Falta aplicar',d.missing.length ? d.missing.join('; ') : 'nada']].map(([k,v])=>html`<div><small>${k}</small><strong>${v}</strong></div>`)}</dl>
      <p class="sub">Lido em ${date(d.at)}. Nenhuma dessas leituras comprova navegação.</p>` : null}
    ${runnable && op.executable ? html`${op.veip_attempts >= 2 ? html`<p class="warnings">Limite de reinícios atingido: só a conferência, sem novo reboot. Se o switchport-bind ainda faltar, verifique a HGU no local.</p>` : null}<form id="veip-form" method="post" class="confirm">
      <h4>Recuperar VEIP</h4>
      <p class="sub">Reinicia somente esta HGU e envia o que falta durante o reinício. Não desautoriza. O cliente fica sem conexão por alguns minutos.</p>
      <div class="fields"><label>Digite o serial<input name="serial" required autocomplete="off" spellcheck="false"></label>
        <label>Sua senha do painel<input name="password" type="password" required maxlength="128" autocomplete="current-password"></label></div>
      <label class="check"><input type="checkbox" name="accept_reboot" required>Autorizo reiniciar somente esta HGU.</label>
      ${error}<footer class="form-footer"><button type="submit" class="primary">${icon('power',17)}Recuperar VEIP</button></footer></form>` : null}`
}

const jobKinds = { backup:'Conferindo a ONU na OLT', confirm:'Conferindo na OLT antes de confirmar', check:'Conferindo a situação na OLT',
  execute:'Executando na OLT. Não desligue a ONU', authorize:'Autorizando a ONU' }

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
export const replacementsList = items => items.length ? html`<div class="table-scroll"><table aria-label="Operações em ONUs">
  <thead><tr>${['Criada','Operação','Nome','Serial','Porta:ID','Situação','Autor',''].map(t=>html`<th>${t}</th>`)}</tr></thead>
  <tbody>${items.map(o=>html`<tr><td>${date(o.created_at)}</td><td>${kinds[o.kind]}</td><td>${o.name}</td><td><code>${o.serial}</code></td><td>${o.pon}:${o.onu_id}</td>
    <td>${stateBadge(o.state)}</td><td>${o.actor}</td>
    <td><button type="button" class="small" data-action="replace-show" data-op="${o.op_id}">Abrir</button>
    ${o.restorable ? html`<button type="button" class="small" data-action="replace-restore" data-op="${o.op_id}" data-olt="${o.olt_id}" data-serial="${o.serial}" data-pon="${o.pon}" data-onu="${o.onu_id}">Restaurar</button>` : null}</td></tr>`)}</tbody></table></div>`
  : empty('Nenhuma operação ainda.','provision')
