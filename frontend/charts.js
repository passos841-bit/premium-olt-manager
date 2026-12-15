import { html, number, empty, icon, option, date } from './ui.js'
/** @import { EventSample } from './types' */

const card = (title, action, body, wide='') => html`
<section class="card ${wide}">
  <div class="section-head"><h2>${title}</h2>${action}</div>
  ${body}
</section>`
const link = (key, label) => html`<a class="text-link" href="#${key}">${label}${icon('right',14)}</a>`
const stat = (key, title, value, picture, color, details, filter='') => html`
<a href="#${key}" class="stat card" data-signal="${filter}">
  <div><span>${title}</span><span class="stamp ${color}">${icon(picture,20)}</span></div>
  <strong>${number(value)}</strong><footer>${details}</footer>
</a>`
const dot = (value, title, color) => html`<span class="dot ${color}">${number(value)} ${title}</span>`

function portChart(ports) {
  if (!ports.length) return empty('Aguardando o inventário das portas.', 'ports')
  return html`<div class="port-chart">${ports.map(p => {
    const total = p.count
    const scale = Math.max(p.capacity || 0, total, 1)
    const label = `${p.olt} · ${p.pon} · ${total} ONUs · ${p.working} operacionais`
    return html`<button class="port-bar" type="button" data-action="port" data-olt="${p.olt_id}" data-pon="${p.pon}" title="${label}" aria-label="${label}">
      <strong>${total}</strong>
      <svg viewBox="0 0 20 100" preserveAspectRatio="none" aria-hidden="true">
        <rect width="20" height="100" rx="3" fill="var(--rail)"/>
        <rect width="20" y="${100 - total / scale * 100}" height="${total / scale * 100}" fill="var(--violet)" rx="2"/>
        <rect width="20" y="${100 - p.working / scale * 100}" height="${p.working / scale * 100}" fill="var(--accent)" rx="2"/>
      </svg>
      <span>${p.pon}</span>
      ${p.admin==='disabled' ? icon('lock',12) : null}
    </button>`
  })}</div><footer class="legend">
    <span class="dot cyan">Operacionais</span><span class="dot violet">Demais ONUs</span>
    <span>${icon('lock',12)} Porta desativada</span>
  </footer>`
}

function distribution(rows, key) {
  const groups = new Map()
  rows.forEach(row => {
    const values = key==='vlan' && row.networkVlans?.length ? row.networkVlans : [row[key] ?? '']
    for (const value of values) groups.set(value, (groups.get(value) || 0) + 1)
  })
  if (!groups.size) return empty('Sem dados de distribuição.')
  return html`<div class="distribution">${[...groups].sort((a,b) => b[1]-a[1]).map(([value, n]) =>
    html`<button type="button" class="bar-row" data-action="filter" data-field="${key}" data-value="${value || '∅'}">
      <span>${value || 'Sem identificação'}</span><strong>${n}</strong>
      <progress value="${n}" max="${rows.length}"></progress><small>${number(Math.round(100*n/rows.length))}%</small>
    </button>`)}</div>`
}

export const chronological = (a,b) => Date.parse(a.at) - Date.parse(b.at)

/** Histórico em ordem temporal. Pontos com o mesmo horário continuam distinguíveis por título.
 * @param {EventSample[]} history
 */
