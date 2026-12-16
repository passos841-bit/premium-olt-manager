import { $, html, render, date, brand, icon, iconButton, themeButton, option, empty, OLT_READS, timeoutFor } from './ui.js'
import { dashboard, rxChart, periods } from './charts.js'
import { prepare, titles, groups, roles, admin, needsAdmin, baseQuery, listing, results, matching, csvContent, onuDetails, onuTimeline } from './pages.js'
import { login, newUser, disableUser, oltForm, oltBody } from './forms.js'
import { pendingKey, provision, planForm, planBody, suggest, operationView, operationsList } from './provision.js'
import { replacementView, replacementsList, jobView, onuActions, renameForm, speedForm, liveView } from './maintenance.js'

const root = $('#app'), dialog = $('#dialog')
const state = {
  user:null, data:null, snapshot:null, page:'dashboard', olt:'', query:baseQuery(),
  pending:'', options:null, operation:null, replacement:null, chart:{}, rxPeriod:'24h', detailRow:null, failed:false, version:0, open:false, compact:false
}
const mobile = matchMedia('(max-width: 960px)')
let lastInput = Date.now()
let toastTimer

function pref(key, value) {
  try {
    if (value!==undefined) localStorage.setItem('pom-'+key,value)
    return localStorage.getItem('pom-'+key)
  } catch { return null }
}
state.compact = pref('compact')==='1'
document.documentElement.dataset.theme = pref('theme')==='light'?'light':'dark'

function toast(message) {
  clearTimeout(toastTimer)
  const node = $('#notification')
  node.hidden = false
  node.textContent = message
  toastTimer = setTimeout(()=>{node.hidden=true},5500)
}
function showError(form, message) {
  const target = form?.querySelector('.error')
  if (!target) return toast(message)
  target.hidden = false
  target.textContent = message
}
function modal(title, body) {
  render(dialog, html`<header><h2 id="dialog-title">${title}</h2>${iconButton('close','Fechar')}</header><section>${body}</section>`)
  dialog.showModal()
  dialog.scrollTop = 0
}
dialog.addEventListener('close',()=>{ if (!dialog.open) dialog.replaceChildren() })

function signIn(message) {
  dialog.close()
  state.version++
  state.user = state.snapshot = state.data = null
  state.olt = state.pending = ''
  state.query = baseQuery()
  state.chart = {}
  state.open = false
  document.title = 'PREMIUM OLT MANAGER'
  render(root,login())
  if (message) showError($('#login-form'),message)
}

let build, watching=''
/** A sessão usa cookie HttpOnly. O token de CSRF vive somente na memória desta aba. */
async function api(endpoint, body) {
  const headers = {Accept:'application/json'}
  const account = state.user
  if (body) {
    headers['Content-Type'] = 'application/json'
    if (account?.csrf) headers['X-CSRF-Token'] = account.csrf
  }
  let response
  try {
    response = await fetch('/api/'+endpoint, {
      method:body?'POST':'GET', cache:'no-store', credentials:'same-origin', redirect:'error',
      headers, body:body ? JSON.stringify(body) : undefined, signal:AbortSignal.timeout(timeoutFor(endpoint))
    })
  } catch {
    throw new Error('Falha de comunicação com o servidor. Confirme o estado antes de repetir a operação.')
  }
  const served=response.headers.get('x-panel-build')
  build ??= served
  if (served && build!==served) {
    if (endpoint==='login') { location.reload(); return new Promise(()=>{}) }
    toast('O painel foi atualizado. Recarregue a página (Ctrl+F5).')
  }
  if (response.status===401 && endpoint==='me') return null
  if (response.status===401 && account && state.user===account) signIn('Sessão expirada. Entre novamente.')
  const result = response.status===204 ? {} : await response.json().catch(()=>null)
  if (!response.ok || !result) throw new Error(typeof result?.detail==='string' ? result.detail : 'Não foi possível concluir a operação.')
  return result
}

