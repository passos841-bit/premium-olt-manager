import { html, icon, iconButton, option, date, badge, empty, number } from './ui.js'
import { lineChart, chronological, periodTabs } from './charts.js'
/** @import { Overview, EventSample } from './types' */

export const groups = {
  'Operação':['dashboard','olts','cards','ports','onus','pending'],
  'Provisionamento':['models','profiles','vlans','templates','provision'],
  'Supervisão':['monitor','alarms','history'],
  'Sistema':['backups','users','audit','settings']
}
export const titles = {
  dashboard:'Dashboard', olts:'OLTs', cards:'Placas', ports:'Portas GPON', onus:'ONUs autorizadas', pending:'ONUs não autorizadas',
  models:'Modelos de ONU', profiles:'Perfis de velocidade', vlans:'VLANs', templates:'Templates', provision:'Provisionamento',
  monitor:'Monitoramento', alarms:'Alarmes', history:'Histórico', backups:'Backups', users:'Usuários', audit:'Auditoria', settings:'Configurações'
}
export const roles = {admin:'Administrador',operator:'Operador',viewer:'Leitura'}
export const needsAdmin = key => ['backups','audit','users'].includes(key)
export const canSimulate = user => ['admin','operator'].includes(user.role)
export const admin = user => user.role==='admin'