export function lineChart(history, optical=true) {
  const window = history.filter(p=>p.kind===(optical?'optical':'availability')).sort(chronological).slice(-60)
  const points = window.filter(p => Number.isFinite(Date.parse(p.at)) && (optical
    ? Number.isFinite(p.onu_rx) : Number.isFinite(p.online) && p.total > 0))
  if (!points.length) return empty('Nenhuma medição disponível para esta seleção.', 'monitor')
  const values = points.map(p => optical ? p.onu_rx : Math.round(p.online / p.total * 10000)/100)
  const min = optical ? Math.floor(Math.min(...values))-1 : 0
  const max = optical ? Math.ceil(Math.max(...values))+1 : 100
  const unit = optical ? 'dBm' : '%'
  const color = optical ? 'var(--violet)' : 'var(--accent)'
  const start = Date.parse(points[0].at)
  const span = Date.parse(points.at(-1).at) - start
  const coords = values.map((v, i) => ({
    x: span ? 8 + 444 * ((Date.parse(points[i].at)-start)/span) : 230,
    y: 8 + 124*(max-v)/(max-min),
    label: `${date(points[i].at)} · ${number(v)} ${unit}`
  }))
  // Não ligar amostras separadas por falhas de comunicação.
  const segments = [[]]
  coords.forEach(({x,y},i)=>{
    if (i && window.indexOf(points[i])!==window.indexOf(points[i-1])+1) segments.push([])
    segments.at(-1).push(`${x},${y}`)
  })
  const gaps = window.length - points.length
  return html`<div class="trend">
    <div class="trend-info"><strong>${number(values.at(-1))} ${unit}</strong>
      <small>${optical ? 'ONU Rx' : 'ONUs operacionais'} · ${values.length} amostra${values.length===1?'':'s'}</small></div>
    <div class="plot"><div class="ticks">${[max,(max+min)/2,min].map(v=>html`<span>${number(v)}</span>`)}</div>
      <svg viewBox="0 0 460 140" preserveAspectRatio="none" aria-label="Últimas medições em ${unit}">
        <path d="M0 8h460M0 70h460M0 132h460" stroke="var(--line)" stroke-dasharray="4 4"/>
        ${segments.map(segment=>html`<polyline points="${segment.join(' ')}" stroke="${color}" fill="none" stroke-width="2" vector-effect="non-scaling-stroke"/>`)}
        ${coords.map(({x,y,label}) => html`<circle cx="${x}" cy="${y}" r="${coords.length>15?2.5:4}"
          stroke="var(--card)" fill="${color}" tabindex="0" aria-label="${label}"><title>${label}</title></circle>`)}
      </svg>
    </div>
    <footer class="axis"><small>${date(points[0].at)}</small>${span ? html`<small>${date(points.at(-1).at)}</small>` : null}</footer>
    ${gaps ? html`<small class="gap-note">Coletas sem medição válida · ${gaps}</small>` : null}
  </div>`
}

const span = s => !Number.isFinite(s) ? '—' : s >= 5400 ? number(Math.round(s/360)/10)+' h' : Math.max(1,Math.round(s/60))+' min'
const meter = (label, done, total, note) => html`<div class="meter"><span>${label}</span><strong>${number(done)} / ${number(total)}</strong>
  <progress value="${done}" max="${Math.max(total,1)}" aria-label="${label}"></progress><small>${note}</small></div>`

/** Andamento da importação dos detalhes, cobertura de Rx e carga medida na OLT. */
function collection(olts) {
  const rows = olts.filter(o => o.progress)
  if (!rows.length) return empty('Nenhuma OLT cadastrada.','olts')
  return html`<div class="collection">${rows.map(o => {
    const p = o.progress, i = o.impact || {state:{}, optical:{}}
    const cost = k => i[k]?.runs ? `${i[k].runs}× · média ${number(i[k].avg_seconds)} s · ${number(i[k].avg_commands)} comandos` : 'sem ciclos nas últimas 24 h'
    return html`<div class="collect">
      <h3>${o.name}</h3>
      ${meter('Detalhes individuais', p.detailed, p.total, p.remaining
        ? `${number(p.remaining)} pendentes · cerca de ${span(p.eta_seconds)} (${p.batch} ONUs por ciclo óptico)`
        : `Importação completa · nova volta em cerca de ${span(p.lap_seconds)}`)}
      ${meter('Potência de recepção lida', p.rx_read, p.total, 'Uma consulta por porta GPON a cada ciclo óptico')}
      <div class="signals">
        <span class="dot green">${number(p.signal.normal)} normal</span><span class="dot red">${number(p.signal.critical)} crítico</span>
        <span class="dot violet">${number(p.signal.not_queried)} não consultado</span><span class="dot">${number(p.signal.unavailable)} indisponível</span>
      </div>
      <small>Estado a cada ${span(o.interval)} · óptico a cada ${span(o.optical_interval)} · última leitura óptica ${date(o.last_optical)}</small>
      <small>Últimas 24 h · estado: ${cost('state')} · óptico: ${cost('optical')} · sessão ocupa ${number(i.busy_percent)}% do tempo</small>
    </div>`})}</div>`
}