function nav() {
  const { user, page, data } = state
  return html`<aside id="sidebar">
    <div class="brand-line">${brand}${iconButton('panel','Fechar menu','close')}</div>
    <nav aria-label="Principal">${Object.entries(groups).map(([name,items])=>html`<div class="nav-group">
      <h3>${name}</h3>
      ${items.filter(key=>admin(user) || !needsAdmin(key)).map(key=>html`<a
        href="#${key}" aria-label="${titles[key]}" title="${titles[key]}"
        ${page===key ? html`aria-current="page"` : null}>${icon(key)}<span>${titles[key]}</span>
        ${key==='pending' && data?.pending.length ? html`<small>${data.pending.length}</small>` : null}</a>`)}
      </div>`)}
    </nav>
    <div class="account"><div class="avatar">${user.username.slice(0,2).toUpperCase()}</div>
      <span>${user.username}<small>${roles[user.role]}</small></span>
      ${iconButton('logout','Sair')}
    </div>
  </aside>`
}
function header() {
  const { page, data, snapshot, olt } = state
  const count = data?.alarms.filter(a=>!a.resolved_at).length
  return html`<header class="top">
    <button type="button" class="square" data-action="panel" aria-controls="sidebar" aria-expanded="${mobile.matches?state.open:!state.compact}" aria-label="Alternar menu">${icon('panel',20)}</button>
    <div class="scope">${icon('olt',17)}<select id="scope" aria-label="Selecionar OLT" ${['users','audit','backups','templates'].includes(page)?'disabled':''}>
      ${option('','Todas as OLTs',olt)}${snapshot?.olts.map(o=>option(o.id,o.name,olt))}
    </select></div>
    ${state.user?.read_only===false ? html`<span class="push operational">${icon('power',15)}MODO OPERACIONAL REAL</span>`
      : html`<span class="push readonly">${icon('lock',15)}Somente leitura</span>`}
    <span class="right-icons">
      ${iconButton('refresh','Atualizar painel')}
      ${themeButton()}
      <a href="#alarms" class="square" aria-label="Alarmes ativos (${count || 0})" title="Alarmes">${icon('alarms')}${count?html`<i></i>`:null}</a>
    </span>
  </header>`
}
function heading() {
  const { page, user, data, snapshot, failed } = state
  const dates = data?.olts.map(o=>o.last_sync).filter(Boolean).sort() || []
  const errors = data?.olts.filter(o=>o.status!=='online') || []
  const showStatus = data && !['audit','users','backups','templates'].includes(page)
  const title = page==='dashboard' ? 'Visão geral' : titles[page]
  const section = Object.keys(groups).find(k=>groups[k].includes(page))
  return html`<div class="page-header">
    <div><p class="eyebrow">${section} &nbsp; / &nbsp; ${page==='dashboard'?'Dashboard':'PREMIUM OLT'}</p><h1>${title}</h1></div>
    ${page==='users' && admin(user) ? html`<button class="primary" data-action="addUser">${icon('plus')}Novo usuário</button>` :
      page==='olts' && admin(user) ? html`<button class="primary" data-action="addOlt">${icon('plus')}Nova OLT</button>` :
      showStatus ? html`<small class="sync">${icon('pending',15)}${dates.length ? 'Última sincronização · '+date(dates.at(-1)) : 'Sem sincronização'}</small>` : null}
  </div>
  ${snapshot?.simulated ? html`<div class="banner demo">${icon('audit')}Ambiente de simulação · Dados de teste</div>` : null}
  ${failed ? html`<div class="banner failure">${icon('alert')}Sem comunicação com o servidor. Os dados exibidos podem estar desatualizados.</div>` : null}
  ${showStatus && errors.length ? html`<div class="banner">${icon('alert')}
    <span>${data.olts.length===1 ? data.olts[0].name : errors.length+' OLT(s)'} ·
    ${!dates.length ? (errors.every(o=>!o.enabled) ? 'Coleta desativada. Indicadores indisponíveis.' : 'Sem coleta válida. Indicadores indisponíveis.') : 'Coleta indisponível ou desatualizada. Exibindo os últimos dados conhecidos.'}</span>
    ${page!=='olts' ? html`<a href="#olts">Ver OLTs ${icon('right',14)}</a>` : null}
  </div>` : null}`
}
function shellClass() {
  const el = $('#shell')
  if (!el) return
  el.classList.toggle('compact',state.compact && !mobile.matches)
  el.classList.toggle('open',state.open && mobile.matches)
  const trigger = $('.top [data-action="panel"]')
  trigger.setAttribute('aria-expanded', String(mobile.matches ? state.open : !state.compact))
  $('#sidebar').inert = mobile.matches && !state.open
  $('.central').inert = state.open && mobile.matches
}
function paint() {
  if (!state.user) return
  const { data, page, query, user } = state
  const navTop = $('nav')?.scrollTop || 0
  const navFocus = $('nav :focus')?.getAttribute('href')
  const tableLeft = $('.table-scroll')?.scrollLeft || 0
  const tableTop = $('.table-scroll')?.scrollTop || 0
  const search = document.activeElement?.id==='search' ? $('#search') : null
  const cursor = search ? [search.selectionStart,search.selectionEnd] : null
  const body = !data ? empty(state.failed?'Dados indisponíveis. Tente atualizar.':'Carregando…') :
    page==='dashboard'?dashboard(data,state.chart) :
    page==='provision'?provision(data,user,state.pending) :
    listing(page,query,data[page],user)
  document.title = titles[page]+' · PREMIUM OLT MANAGER'
  render(root,html`<div id="shell">
    ${nav()}<button class="shade" data-action="panel" aria-label="Fechar menu" tabindex="-1"></button>
    <div class="central">${header()}<main>${heading()}${body}</main></div>
  </div>`)
  shellClass()
  $('nav').scrollTop = navTop
  if (navFocus) Array.from(document.querySelectorAll('nav a')).find(a=>a.getAttribute('href')===navFocus)?.focus({preventScroll:true})
  if ($('.table-scroll')) {
    $('.table-scroll').scrollLeft = tableLeft
    $('.table-scroll').scrollTop = tableTop
  }
  if (cursor && $('#search')) {
    $('#search').focus({preventScroll:true})
    $('#search').setSelectionRange(...cursor)
  }
  if ($('#optical-onu') && state.chart.onu) loadOpticalSeries()
  if (page==='provision' && $('#plan')) { loadProvision(); loadOperations(); loadReplacements() }
  autoDiscover()
}
async function update(manual=false) {
  if (!state.user) return
  const version = ++state.version
  const page = state.page
  const refresh = $('[data-action="refresh"]')
  if (refresh) refresh.disabled=true
  try {
    const snapshot = await api('overview')
    if (['audit','users'].includes(page)) snapshot[page] = await api(page)
    if (version!==state.version) return
    if (state.olt && !snapshot.olts.some(o=>o.id===state.olt)) state.olt=''
    const data = prepare(snapshot,state.olt)
    if (!manual && state.data && (dialog.open || document.activeElement?.matches('select,button:focus-visible') || state.open || page==='provision')) return
    state.snapshot=snapshot
    state.data=data
    state.failed=false
    paint()
    if (manual) toast('Painel atualizado.')
  } catch(e) {
    if (version!==state.version) return
    state.failed=true
    paint()
    toast(e.message)
  } finally {
    if (refresh && version===state.version) refresh.disabled=false
  }
}