const labels = { port:'Porta', first_seen:'Vista desde', last_seen:'Última vez', registered:'Serial já cadastrado',
  olt:'OLT', pon:'Porta GPON', rack:'Rack', shelf:'Shelf', slot:'Slot', admin:'Administrativo', configured:'Configurada', actual:'Real', status:'Estado',
  ports:'Portas', count:'Cadastradas', capacity:'Capacidade', working:'Operacionais', occupancy:'Ocupação', critical:'Sinal crítico', los:'LOS', dying:'DyingGasp',
  serial:'Serial', model:'Modelo', name:'Nome', description:'Descrição', vlan:'VLAN de rede', user_vlan:'User VLAN', used:'Em uso', physical_model:'Modelo físico',
  direction:'Sentido', type:'Tipo', fbw:'FBW', abw:'ABW', mbw:'MBW', sir:'SIR', pir:'PIR', cbs:'CBS', pbs:'PBS', upload:'Upload', download:'Download',
  template:'Template', state:'Estado GPON', omcc:'OMCC', config:'Configuração', last_state:'Último estado', stale:'Desatualizada', onu_id:'ONU ID',
  olt_rx:'OLT Rx (dBm)', onu_rx:'ONU Rx (dBm)', olt_tx:'OLT Tx (dBm)', onu_tx:'ONU Tx (dBm)', up_loss:'Atenuação ↑ (dB)', down_loss:'Atenuação ↓ (dB)',
  updated_at:'Atualização', optical_at:'Medição óptica', signal:'Sinal', at:'Data e hora', kind:'Evento', severity:'Gravidade', message:'Mensagem',
  resolved_at:'Resolução', situation:'Situação', online:'Online', total:'Total', host:'Endereço', driver:'Driver', interval:'Estado (s)', enabled:'Coleta ativa',
  last_sync:'Última sincronização', error:'Falha', id:'Identificador', size:'Bytes', verified:'Verificado', username:'Usuário', role:'Função', active:'Ativo',
  actor:'Responsável', action:'Ação', detail:'Detalhe', rx_limit:'Crítico (dBm)', delta_limit:'Degradação (dB)', optical_class:'Classe óptica', manufacturer:'Fabricante',
  max_onus:'ONUs por porta', optical_interval:'Coleta óptica (s)', last_optical:'Última coleta óptica', timeout:'Timeout (s)', ssh_port:'Porta SSH', syncing:'Sincronizando',
  rx:'ONU Rx (dBm)', rx_at:'Rx lido em', config_at:'Configuração lida em', optical_stale:'Medição desatualizada', mappings:'Serviços (user → rede)'
}
const columns = {
  olts:'name manufacturer model host status enabled syncing last_sync last_optical error',
  cards:'olt rack shelf slot configured actual ports status',
  ports:'olt rack pon admin count capacity occupancy working los dying critical',
  onus:'name serial model olt pon onu_id vlan state rx signal rx_at updated_at',
  pending:'serial olt rack slot port pon first_seen last_seen registered stale',
  models:'name olt count', profiles:'name olt direction type fbw abw mbw sir pir cbs pbs',
  vlans:'vlan olt configured used count', templates:'name id description',
  monitor:'serial olt pon state signal rx rx_at olt_rx onu_tx olt_tx up_loss down_loss optical_at',
  alarms:'at severity situation kind olt pon serial message resolved_at',
  history:'at kind olt pon serial state onu_rx olt_rx online total',
  backups:'name at size verified', users:'username role active', audit:'at actor action detail',
  settings:'name enabled interval optical_interval timeout max_onus optical_class rx_limit delta_limit ssh_port driver',
}
const onuFields = 'name serial model physical_model description olt rack shelf slot pon onu_id user_vlan vlan mappings upload download template admin state last_state omcc config config_at signal stale updated_at olt_rx olt_tx onu_rx onu_tx up_loss down_loss optical_at optical_stale rx rx_at'.split(' ')
const filters = {
  cards:['status'], ports:['admin'], onus:['pon','model','vlan','state','signal'], monitor:['pon','state','signal'],
  pending:['pon'], profiles:['direction'], vlans:['used'], history:['kind','pon'], alarms:['situation','severity','kind'], audit:['actor','action']
}
const explanations = {
  onus:'“Working” indica operação na rede GPON. A sessão PPPoE e a navegação precisam de verificação à parte.',
  monitor:'LOS indica perda de sinal óptico. DyingGasp pode indicar perda de alimentação ou desligamento.',
  profiles:'Taxas em kbps. Os perfis são lidos diretamente da OLT.',
  pending:'A autorização requer uma ONU pendente e uma coleta atualizada.',
  settings:'Os limites ópticos e a frequência de coleta são definidos por OLT. Credenciais SSH são administradas no servidor.',
  templates:'Versões disponíveis para simulação. A seleção precisa ser confirmada pelo operador.',
  backups:'Arquivos locais disponíveis no servidor. A restauração exige acesso administrativo ao servidor.',
  history:'Amostras mais recentes. Consulte o histórico individual pela ficha da ONU.',
  models:'O tipo configurado pode diferir do modelo físico. O prefixo do serial não identifica o equipamento.',
  ports:'Ocupação calculada com a capacidade definida para cada OLT.',
}
const values = {
  online:'Online', offline:'Offline', unknown:'Desconhecido', working:'Working', enabled:'Ativa', disabled:'Desativada', up:'Upload', down:'Download',
  availability:'Disponibilidade', state:'Estado GPON', optical:'Potência', critical:'Crítico', warning:'Atenção', signal:'Sinal', degradation:'Degradação',
  communication:'Comunicação', collection:'Falha de coleta', optical_stale:'Medição óptica indisponível',
  INSERVICE:'Em serviço', NOPOWER:'Sem alimentação', STANDBY:'Em espera', enable:'Habilitada', disable:'Desabilitada'
}
const localized = new Set(['state','status','admin','direction','kind','severity','last_state'])
const tone = value => {
  if (['working','online','INSERVICE','enabled','Resolvido',true].includes(value)) return 'green'
  if (['critical','Crítico','LOS','offline','NOPOWER'].includes(value)) return 'red'
  if (value==='Normal') return 'green'
  if (value==='Não consultado') return 'violet'
  if (['warning','DyingGasp','Desatualizado','Indisponível','Ativo'].includes(value)) return 'amber'
  return ''
}
const signalLabels = {normal:'Normal', critical:'Crítico', not_queried:'Não consultado', unavailable:'Indisponível'}
const blank = x => x===null || x===undefined || x===''
const isOnu = page => ['monitor','onus'].includes(page)
const caption = (page,key) => isOnu(page) && key==='model' ? 'Tipo configurado' : labels[key]
function display(key,v) {
  if (blank(v)) return '—'
  if (typeof v==='boolean') return v ? 'Sim' : 'Não'
  if (['at','updated_at','optical_at','config_at','rx_at','last_sync','last_optical','resolved_at','first_seen','last_seen'].includes(key)) return date(v)
  if (key==='role' && Object.hasOwn(roles,v)) return roles[v]
  if (localized.has(key) && Object.hasOwn(values,v)) return values[v]
  if (typeof v==='number') return ['vlan','user_vlan','ssh_port','onu_id'].includes(key) ? String(v) : number(v)
  return typeof v==='object' ? JSON.stringify(v) : String(v)
}
function cell(key, row) {
  const v = row[key]
  const formatted = display(key, v)
  if (blank(v)) return '—'
  if (['state','status','admin','signal','severity','situation','verified','active','enabled'].includes(key)) return badge(formatted, tone(v))
  if (key==='occupancy') return html`<span class="usage"><progress max="100" value="${parseInt(v,10)}"></progress>${v}</span>`
  if (key==='serial') return html`<code>${formatted}</code>`
  if (['message','name','description','error','detail'].includes(key)) return html`<span class="wrap">${formatted}</span>`
  return formatted
}

