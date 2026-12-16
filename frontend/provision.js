import { html, icon, option, empty, badge, date, number } from './ui.js'
import { canSimulate, admin } from './pages.js'
import { maintenance } from './maintenance.js'
/** @import { Pending, Plan, Options, Operation, OperationSummary } from './types' */

const error = html`<p class="error" role="alert" hidden></p>`
export const pendingKey = row => [row.olt_id,row.pon,row.serial].join(':')
export const states = {
  preview:['Prévia','violet'], approved:['Confirmada, não executada','amber'], executing:['Em execução','amber'],
  authorized:['Autorizada','green'], failed:['Recusada sem alterações','amber'], partial:['Falha parcial','red'],
  uncertain:['Resultado incerto','red'], rejected:['Rejeitada','red'], cancelled:['Cancelada',''], expired:['Expirada',''],
  resolved:['Encerrada manualmente','']
}
const stateBadge = s => badge(states[s]?.[0] ?? s, states[s]?.[1] ?? '')

export function provision(data,user,chosen='') {
  if (!canSimulate(user)) return empty('Apenas operadores e administradores podem preparar autorizações.','lock')
  const online = data.olts.filter(o=>o.status==='online')
  return html`<p class="info">${icon('lock',16)} ${data.simulated
      ? 'Laboratório: a execução acontece somente no simulador.'
      : data.read_only===false ? 'ESCRITA HABILITADA somente para a ONU de teste autorizada no servidor.'
      : 'READ_ONLY=true: é possível preparar e confirmar, mas nenhuma configuração é enviada à OLT.'}</p>
  <section class="card setup"><div class="section-head"><h2>ONUs não autorizadas</h2>
      <div>${online.map(o=>html`<button type="button" class="small" data-action="discover" data-olt="${o.id}">Buscar agora · ${o.name}</button>`)}</div></div>
    ${data.pending.length ? html`<div class="table-scroll"><table aria-label="ONUs não autorizadas">
      <thead><tr>${['Serial','OLT','Slot','Porta GPON','Vista desde','Última vez','Situação',''].map(t=>html`<th>${t}</th>`)}</tr></thead>
      <tbody>${data.pending.map(p=>{ const key=pendingKey(p); return html`<tr aria-selected="${key===chosen}">
        <td><code>${p.serial}</code></td><td>${p.olt}</td><td>${p.shelf ? `${p.shelf}/${p.slot}` : '—'}</td><td>${p.pon}</td>
        <td>${date(p.first_seen)}</td><td>${date(p.last_seen)}</td>
        <td>${p.registered ? badge('Serial já cadastrado','red') : p.stale ? badge('Desatualizada','amber') : badge('Aguardando','amber')}</td>
        <td>${p.registered || p.stale ? null : html`<button type="button" class="small" data-action="pick" data-key="${key}">Autorizar</button>`}</td></tr>`})}</tbody>
    </table></div>` : empty('Nenhuma ONU aguardando autorização na última coleta.','pending')}
  </section>
  <div id="plan"></div>
  <section class="card setup"><div class="section-head"><h2>Autorizações recentes</h2></div><div id="operations">Carregando…</div></section>
  ${maintenance(data,user)}`
}

const field = (title,control,hint=null) => html`<label>${title}${control}${hint ? html`<small class="hint">${hint}</small>` : null}</label>`
const select = (name,entries) => html`<select name="${name}" required>
  ${option('',entries.length ? 'Selecione…' : 'Sem opções disponíveis','')}${entries.map(([v,t])=>option(v,t))}</select>`

/** Combinações já em uso para o modelo escolhido. Aplicar é sempre um clique do operador.
 * @param {Options} options @param {string} model */
export function suggest(options, model) {
  const found = options.models.find(m=>m.name===model)
  if (!found) return 'Escolha o modelo para ver as combinações já utilizadas nesta OLT.'
  if (!found.combos.length) return 'Nenhuma combinação completa observada para este modelo. Confira a compatibilidade antes de continuar.'
  return html`<strong>Combinações em uso com ${model} (${found.on_port} nesta porta, ${found.on_olt} na OLT)</strong>
    ${found.combos.map((c,i)=>html`<div class="combo"><span>${c.template} · VLAN ${c.vlan} (user ${c.user_vlan}) · ${c.upload} / ${c.download} · ${c.count} ONU${c.count===1?'':'s'}</span>
      <button type="button" class="small" data-action="use-combo" data-model="${model}" data-combo="${i}">Usar</button></div>`)}`
}

