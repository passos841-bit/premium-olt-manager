import { html, brand, icon, iconButton, option, themeButton, empty } from './ui.js'
import { canSimulate, roles } from './pages.js'
/** @import { Device, Onu, Pending, Plan, Simulation } from './types' */

const error = html`<p class="error" role="alert" hidden></p>`
const submit = (label, picture='check') => html`<button class="primary" type="submit">${icon(picture,17)}${label}</button>`
const finish = label => html`${error}<footer class="form-footer"><button type="button" data-action="close">Cancelar</button>${submit(label)}</footer>`
const input = (name, title, value='', attrs=null) => html`<label>${title}<input name="${name}" required value="${value}" ${attrs}></label>`
const numeric = (name,title,value,min,max,step=1) => input(name,title,value,html`type="number" min="${min}" max="${max}" step="${step}"`)
const select = (name,title,entries,placeholder='Selecione…') => html`<label>${title}<select name="${name}" required>
  ${option('',entries.length ? placeholder : 'Sem opções disponíveis','')}
  ${entries.map(([v,t])=>option(v,t))}</select></label>`

function fiber() {
  return html`<svg viewBox="0 0 590 350" class="fiber" role="img" aria-label="Ilustração de uma rede óptica ramificada">
    <defs>
      <linearGradient id="ray"><stop stop-color="#9afbe9"/><stop offset="1" stop-color="#568bfc"/></linearGradient>
      <pattern id="mesh" width="20" height="20" patternUnits="userSpaceOnUse"><circle cx="2" cy="2" r="1" fill="#598098" opacity=".45"/></pattern>
    </defs>
    <rect width="590" height="350" fill="url(#mesh)"/>
    ${[0,1,2].map(i=>html`<g stroke="url(#ray)" fill="none">
      <path d="M63 175 C142 175 147 ${65+110*i} 232 ${65+110*i}" stroke-width="2"/>
      ${[-1,0,1].map(j=>html`<path d="M232 ${65+110*i} C315 ${65+110*i} 309 ${65+110*i+j*31} 433 ${65+110*i+j*31} l31 0.1" stroke-width="1.5"/><circle cx="473" cy="${65+110*i+j*31}" r="4" fill="#79a6ff"/>`)}
      <rect x="212" y="${46+110*i}" width="40" height="38" rx="10" fill="#102740"/>
      <path d="M222 ${65+110*i}h20m-20 -5h20m-20 10h20" stroke="#6bdfed" stroke-width="2"/>
    </g>`)}
    <circle cx="63" cy="175" r="43" fill="#235d7d" opacity=".4"/>
    <circle cx="63" cy="175" r="30" fill="#113449" stroke="#65e3e5" stroke-width="1.5"/>
    <path d="M46 164h34v8H46zM46 178h34v8H46zM51 168h5m-5 14h5" stroke="#7fecee" stroke-width="2" fill="none"/>
  </svg>`
}
export function login() {
  return html`<main id="login">
    <section class="welcome">${brand}
      <div>${fiber()}<p class="eyebrow">Infraestrutura GPON</p><h1>Uma visão de toda<br>a sua rede óptica.</h1></div>
      <p class="caption">Inventário &nbsp; / &nbsp; Monitoramento &nbsp; / &nbsp; Diagnóstico</p>
    </section>
    <section class="access">
      <div class="access-brand">${brand}${themeButton()}</div>
      <form id="login-form" method="post">
        <div class="lock">${icon('lock',24)}</div>
        <h2>Acesse o painel</h2><p>Use sua conta do PREMIUM OLT MANAGER.</p>
        <label>Usuário<input name="username" required autocomplete="username" maxlength="48" autocapitalize="none" spellcheck="false" autofocus></label>
        <label for="login-password">Senha</label>
        <span class="secret"><input type="password" id="login-password" required maxlength="128" autocomplete="current-password" name="password">${iconButton('reveal','Mostrar senha','eye')}</span>
        ${error}
        <button type="submit" class="primary">Entrar no painel ${icon('arrow')}</button>
        <small>${icon('audit',16)} OLT protegida em modo somente leitura</small>
      </form>
    </section>
  </main>`
}