/** Une os snapshots à sua OLT sem alterar o objeto de origem.
 * @param {Overview} snapshot
 * @param {string} selected
 */
export function prepare(snapshot, selected='') {
  const data = {}
  data.olts = snapshot.olts.filter(o => !selected || o.id===selected)
  const byId = new Map(data.olts.map(o=>[o.id,o]))
  for (const key of ['cards','ports','models','profiles','vlans','onus','pending','history','alarms']) {
    data[key] = snapshot[key].filter(row => byId.has(row.olt_id) && row.present!==false)
      .map(row=>({...row,olt:byId.get(row.olt_id).name}))
  }
  for (const key of ['backups','templates','users','audit']) data[key] = snapshot[key] || []
  data.settings = data.olts
  data.simulated = snapshot.simulated === true
  data.onus.forEach(o => {
    const olt = byId.get(o.olt_id)
    const [shelf,slot] = o.pon.split('/')
    o.shelf = Number(shelf)
    o.slot = Number(slot)
    o.key = [o.olt_id,o.serial].join(':')
    o.identificador = `${o.pon}:${o.onu_id}`
    o.networkVlans = [...new Set([o.vlan, ...(o.services || []).map(s=>s.vlan)].filter(Number.isInteger))]
    o.mappings = (o.services || []).map(s=>`${s.user_vlan ?? '—'} → ${s.vlan ?? '—'}`).join(', ')
    if (o.stale || olt.status!=='online') {
      o.stale = true
      if (o.state && o.state!=='unknown') o.last_state = o.state
      o.state = 'unknown'
    }
    // A classificação vem do servidor: normal, crítico, ainda não consultado ou indisponível.
    o.rx = Number.isFinite(o.rx_dbm) ? o.rx_dbm : o.onu_rx
    o.signal = o.stale ? 'Indisponível' : signalLabels[o.signal_class] ?? 'Não consultado'
  })
  data.monitor = data.onus
  data.ports.forEach(p => {
    const rows = data.onus.filter(o=>o.olt_id===p.olt_id && o.pon===p.pon)
    p.count = rows.length
    p.capacity = byId.get(p.olt_id).max_onus
    p.occupancy = p.capacity ? Math.round(p.count / p.capacity * 100)+'%' : null
    p.working = rows.filter(o=>o.state==='working').length
    p.los = rows.filter(o=>o.state==='LOS').length
    p.dying = rows.filter(o=>o.state==='DyingGasp').length
    p.critical = rows.filter(o=>o.signal==='Crítico').length
  })
  data.ports.sort((a,b)=>a.olt.localeCompare(b.olt)||a.pon.localeCompare(b.pon,'pt-BR',{numeric:true}))
  data.alarms.forEach(a=>{ a.situation = a.resolved_at ? 'Resolvido' : 'Ativo' })
  data.alarms.sort((a,b)=>chronological(b,a))
  data.history.sort((a,b)=>chronological(b,a))
  data.vlans.forEach(v=>{ v.count = data.onus.filter(o=>o.olt_id===v.olt_id && o.networkVlans.includes(v.vlan)).length })
  data.models.forEach(m=>{ m.count = data.onus.filter(o=>o.olt_id===m.olt_id && o.model===m.name).length })
  return data
}