function route(target,query=baseQuery(),pending='') {
  const page = Object.hasOwn(titles,target) && (!needsAdmin(target) || admin(state.user)) ? target : 'dashboard'
  dialog.close()
  state.version++
  state.open=false
  state.page=page
  state.pending=pending
  state.operation=null
  state.options=null
  state.query=query
  if (location.hash!=='#'+page) history.pushState(null,'','#'+page)
  window.scrollTo(0,0)
  paint()
  if (!state.snapshot || needsAdmin(page)) update()
}
function selectOlt(id) {
  state.olt=id
  state.chart={}
  state.data = prepare(state.snapshot,id)
}
function filter(key,value) {
  const query=baseQuery()
  query.filter[key]=value
  route('onus',query)
}
function redrawTable() {
  const {page, query, data, user}=state
  query.page=Math.min(query.page,Math.ceil(matching(data[page],query).length/query.size)) || 1
  const tableLeft=$('.table-scroll')?.scrollLeft || 0
  render($('#results'),results(page,query,data[page],user))
  if ($('.table-scroll')) $('.table-scroll').scrollLeft=tableLeft
}
function activePending() {
  return state.data.pending.find(p=>pendingKey(p)===state.pending)
}
async function loadProvision() {
  const node=$('#plan')
  if (!node) return
  if (state.operation) return render(node,operationView(state.operation,state.user))
  const row=activePending(), key=state.pending
  if (!row) return node.replaceChildren()
  node.textContent='Consultando catálogo e IDs disponíveis…'
  try {
    const options=await api('options?'+new URLSearchParams({olt_id:row.olt_id,pon:row.pon}))
    if (!node.isConnected || key!==state.pending || state.operation) return
    state.options=options
    render(node,planForm(row,options,state.data.templates))
  } catch(e) {
    if (node.isConnected && key===state.pending) node.textContent=e.message
  }
}
async function loadOperations() {
  const node=$('#operations')
  if (!node || state.user.role==='viewer') return
  try {
    const items=await api('operations')
    if (node.isConnected) render(node,operationsList(items))
  } catch(e) { if (node.isConnected) node.textContent=e.message }
}
async function loadReplacements() {
  if (state.replacement && $('#replacement')) render($('#replacement'),replacementView(state.replacement))
  const node=$('#replacements')
  if (!node) return
  try {
    const [items,jobs]=await Promise.all([api('replacements'),api('replacement_jobs')])
    if (node.isConnected) render(node,replacementsList(items))
    if (jobs.length) followJob(jobs[0])
  } catch(e) { if (node.isConnected) node.textContent=e.message }
}
function showReplacement(op) {
  state.replacement=op
  if (!$('#replacement')) modal('Operação na ONU',html`<div id="replace-job" role="status" aria-live="polite"></div><div id="replacement"></div>`)
  loadReplacements()
}
const prepareOperation = async (onu, kind, params={}, source='') => followJob(await api('replace_start',
  {olt_id:onu.olt_id,serial:onu.serial,pon:onu.pon,onu_id:Number(onu.onu_id),kind,params,source}))