export function newUser() {
  return html`<form id="users-form" method="post" class="form">
    ${input('username','Usuário','',html`autocomplete="off" minlength="3" maxlength="48" pattern="[a-zA-Z0-9_.\\-]{3,48}"`)}
    ${input('password','Senha (14 a 128 caracteres)','',html`type="password" autocomplete="new-password" minlength="14" maxlength="128"`)}
    ${select('role','Função',Object.entries(roles).reverse())}
    ${finish('Criar usuário')}
  </form>`
}
export function disableUser(username) {
  return html`<form id="disable-form" method="post"><p>Desativar o acesso de <strong>${username}</strong> e encerrar todas as suas sessões?</p>
  <input type="hidden" name="username" value="${username}">${finish('Desativar acesso')}</form>`
}
/** @param {Partial<Device>} olt */
export function oltForm(olt={}) {
  const fixed = olt.id ? 'readonly' : ''
  return html`<form id="olts-form" method="post">
    <p class="sub">ZTE C300 · SSH com verificação de chave. Cadastre as credenciais diretamente no servidor.</p>
    <div class="fields">
      ${input('id','Identificador',olt.id,html`pattern="[a-z][a-z0-9\\-]{1,31}" maxlength="32" ${olt.id?'readonly':''}`)}
      ${input('name','Nome',olt.name,html`maxlength="80" ${olt.id==='amaro'?'readonly':''}`)}
      ${input('host','Endereço IPv4',olt.host,html`maxlength="15" ${fixed}`)}
      ${input('ssh_port','Porta SSH',olt.ssh_port ?? 22,html`type="number" min="1" max="65535" ${fixed}`)}
      ${input('username','Usuário SSH',olt.username,html`autocomplete="off" maxlength="32" ${fixed}`)}
      ${input('fingerprint','Chave do servidor (SHA256)',olt.fingerprint,html`pattern="SHA256:[a-zA-Z0-9+\\/]{43}" ${fixed}`)}
      ${numeric('timeout','Timeout (s)',olt.timeout ?? 10,3,60)}
      ${numeric('interval','Atualização do estado (s)',olt.interval ?? 900,300,86400)}
      ${numeric('optical_interval','Coleta óptica e detalhes (s)',olt.optical_interval ?? 1800,600,86400)}
      ${numeric('max_onus','ONUs por porta',olt.max_onus ?? 128,1,128)}
      ${input('optical_class','Classe óptica',olt.optical_class,html`maxlength="40"`)}
      ${numeric('rx_limit','Limiar ONU Rx (dBm)',olt.rx_limit ?? '',-45,0,.1)}
      ${numeric('delta_limit','Queda para alerta (dB)',olt.delta_limit ?? '',.5,30,.1)}
      <label class="check"><input type="checkbox" name="legacy" ${olt.legacy?'checked':''} ${fixed?'disabled':''}>Compatibilidade legada</label>
      <label class="check"><input type="checkbox" name="enabled" ${olt.enabled?'checked':''}>Ativar coleta de leitura</label>
    </div>
    ${finish('Salvar OLT')}
  </form>`
}
export function oltBody(form) {
  const fields = form.elements
  const body = Object.fromEntries(new FormData(form))
  for (const key of ['ssh_port','timeout','interval','optical_interval','max_onus','rx_limit','delta_limit']) body[key] = Number(body[key])
  return {...body, legacy:fields.legacy.checked, enabled:fields.enabled.checked, manufacturer:'ZTE', model:'C300', driver:'zte-c300'}
}