export function dashboard(data, chosen) {
  const { olts, onus, ports, history, pending, alarms } = data
  const hasData = olts.some(o => o.last_sync)
  const hasState = olts.some(o=>o.status==='online')
  const count = n => hasData ? n : null
  const current = n => hasState ? n : null
  const stateCount = state => (state==='unknown' ? count : current)(onus.filter(o => o.state===state).length)
  const online = stateCount('working')
  const unknown = stateCount('unknown')
  const offline = current(onus.filter(o => ['LOS','DyingGasp','offline'].includes(o.state)).length)
  const active = alarms.filter(a => !a.resolved_at).sort((a,b) => chronological(b,a))
  const firstOlt = olts.find(o => o.id===chosen.olt) || olts[0]
  const opticalOnus = onus.filter(o => o.optical_at || o.onu_rx != null)
  const firstOnu = opticalOnus.find(o => o.key===chosen.onu) || opticalOnus.find(o=>history.some(
    p=>p.kind==='optical' && p.olt_id===o.olt_id && p.serial===o.serial
  )) || opticalOnus[0]
  return html`
  <div class="metrics">
    ${stat('olts','OLTs',olts.length,'olt','cyan',[
      dot(olts.filter(o=>o.status==='online').length,'online','green'),
      dot(olts.filter(o=>o.status==='offline').length,'offline','red')
    ])}
    ${stat('onus','ONUs autorizadas',count(onus.length),'onus','green',[dot(online,'online','green'),dot(offline,'offline','red')])}
    ${stat('pending','Aguardando autorização',count(pending.length),'pending','amber',html`<span>ONUs pendentes ${icon('arrow',13)}</span>`)}
    ${stat('onus','Sinal crítico',onus.some(o=>o.signal==='Normal' || o.signal==='Crítico')
      ? current(onus.filter(o=>o.signal==='Crítico').length) : null,'signal','red',
      html`<span>${number(onus.filter(o=>o.signal==='Não consultado').length)} ainda não consultadas ${icon('arrow',13)}</span>`,'Crítico')}
  </div>
  <div class="state-row">
    ${[['working','Operacionais',online,'green'],['LOS','LOS',stateCount('LOS'),'red'],['DyingGasp','DyingGasp',stateCount('DyingGasp'),'amber'],['offline','Offline sem causa',stateCount('offline'),'violet'],['unknown','Sem estado atual',unknown,'']].map(([state,label,n,color]) =>
      html`<button type="button" class="state-filter" data-action="filter" data-field="state" data-value="${state}"><span class="dot ${color}">${label}</span><strong>${number(n)}</strong></button>`)}
  </div>
  <div class="overview">
    ${card('Ocupação das portas GPON',link('ports','Ver portas'),portChart(ports),'full')}
    ${card('Coleta e impacto na OLT',link('settings','Intervalos'),collection(olts),'full')}
    ${card('Disponibilidade GPON',olts.length ? html`<select id="availability-olt" aria-label="OLT de disponibilidade">${olts.map(o=>option(o.id,o.name,firstOlt?.id))}</select>` : null,
      lineChart(history.filter(p=>p.olt_id===firstOlt?.id),false))}
    ${card('Potência óptica',opticalOnus.length ? html`<select id="optical-onu" aria-label="ONU de potência">${opticalOnus.map(o=>option(o.key,`${o.serial} · ${o.olt}`,firstOnu?.key))}</select>` : null,
      html`<div id="optical-series">${lineChart(history.filter(p=>p.serial===firstOnu?.serial && p.olt_id===firstOnu?.olt_id))}</div>`)}
    ${card('ONUs por modelo',link('models','Modelos'),distribution(onus,'model'))}
    ${card('ONUs por VLAN de rede',link('vlans','VLANs'),distribution(onus,'vlan'))}
    ${card('Alarmes ativos',link('alarms','Ver alarmes'),active.length ? active.slice(0,5).map(a=>html`
      <div class="event">${icon('alert')}<div><strong>${a.message}</strong><small>${a.olt} · ${a.serial || a.pon || a.kind}</small></div>
      <small>${date(a.at)}</small></div>`) : empty(hasData ? 'Nenhum alarme ativo.' : 'Aguardando a primeira coleta.','alarms'),'full')}
  </div>`
}