let discovered=0
/** Ao abrir as telas de autorização, procura ONUs novas na OLT sem esperar a coleta periódica. */
async function autoDiscover() {
  if (Date.now()-discovered < 60000 || !['provision','pending'].includes(state.page) || state.user?.role==='viewer') return
  const olts=state.data?.olts.filter(o=>o.status==='online') ?? []
  if (!olts.length || state.data.simulated) return
  discovered=Date.now()
  try {
    for (const olt of olts) await api('discover',{olt_id:olt.id})
    state.snapshot=await api('overview')
    state.data=prepare(state.snapshot,state.olt)
    if (!state.operation && !state.pending && !dialog.open) paint()
  } catch { /* a busca manual mostra o erro */ }
}
const busy = on => document.querySelectorAll('#replace-run-form button[type=submit],#veip-form button[type=submit],[data-action=onu-act],[data-action=run-op]')
  .forEach(button=>{button.disabled=on})
/** Acompanha a leitura em segundo plano. Falhas de rede na consulta não a interrompem. */
async function followJob(job) {
  if (watching===job.job_id) return
  watching=job.job_id
  const account=state.user
  let misses=0
  while (watching===job.job_id && state.user===account) {
    const slot=$(job.kind==='authorize' ? '#plan-job' : '#replace-job')
    if (slot) render(slot,jobView(job) ?? html``)
    busy(job.state==='running')
    if (job.state!=='running') break
    await new Promise(resolve=>setTimeout(resolve,1000))
    try {
      job=await api('replacement_job?'+new URLSearchParams({job_id:job.job_id}))
      misses=0
    } catch(e) {
      if (++misses>=5) { job={...job,state:'failed',error:e.message}; }
    }
  }
  if (watching!==job.job_id) return
  watching=''
  busy(false)
  const authorize=job.kind==='authorize'
  if (job.state==='done' && job.op_id && state.user===account) {
    const query=new URLSearchParams({op_id:job.op_id})
    if (authorize) {
      const op=await api('operation?'+query)
      state.operation=op
      await refreshData(op.serial,op.olt_id)
      showOperation(op)
    } else {
      const op=await api('replacement?'+query)
      showReplacement(op)
      if (!['preview','approved','cancelled'].includes(op.state)) await refreshData(op.serial,op.olt_id)
    }
  } else if (authorize) { toast(job.error); loadOperations() }
  else { if (job.state==='failed') toast(job.error); loadReplacements() }
}
function showOperation(op) {
  state.operation=op
  const node=$('#plan')
  if (!node) return
  render(node,operationView(op,state.user))
  loadOperations()
}
async function loadRx(row, node, period, scope) {
  if (!node) return
  try {
    const params=new URLSearchParams({olt_id:row.olt_id,serial:row.serial,period})
    const data=await api('rx?'+params)
    if (!node.isConnected) return
    if (scope==='dashboard') state.chart.series={key:row.key,period,data}
    render(node,rxChart(data))
  } catch(e) { if (node.isConnected) render(node,empty(e.message,'alert')) }
}
async function detail(row) {
  state.detailRow=row
  state.replacement=null
  modal(row.name ? `${row.name} · ${row.serial}` : row.serial,html`${onuActions(row,state.user)}<div id="onu-details">${onuDetails(row,state.rxPeriod)}</div>`)
  await loadDetail(row)
}
async function loadDetail(row) {
  loadRx(row,$('#rx-series'),state.rxPeriod,'modal')
  const node=$('#onu-history')
  try {
    const params=new URLSearchParams({olt_id:row.olt_id,serial:row.serial})
    const series=await api('history?'+params)
    if (node.isConnected) render(node,onuTimeline(series))
  } catch(e) { node.textContent=e.message }
}
/** Depois de qualquer operação: lista, página e janela aberta mostram o que acabou de ser lido. */
async function refreshData(serial, olt) {
  state.snapshot=await api('overview')
  state.data=prepare(state.snapshot,state.olt)
  state.failed=false
  paint()
  if (!dialog.open || state.detailRow?.serial!==serial || state.detailRow.olt_id!==olt || !$('#onu-details')) return
  const row=state.data.onus.find(o=>o.serial===serial && o.olt_id===olt)
  $('#onu-panel')?.replaceChildren()
  if (!row || row.present===false) {
    state.detailRow=null
    $('.onu-actions')?.remove()
    $('#onu-details').textContent='Esta ONU não está mais no inventário.'
    return
  }
  state.detailRow=row
  $('#dialog-title').textContent=row.name ? `${row.name} · ${row.serial}` : row.serial
  render($('#onu-details'),onuDetails(row,state.rxPeriod))
  await loadDetail(row)
}
async function loadOpticalSeries() {
  const key = state.chart.onu
  const row = state.data.onus.find(onu=>onu.key===key)
  const node = $('#optical-series')
  if (!row || !node) return
  const period = state.chart.period || '24h'
  const params = new URLSearchParams({olt_id:row.olt_id,serial:row.serial,period})
  try {
    const data = await api('rx?'+params)
    if (!node.isConnected || key!==state.chart.onu || period!==(state.chart.period || '24h')) return
    state.chart.series = {key,period,data}
    render(node,rxChart(data))
  } catch(e) {
    if (node.isConnected && key===state.chart.onu) render(node,empty(e.message,'alert'))
  }
}
function exportRows(rows) {
  if (!rows.length) return toast('Sem dados para exportação.')
  const url=URL.createObjectURL(new Blob([csvContent(state.page,rows)],{type:'text/csv;charset=utf-8'}))
  const download=document.createElement('a')
  download.href=url
  download.download='premium-'+state.page+'-'+new Date().toISOString().slice(0,10)+'.csv'
  download.click()
  setTimeout(()=>URL.revokeObjectURL(url),1000)
}