export const baseQuery = () => ({text:'', filter:{}, page:1, size:20, sort:'', reverse:false})
const norm = x => String(x ?? '').normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase()
const filterVal = v => blank(v) ? '∅' : String(v)
const filterValues = (row,key) => key==='vlan' && row.networkVlans?.length ? row.networkVlans : [row[key]]
export function matching(rows, query) {
  const text = norm(query.text.trim())
  const active = Object.entries(query.filter).filter(([,value])=>value)
  const filtered = rows.filter(row => active.every(([key,v])=>filterValues(row,key).some(item=>filterVal(item)===v))
    && (!text || Object.entries(row).some(([key,v])=>norm(display(key,v)).includes(text))))
  if (query.sort) filtered.sort((a,b) => {
    const left = a[query.sort], right = b[query.sort]
    const cmp = typeof left==='number' && typeof right==='number' ? left-right :
      norm(left).localeCompare(norm(right),'pt-BR',{numeric:true})
    return query.reverse ? -cmp : cmp
  })
  return filtered
}
const tableFields = page => columns[page].split(' ')
export function csvContent(page, rows) {
  const keys = isOnu(page) ? onuFields : tableFields(page)
  const quote = value => {
    const str = String(value ?? '')
    const prefix = typeof value==='string' && /^[\s\u0000-\u001f]*[=+@-]/.test(str) ? "'" : ''
    return '"' + prefix + str.replaceAll('"','""') + '"'
  }
  const lines = [keys.map(k=>caption(page,k)), ...rows.map(r=>keys.map(k=>r[k]))]
  return '\uFEFF' + lines.map(row=>row.map(quote).join(';')).join('\r\n')
}
function actionButtons(page, row, user, index) {
  const action = (name,label) => html`<button type="button" class="small" data-action="${name}" data-index="${index}">${label}</button>`
  switch(page) {
    case 'olts':
    case 'settings':
      return [admin(user) ? action('edit','Editar') : '',
              page==='olts' && canSimulate(user) && row.enabled && !row.syncing ? action('sync','Sincronizar') : '']
    case 'pending': return canSimulate(user) && !row.stale ? action('simulate','Autorizar') : ''
    case 'ports': return action('showPort','ONUs')
    case 'users': return row.active && user.username!==row.username ? action('disable','Desativar') : ''
    case 'monitor':
    case 'onus': return action('details',admin(user) ? 'Gerenciar' : 'Detalhes')
    default: return ''
  }
}