export const pendingKey = row => [row.olt_id,row.pon,row.serial].join(':')
export function provision(data,user,chosen='') {
  if (!canSimulate(user)) return empty('Apenas operadores e administradores podem simular provisionamento.','lock')
  const pending = data.pending.filter(r=>data.olts.some(o=>o.id===r.olt_id && o.status==='online'))
  if (!pending.length) return html`<section class="card">${empty('Nenhuma ONU pendente em OLTs com coleta válida.','pending')}</section>`
  const selected = pending.find(p=>pendingKey(p)===chosen)
  return html`<section class="card setup"><div class="section-head"><h2>Simular autorização</h2>${icon('lock')}</div>
    <p class="sub">O simulador valida o plano e reserva o ID por cinco minutos. Nenhum comando é enviado à OLT.</p>
    <label>ONU não autorizada<select id="pending">
      ${option('','Selecione o serial e a porta',chosen)}
      ${pending.map(p=>option(pendingKey(p),`${p.serial} · ${p.olt} · ${p.pon}`,chosen))}
    </select></label>
    <div id="plan">${selected ? 'Consultando IDs disponíveis…' : null}</div>
  </section>`
}
export function planForm(data,row,ids) {
  if (!ids.length) return empty('Nenhum ID disponível nesta porta.','alert')
  const local = key => data[key].filter(r=>r.olt_id===row.olt_id)
  const byName = row => [row.name,row.name]
  const profiles = dir=>local('profiles').filter(p=>p.direction===dir).map(byName)
  return html`<form id="simulate-form" method="post">
    <div class="fields">
      ${select('model','Tipo configurado',local('models').map(byName))}
      ${select('template','Template',data.templates.map(t=>[t.id,t.name+' · '+t.id]))}
    </div>
    <div class="info" id="suggestions">Escolha o tipo configurado para ver combinações já utilizadas nesta OLT.</div>
    <div class="fields">
      ${input('name','Nome do cliente','',html`maxlength="64"`)}
      <label>Descrição<input name="description" maxlength="128" placeholder="none"></label>
      ${select('vlan','VLAN de rede',local('vlans').filter(v=>v.configured).map(v=>[v.vlan,v.vlan]))}
      ${numeric('user_vlan','User VLAN','',1,4094)}
      ${select('upload','Perfil de upload',profiles('up'))}
      ${select('download','Perfil de download',profiles('down'))}
      <label>ONU ID disponível<select name="onu_id" required>${ids.map(id=>option(id,id,ids[0]))}</select></label>
    </div>
    <p class="sub">No nome e na descrição, espaços viram sublinhados e os acentos são removidos.</p>
    <label class="check"><input required type="checkbox">Conferi o modelo, o template, os perfis e as VLANs.</label>
    ${error}<footer class="form-footer">${submit('Simular e gerar prévia','eye')}</footer>
  </form>`
}

/** @param {Onu[]} onus @param {Pending} row @param {string} model */
export function suggest(onus, row, model) {
  const stats = new Map()
  const compatible = onus.filter(o=>o.olt_id===row.olt_id && !o.stale && o.model===model && o.template && o.upload && o.download)
  const local = compatible.filter(o=>o.pon===row.pon)
  for (const o of local.length ? local : compatible) {
    const key = [o.template,o.upload,o.download].join(' · ')
    stats.set(key, (stats.get(key)||0)+1)
  }
  if (!stats.size) return 'Nenhuma combinação completa observada para este tipo. Verifique a compatibilidade antes de simular.'
  return html`<strong>Combinações observadas ${local.length ? 'nesta porta' : 'em outras portas desta OLT'}</strong>
    ${[...stats].sort((a,b)=>b[1]-a[1]).slice(0,4).map(([key,n])=>html`<div>${key} (${n})</div>`)}`
}
/** @param {Pending} row @param {Record<string,string> & Pick<Plan,'template'>} fields @returns {Plan} */
export function planBody(row, fields) {
  const normalize = text=>text.trim().normalize('NFD').replace(/[\u0300-\u036f]/g,'').replace(/ +/g,'_')
  const {olt_id,serial,rack,pon} = row
  const [shelf,slot] = pon.split('/').map(Number)
  return {olt_id,serial,rack,pon,shelf,slot,onu_id:Number(fields.onu_id), model:fields.model,template:fields.template,
    name:normalize(fields.name),description:normalize(fields.description)||'none',
    upload:fields.upload,download:fields.download,vlan:Number(fields.vlan),user_vlan:Number(fields.user_vlan)}
}
/** @param {Simulation} result */
export const preview = result => html`<div class="preview">
  <h3>Prévia da simulação</h3><p>${result.message}</p>
  <pre>${result.commands.join('\n')}</pre>
  <p class="info">${icon('lock',16)} Execução bloqueada. Nenhuma alteração foi feita na OLT.</p>
  <button type="button" data-action="restart">Nova simulação</button>
</div>`