async function perform(button) {
  const {action,index,key,field,value,olt,pon}=button.dataset
  const {data,page,query}=state
  const rows=data && (index!=null || action==='export') ? matching(data[page],query) : []
  const row=rows[Number(index)]
  switch(action) {
    case 'period': {
      if (!Object.hasOwn(periods,button.dataset.period)) break
      if (button.dataset.scope==='dashboard') {
        state.chart.period=button.dataset.period
        state.chart.series=null
        paint()
      } else if (state.detailRow && $('#rx-series')) {
        state.rxPeriod=button.dataset.period
        document.querySelectorAll('.tabs[data-scope=modal] button').forEach(b=>b.setAttribute('aria-pressed',String(b===button)))
        $('#rx-series').textContent='Carregando…'
        loadRx(state.detailRow,$('#rx-series'),state.rxPeriod,'modal')
      }
      break
    }
    case 'theme': {
      const rootEl=document.documentElement
      const theme=rootEl.dataset.theme==='light'?'dark':'light'
      rootEl.dataset.theme=theme
      pref('theme',theme)
      const holder=document.createElement('span')
      render(holder,themeButton())
      button.replaceWith(holder.firstElementChild)
      break
    }
    case 'panel':
      if (mobile.matches) state.open=!state.open
      else { state.compact=!state.compact; pref('compact',state.compact?'1':'0') }
      shellClass()
      if (mobile.matches) $(state.open?'.brand-line button':'.top button').focus()
      break
    case 'reveal': {
      const input=$('[name=password]')
      input.type=input.type==='password'?'text':'password'
      button.title=input.type==='password'?'Mostrar senha':'Ocultar senha'
      button.setAttribute('aria-label',button.title)
      break
    }
    case 'logout': await api('logout',{}); signIn(); break
    case 'refresh':
      if ($('#draft-form') && !window.confirm('Atualizar os dados e descartar o formulário de autorização?')) break
      await update(true)
      break
    case 'close': dialog.close(); break
    case 'prev': query.page=Math.max(1,query.page-1); redrawTable(); break
    case 'next': query.page++; redrawTable(); break
    case 'sort':
      query.reverse=query.sort===key && !query.reverse
      query.sort=key
      query.page=1
      redrawTable()
      break
    case 'reset': state.query=baseQuery(); paint(); break
    case 'export': exportRows(rows); break
    case 'port': selectOlt(olt); filter('pon',pon); break
    case 'showPort': selectOlt(row.olt_id); filter('pon',row.pon); break
    case 'filter': filter(field,value); break
    case 'details': await detail(row); break
    case 'addUser': modal('Novo usuário',newUser()); break
    case 'disable': modal('Desativar usuário',disableUser(row.username)); break
    case 'addOlt': modal('Nova OLT',oltForm()); break
    case 'edit': modal('Editar OLT',oltForm(row)); break
    case 'sync':
      await api('sync',{olt_id:row.id})
      toast('Coleta solicitada. Acompanhe a última sincronização.')
      await update()
      break
    case 'simulate': route('provision',baseQuery(),pendingKey(row)); break
    case 'pick':
      state.pending=button.dataset.key
      state.operation=null
      paint()
      $('#plan')?.scrollIntoView({block:'start'})
      break
    case 'discard': state.pending=''; state.operation=null; paint(); break
    case 'discover': {
      const result=await api('discover',{olt_id:button.dataset.olt})
      toast(result.message)
      state.snapshot=await api('overview')
      state.data=prepare(state.snapshot,state.olt)
      paint()
      break
    }
    case 'use-combo': {
      const combo=state.options?.models.find(m=>m.name===button.dataset.model)?.combos[Number(button.dataset.combo)]
      const form=$('#draft-form')
      if (!combo || !form) break
      for (const key of ['template','vlan','user_vlan','upload','download']) form.elements[key].value=combo[key]
      break
    }
    case 'open-op': showOperation(await api('operation?'+new URLSearchParams({op_id:button.dataset.op}))); $('#plan').scrollIntoView({block:'start'}); break
    case 'cancel-op': showOperation(await api('cancel',{op_id:state.operation.op_id})); break
    case 'run-op': followJob(await api('run_simulation',{op_id:state.operation.op_id})); break
    case 'onu-act': {
      const onu=state.detailRow, kind=button.dataset.kind, panel=$('#onu-panel')
      state.replacement=null
      $('#replacement').replaceChildren()
      if (kind==='rename') render(panel,renameForm(onu))
      else if (kind==='speed') render(panel,speedForm(onu,state.data.profiles))
      else if (kind==='live') {
        panel.textContent='Lendo a ONU na OLT…'
        try {
          const found=await api('onu_live',{olt_id:onu.olt_id,serial:onu.serial,pon:onu.pon,onu_id:Number(onu.onu_id)})
          await refreshData(onu.serial,onu.olt_id)
          render($('#onu-panel'),liveView(found))
        } catch(e) { panel.textContent=e.message }
      } else { panel.replaceChildren(); await prepareOperation(onu,kind) }
      break
    }
    case 'replace-restore':
      showReplacement(null)
      await prepareOperation({olt_id:button.dataset.olt,serial:button.dataset.serial,pon:button.dataset.pon,onu_id:button.dataset.onu},
        'restore',{},button.dataset.op)
      break
    case 'check-op': showOperation(await api('check',{op_id:state.operation.op_id})); break
    case 'replace-show': showReplacement(await api('replacement?'+new URLSearchParams({op_id:button.dataset.op}))); $('#replacement').scrollIntoView({block:'start'}); break
    case 'replace-open': showReplacement(await api('replacement?'+new URLSearchParams({op_id:state.replacement.op_id}))); break
    case 'veip-diagnose': showReplacement(await api('veip_diagnosis',{op_id:state.replacement.op_id})); break
    case 'replace-check': followJob(await api('replace_verify',{op_id:state.replacement.op_id})); break
    case 'replace-cancel': showReplacement(await api('replace_cancel',{op_id:state.replacement.op_id})); break
  }
}