/** @param {Pending} row @param {Options} options @param {{id:string,name:string,description:string}[]} templates */
export function planForm(row,options,templates) {
  if (!options.ids.length) return html`<section class="card">${empty('Nenhum ID disponível nesta porta.','alert')}</section>`
  const models = options.models.map(m=>[m.name, m.on_olt ? `${m.name} · ${m.on_port} nesta porta, ${m.on_olt} na OLT` : `${m.name} · sem ONUs`])
  const profiles = list => list.map(p=>[p.name,`${p.name} · ${p.count} em uso`])
  return html`<section class="card setup"><div class="section-head"><h2>Nova autorização</h2></div>
    <dl class="facts"><div><small>Serial</small><strong><code>${row.serial}</code></strong></div><div><small>OLT</small><strong>${row.olt}</strong></div>
      <div><small>Slot</small><strong>${row.shelf}/${row.slot}</strong></div><div><small>Porta GPON</small><strong>${row.pon}</strong></div></dl>
    <form id="draft-form" method="post">
      <div class="fields">
        ${field('Modelo (escolha manual)',select('model',models),'O prefixo do serial não identifica o equipamento.')}
        ${field('Template',select('template',templates.map(t=>[t.id,t.name+' · '+t.id])))}
      </div>
      <div class="info" id="suggestions">${suggest(options,'')}</div>
      <div class="fields">
        ${field('Nome do cliente',html`<input name="name" required maxlength="64" autocomplete="off">`,'Espaços viram sublinhados e acentos são removidos.')}
        ${field('Descrição',html`<input name="description" maxlength="128" placeholder="none" autocomplete="off">`)}
        ${field('VLAN de rede',select('vlan',options.vlans.map(v=>[v.vlan,
            `${v.vlan} · ${v.count} ONU${v.count===1?'':'s'}${v.templates.length?' · '+v.templates.join(', '):''}`])),
          'Associações observadas nas ONUs já lidas.')}
        ${field('User VLAN',html`<input name="user_vlan" required type="number" min="1" max="4094">`)}
        ${field('Perfil de upload',select('upload',profiles(options.upload)))}
        ${field('Perfil de download',select('download',profiles(options.download)))}
        ${field('ONU ID disponível',html`<select name="onu_id" required>${options.ids.map(id=>option(id,id,options.ids[0]))}</select>`,
          'O menor livre vem selecionado. É conferido de novo antes de qualquer envio.')}
      </div>
      ${error}<footer class="form-footer"><button type="button" data-action="discard">Cancelar</button>
        <button type="submit" class="primary">${icon('eye',17)}Gerar prévia</button></footer>
    </form></section>`
}

/** @param {Pending} row @param {Record<string,string> & Pick<Plan,'template'>} fields @returns {Plan} */
export function planBody(row, fields) {
  const normalize = text=>text.trim().normalize('NFD').replace(/[̀-ͯ]/g,'').replace(/ +/g,'_')
  const {olt_id,serial,rack,pon} = row
  const [shelf,slot] = pon.split('/').map(Number)
  return {olt_id,serial,rack,pon,shelf,slot,onu_id:Number(fields.onu_id), model:fields.model,template:fields.template,
    name:normalize(fields.name),description:normalize(fields.description)||'none',
    upload:fields.upload,download:fields.download,vlan:Number(fields.vlan),user_vlan:Number(fields.user_vlan)}
}

const check = (title, done, detail) => html`<li>${badge(done===true?'Sim':done===false?'Não':'Não verificado', done===true?'green':done===false?'red':'amber')}
  <div><strong>${title}</strong><small>${detail}</small></div></li>`

/** Autorizada, operando e navegando são três conclusões diferentes. */
export function verification(result, attested) {
  if (!result) return null
  const rx = result.onu_rx
  return html`<h3>Verificação após a autorização</h3><ul class="checks">
    ${check('ONU autorizada na OLT', result.checked===false ? null : result.registered && result.configured && result.template,
      result.registered ? (result.configured && result.template ? 'Cadastro, serviço e OMCI conferem com o plano.' : 'Cadastrada, mas a configuração não confere.') : 'Não localizada com este serial no ID aprovado.')}
    ${check('Estado GPON em operação', result.gpon_state==='unknown' ? null : result.gpon_state==='working', result.gpon_state)}
    ${check('Potência óptica lida', Number.isFinite(rx) ? true : null, Number.isFinite(rx) ? `${number(rx)} dBm` : 'Sem leitura.')}
    ${check('Internet do cliente funcionando', null, attested
      ? `O painel não mede. Atestado por ${attested.by} em ${date(attested.at)}: ${attested.note}`
      : 'O painel não mede PPPoE, DHCP nem navegação. ONU autorizada não significa cliente navegando.')}
  </ul>`
}

const noteForm = (id,label,button) => html`<form id="${id}-form" method="post" class="inline">
  <label>${label}<input name="note" required minlength="8" maxlength="200" autocomplete="off"></label>
  <button type="submit" class="small">${button}</button>${error}</form>`