export function results(page, query, rows, user) {
  const fields = tableFields(page)
  const found = matching(rows, query)
  const total = Math.max(1,Math.ceil(found.length/query.size))
  const current = Math.min(total, query.page)
  const offset = (current-1)*query.size
  const subset = found.slice(offset,offset+query.size)
  const buttons = subset.map((r,i)=>actionButtons(page,r,user,i+offset))
  const actions = buttons.some(b=>Array.isArray(b) ? b.some(Boolean) : !!b)
  const layout = html`<div class="table-scroll"><table aria-label="${titles[page]}"><thead>
    <tr>${fields.map(k=>html`<th scope="col" aria-sort="${query.sort===k ? (query.reverse?'descending':'ascending') : 'none'}">
      <button type="button" data-action="sort" data-key="${k}">${caption(page,k)}${query.sort===k ? icon(query.reverse?'down':'up',13) : null}</button></th>`)}
    ${actions ? html`<th scope="col" class="actions">Ações</th>` : null}</tr></thead>
    <tbody>${subset.map((r,i)=>html`<tr>${fields.map(k=>html`<td>${cell(k,r)}</td>`)}
      ${actions ? html`<td class="actions">${buttons[i]}</td>` : null}</tr>`)}
    </tbody></table></div>`
  return html`${subset.length ? layout : empty(rows.length ? 'Nenhum registro corresponde aos filtros.' : 'Nenhum registro disponível.',page)}
    <footer class="pagination">
      <span>${found.length ? offset+1 : 0}–${offset+subset.length} de ${found.length}</span>
      <select id="page-size" aria-label="Linhas por página">${[10,20,50,100].map(n=>option(n,n+' linhas',query.size))}</select>
      <button type="button" class="square" data-action="prev" aria-label="Página anterior" ${current===1?'disabled':''}>${icon('left',15)}</button>
      <span>${current} / ${total}</span>
      <button type="button" class="square" data-action="next" aria-label="Próxima página" ${current===total?'disabled':''}>${icon('right',15)}</button>
    </footer>`
}
export function listing(page, query, rows, user) {
  return html`${explanations[page] ? html`<p class="sub">${explanations[page]}</p>` : null}
  <section class="card list">
    <div class="toolbar">
      <label class="search">${icon('search',16)}<input type="search" id="search" aria-label="Pesquisar" placeholder="${isOnu(page)?'Nome, serial, porta ou porta:ID…':'Pesquisar…'}" value="${query.text}"></label>
      ${(filters[page] || []).map(k=>{
        const values = new Set(rows.flatMap(r=>filterValues(r,k)))
        const opts = [...values].sort((a,b)=>String(a).localeCompare(String(b),'pt-BR',{numeric:true}))
        const selected = query.filter[k] || ''
        return html`<select data-filter="${k}" aria-label="${caption(page,k)}">
          ${option('',caption(page,k),selected)}
          ${opts.map(v=>option(filterVal(v),blank(v)?'Sem identificação':display(k,v),selected))}
          ${selected && !opts.some(v=>filterVal(v)===selected) ? option(selected,selected,selected) : null}
        </select>`
      })}
      ${iconButton('reset','Limpar filtros','close')}
      <button type="button" class="push" data-action="export">${icon('export',16)}Exportar CSV</button>
    </div>
    <div id="results">${results(page,query,rows,user)}</div>
  </section>`
}
export function onuDetails(onu, period='24h') {
  return html`${onu.optical_stale ? html`<p class="warnings">Os valores ópticos são da última leitura válida (${date(onu.optical_at ?? onu.rx_at)}), não são atuais.</p>` : null}<div class="facts">${onuFields.map(k=>html`<div><small>${caption('onus',k)}</small><strong>${cell(k,onu)}</strong></div>`)}</div>
  <h3>Potência óptica Rx</h3>${periodTabs(period,'modal')}<div id="rx-series" aria-live="polite">Carregando…</div>
  <h3>Eventos e medições individuais</h3><div id="onu-history" aria-live="polite">Carregando…</div>`
}
/** @param {EventSample[]} history */
export function onuTimeline(history) {
  return html`<div class="timeline">${history.slice().sort((a,b)=>chronological(b,a)).map(p=>html`
    <div class="event"><small>${date(p.at)}</small><span>${display('kind',p.kind)}</span>
      ${p.kind==='optical'?html`<code>ONU Rx ${number(p.onu_rx)} · OLT Rx ${number(p.olt_rx)} dBm</code>`:cell('state',p)}
    </div>`)}</div>`
}