document.addEventListener('click',async event=>{
  const anchor=event.target.closest('a[href^="#"]')
  if (anchor && state.user && !event.ctrlKey && !event.metaKey && !event.shiftKey) {
    event.preventDefault()
    if (anchor.dataset.signal) filter('signal',anchor.dataset.signal)
    else route(anchor.hash.slice(1))
    return
  }
  const button=event.target.closest('button[data-action]')
  if (!button || button.disabled) return
  const guarded=['logout','sync','discover','cancel-op','run-op','check-op','onu-act','veip-diagnose','replace-restore','replace-check','replace-cancel'].includes(button.dataset.action)
  if (guarded) button.disabled=true
  try { await perform(button) } catch(e) { toast(e.message) }
  finally { if (guarded) button.disabled=false }
})
document.addEventListener('input',({target})=>{
  if (target.id==='search') {
    state.query.text=target.value
    state.query.page=1
    redrawTable()
  }
})
document.addEventListener('change',({target})=>{
  if (target.dataset.filter) {
    state.query.filter[target.dataset.filter]=target.value
    state.query.page=1
    redrawTable()
  }
  switch(target.id) {
    case 'scope': selectOlt(target.value); route(state.page); break
    case 'availability-olt': state.chart.olt=target.value; paint(); break
    case 'optical-onu':
      state.chart.onu=target.value
      state.chart.series=null
      $('#optical-series').textContent='Carregando histórico…'
      loadOpticalSeries()
      break
    case 'page-size': state.query.size=Number(target.value); state.query.page=1; redrawTable(); break
  }
  if (target.form?.getAttribute('id')==='draft-form' && target.name==='model') {
    render($('#suggestions'),html`${suggest(state.options,target.value)}`)
  }
})