/** @param {Operation} op */
export function operationView(op, user) {
  const p = op.plan
  const rows = [['Serial',p.serial],['Porta GPON',p.pon],['ONU ID',p.onu_id],['Modelo',p.model],['Template',p.template],
    ['Nome',p.name],['Descrição',p.description],['VLAN de rede',p.vlan],['User VLAN',p.user_vlan],['Upload',p.upload],['Download',p.download]]
  const open = ['partial','uncertain'].includes(op.state)
  return html`<section class="card setup preview"><div class="section-head"><h2>Autorização ${p.serial}</h2>${stateBadge(op.state)}</div>
    <dl class="facts">${rows.map(([k,v])=>html`<div><small>${k}</small><strong>${v}</strong></div>`)}</dl>
    ${op.warnings.length ? html`<div class="warnings" role="alert"><strong>Confira antes de confirmar</strong><ul>${op.warnings.map(w=>html`<li>${w}</li>`)}</ul></div>` : null}
    ${op.result.message ? html`<p class="info">${op.result.message}</p>` : null}
    <h3>Comandos ZTE, na ordem de envio</h3>
    <p class="sub">1. Cadastro da ONU</p><pre>${op.register_commands.join('\n')}</pre>
    <p class="sub">2. Serviço, somente depois de ler que o ID pertence à ONU nova e está vazio</p><pre>${op.service_commands.join('\n')}</pre>
    <p class="sub">Sem <code>write</code>: a configuração não é gravada na memória da OLT por este fluxo.</p>
    ${op.state==='preview' ? (admin(user) ? html`<form id="approve-form" method="post" class="confirm">
        <h3>Confirmação administrativa</h3>
        <div class="fields">
          <label>Digite o serial para confirmar<input name="serial" required autocomplete="off" spellcheck="false"></label>
          <label>Sua senha do painel<input name="password" type="password" required maxlength="128" autocomplete="current-password"></label>
        </div>
        ${op.warnings.length ? html`<label class="check"><input type="checkbox" name="accept_warnings" required>Li os avisos acima.</label>` : null}
        <label class="check"><input type="checkbox" required>Conferi porta, ID, modelo, template, VLANs e perfis.</label>
        ${error}<footer class="form-footer"><button type="button" data-action="cancel-op">Cancelar prévia</button>
          <button type="submit" class="primary">${icon('check',17)}Confirmar operação</button></footer></form>`
      : html`<p class="info">A confirmação precisa ser feita por um administrador. A prévia expira em 5 minutos.</p>
        <button type="button" data-action="cancel-op">Cancelar prévia</button>`) : null}
    ${op.state==='approved' ? html`<div class="confirm">
      <p>${op.released ? `Liberação temporária ativa até ${date(new Date(op.release_until*1000).toISOString())}.`
        : 'Para executar falta a liberação temporária, criada somente no servidor (uso único, este equipamento, 10 minutos):'}</p>
      ${op.released ? null : html`<pre>docker compose exec panel python -m premium release ${op.op_id}</pre>`}
      <footer class="form-footer"><button type="button" data-action="cancel-op">Cancelar</button>
        <button type="button" data-action="open-op" data-op="${op.op_id}">Atualizar</button>
        ${!op.executable ? html`<p class="info">${icon('lock',16)} Execução bloqueada por READ_ONLY=true. Nenhuma alteração foi feita na OLT.</p>`
          : admin(user) ? html`<button type="button" class="primary" data-action="run-op">Executar no simulador</button>` : null}</footer></div>` : null}
    <div id="plan-job" role="status" aria-live="polite"></div>
    ${verification(op.state==='authorized' ? op.result.verification : op.result.reconciliation, op.result.internet_attested)}
    ${['authorized','partial','uncertain'].includes(op.state) ? html`<button type="button" data-action="check-op">${open?'Reconciliar por leitura':'Verificar novamente'}</button>` : null}
    ${open ? html`<p class="warnings">Nada é repetido ou desfeito automaticamente. ID e serial seguem bloqueados até a resolução manual.</p>` : null}
    ${open && admin(user) && op.result.reconciliation ? noteForm('resolve','O que foi conferido e corrigido','Encerrar pendência') : null}
    ${op.state==='authorized' && admin(user) && !op.result.internet_attested ? noteForm('attest','Como o acesso do cliente foi conferido','Registrar conferência') : null}
    <h3>Auditoria da operação</h3>
    <div class="table-scroll"><table aria-label="Auditoria"><thead><tr>${['Quando','Quem','Passo','Resultado','Detalhe'].map(t=>html`<th>${t}</th>`)}</tr></thead>
      <tbody>${op.events.map(e=>html`<tr><td>${date(e.at)}</td><td>${e.actor}</td><td>${e.step}</td><td>${e.outcome}</td><td>${e.detail}</td></tr>`)}</tbody></table></div>
  </section>`
}

/** @param {OperationSummary[]} items */
export const operationsList = items => items.length ? html`<div class="table-scroll"><table aria-label="Autorizações recentes">
  <thead><tr>${['Criada','Serial','Porta','ID','Situação','Autor','Confirmada por',''].map(t=>html`<th>${t}</th>`)}</tr></thead>
  <tbody>${items.map(o=>html`<tr><td>${date(o.created_at)}</td><td><code>${o.serial}</code></td><td>${o.pon}</td><td>${o.onu_id}</td>
    <td>${stateBadge(o.state)}</td><td>${o.actor}</td><td>${o.approver || '—'}</td>
    <td><button type="button" class="small" data-action="open-op" data-op="${o.op_id}">Abrir</button></td></tr>`)}</tbody></table></div>`
  : empty('Nenhuma autorização preparada.','provision')