document.addEventListener('submit',async event=>{
  event.preventDefault()
  const form=event.target
  const button=form.querySelector('button[type=submit]')
  if (button.disabled) return
  button.disabled=true
  const fields=Object.fromEntries(new FormData(form))
  const endpoint=form.getAttribute('id').replace('-form','')
  const apiRoute={rename:'replace_start',speed:'replace_start','replace-run':'replace_run',veip:'veip_recover'}[endpoint] ?? endpoint
  const label=button.innerHTML
  if (OLT_READS.includes(apiRoute)) button.textContent='Lendo a OLT… pode levar 1 minuto'
  try {
    if (endpoint==='login') {
      state.user=await api('login',fields)
      route(location.hash.slice(1))
    } else if (endpoint==='draft') {
      const operation=await api('draft',planBody(activePending(),fields))
      if (form.isConnected) showOperation(operation)
    } else if (endpoint==='approve') {
      const operation=await api('approve',{op_id:state.operation.op_id,serial:fields.serial.trim().toUpperCase(),
        commands_hash:state.operation.commands_hash,password:fields.password,accept_warnings:form.elements.accept_warnings?.checked===true})
      showOperation(operation)
    } else if (endpoint==='rename' || endpoint==='speed') {
      await prepareOperation(state.detailRow,endpoint,fields)
      $('#onu-panel')?.replaceChildren()
    } else if (endpoint==='replace-run') {
      followJob(await api('replace_run',{op_id:state.replacement.op_id,serial:fields.serial.trim().toUpperCase(),
        commands_hash:state.replacement.commands_hash,password:fields.password}))
    } else if (endpoint==='veip') {
      followJob(await api('veip_recover',{op_id:state.replacement.op_id,serial:fields.serial.trim().toUpperCase(),
        commands_hash:state.replacement.commands_hash,password:fields.password,
        accept_reboot:form.elements.accept_reboot?.checked===true}))
    } else if (endpoint==='replace-resolve') {
      showReplacement(await api('replace_resolve',{op_id:state.replacement.op_id,note:fields.note}))
    } else if (['resolve','attest'].includes(endpoint)) {
      showOperation(await api(endpoint,{op_id:state.operation.op_id,note:fields.note}))
    } else if (['olts','users','disable'].includes(endpoint)) {
      await api(endpoint,endpoint==='olts' ? oltBody(form) : fields)
      dialog.close()
      await update(true)
    }
  } catch(e) {
    showError(form,e.message)
    // O servidor pode ter concluído mesmo sem a resposta chegar: mostrar o que existe.
    if (apiRoute.startsWith('replace') || apiRoute==='veip_recover') { if (apiRoute!=='veip_recover') loadReplacements() }
    else if (apiRoute==='approve' || apiRoute==='draft') loadOperations()
  } finally {
    button.innerHTML=label
    if (watching && apiRoute.startsWith('replace')) queueMicrotask(()=>busy(true))
    if (form.elements.password) form.elements.password.value=''
    button.disabled=false
  }
})
for (const event of ['keydown','pointerdown','wheel']) {
  document.addEventListener(event,()=>{lastInput=Date.now()},{passive:true})
}
document.addEventListener('keydown',e=>{
  if (e.key==='Escape' && state.open) { state.open=false; shellClass(); $('.top button').focus() }
})
mobile.addEventListener('change',()=>{state.open=false; shellClass()})
window.addEventListener('hashchange',()=>{if (state.user) route(location.hash.slice(1))})
setInterval(()=>{
  if (!state.user) return
  if (Date.now()-lastInput >= 30*60000) {
    api('logout',{}).catch(()=>{})
    signIn('Sessão encerrada por inatividade.')
  } else if (!document.hidden && !dialog.open && !state.open && state.page!=='provision') update()
},30000)

api('me').then(account=>{
  if (!account) return signIn()
  state.user=account
  route(location.hash.slice(1))
}).catch(error=>signIn(error.message))
