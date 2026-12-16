import test from 'node:test'
import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { html } from '../frontend/ui.js'
import { dashboard, lineChart, rxChart, periodTabs, periods } from '../frontend/charts.js'
import { baseQuery, csvContent, listing, matching, onuDetails, prepare, titles } from '../frontend/pages.js'
import { oltForm } from '../frontend/forms.js'
import { planBody, planForm, provision, suggest, operationView, operationsList, verification } from '../frontend/provision.js'

// O processo filho usa SQLite em memória e o simulador, sem porta HTTP ou SSH.
function laboratory(script, payload = null) {
  const code = `import json, sys, tempfile
from tests.helpers import laboratory
from premium import settings
from pathlib import Path
with tempfile.TemporaryDirectory() as tmp:
    settings.BACKUPS = Path(tmp)
    svc = laboratory()
    user = dict(role="admin", username="tester")
    payload = json.loads(sys.argv[1])
    print(json.dumps(${script}))
`
  return JSON.parse(execFileSync('python3', ['-c', code, JSON.stringify(payload)], {
    cwd: new URL('../', import.meta.url), stdio: ['ignore','pipe','inherit'], encoding: 'utf8', timeout: 15000
  }))
}
const snapshot = laboratory('svc.overview(user)')
const user = {username:'tester', role:'admin'}

test('renderiza as 18 telas com o contrato do serviço local', () => {
  const data = prepare(snapshot)
  assert.equal(Object.keys(titles).length,18)
  assert.equal(snapshot.simulated,true)
  for (const page of Object.keys(titles)) {
    const output = page==='dashboard' ? dashboard(data,{}) : page==='provision' ? provision(data,user) :
      listing(page,baseQuery(),data[page],user)
    assert.ok(output.markup.length > 30,page)
    assert.doesNotMatch(output.markup,/\[object Object\]|undefined|NaN|Infinity/,page)
  }
  const details = onuDetails(data.onus[0]).markup
  assert.match(details,/INVP0000A002/)
  assert.match(details,/-20,557/)
  assert.match(details,/SMARTOLT-1G-UP/)
  assert.equal(data.ports[0].working,2)
  assert.equal(data.ports[10].admin,'disabled')
})

test('mostra ausência de coleta e diferencia estados antigos de medições atuais', () => {
  const blank = structuredClone(snapshot)
  blank.olts[0].last_sync = null
  blank.olts[0].status = 'unknown'
  for (const key of ['ports','onus','pending','history']) blank[key] = []
  const empty = dashboard(prepare(blank),{}).markup
  assert.match(empty,/Aguardando o inventário/)
  assert.match(empty,/Sem dados de distribuição/)
  assert.match(empty,/<strong>—<\/strong>/)
  const old = structuredClone(snapshot)
  old.olts[0].status = 'offline'
  const data = prepare(old)
  assert.equal(data.onus[0].last_state,'working')
  assert.equal(data.onus[0].state,'unknown')
  assert.equal(data.onus[0].signal,'Indisponível')
  assert.equal(data.ports[0].working,0)
  old.olts[0].status = 'online'
  // A classificação é calculada no servidor. O painel só a traduz.
  old.onus[0].signal_class = 'not_queried'
  old.onus[1].signal_class = 'critical'
  const partiallyFresh = prepare(old)
  assert.equal(partiallyFresh.onus[0].signal,'Não consultado')
  assert.equal(partiallyFresh.onus[1].signal,'Crítico')
  old.onus[1].signal_class = 'normal'
  old.onus[1].rx_dbm = -21.5
  const normal = prepare(old).onus[1]
  assert.equal(normal.signal,'Normal')
  assert.equal(normal.rx,-21.5)
})

test('mostra andamento da importação, impacto e intervalos separados', () => {
  const fixture = structuredClone(snapshot)
  const olt = fixture.olts[0]
  olt.optical_interval = 1800
  olt.progress = {total:279, detailed:100, remaining:179, batch:15, rx_read:279, cycles_left:12, eta_seconds:21600,
    lap_seconds:34200, signal:{normal:230, critical:3, not_queried:20, unavailable:26}}
  olt.impact = {state:{runs:96, failed:0, avg_seconds:35.1, max_seconds:40, avg_commands:36, last_at:null},
    optical:{runs:0, failed:0, avg_seconds:null, max_seconds:null, avg_commands:null, last_at:null}, busy_percent:3.9}
  const out = dashboard(prepare(fixture),{}).markup
  assert.match(out,/Detalhes individuais/)
  assert.match(out,/100 \/ 279/)
  assert.match(out,/179 pendentes/)
  assert.match(out,/Estado a cada/)
  assert.match(out,/óptico a cada 30 min/)
  assert.match(out,/ocupa 3,9% do tempo/)
  assert.match(out,/20 não consultado/)
  assert.doesNotMatch(out,/\[object Object\]|undefined|NaN|Infinity/)
  const form = oltForm(olt,user).markup
  assert.match(form,/name="optical_interval"/)
})

test('filtros compostos e contagem de serviços em duas VLANs', () => {
  const fixture = structuredClone(snapshot)
  fixture.onus[0].services.push({service_port:2,user_vlan:555,vlan:908})
  const data = prepare(fixture)
  const query = baseQuery()
  query.filter = {pon:'1/8/1',vlan:'908',state:'working'}
  query.text = 'invp'
  const rows = matching(data.onus,query)
  assert.equal(rows.length,1)
  assert.equal(data.vlans.find(v=>v.vlan===908).count,1)
  const csv = csvContent('onus',rows)
  assert.match(csv,/555 → 908/)
  assert.doesNotMatch(csv,/MSTC0000A003/)
})

test('paginação, ordenação numérica e exportação de todas as linhas filtradas', () => {
  const data = prepare(snapshot)
  const rows = Array.from({length:35},(_,i)=>({...data.onus[0], name:'Cliente'+i, onu_id:i+1}))
  const q = {...baseQuery(), sort:'onu_id', reverse:true, page:2}
  const rendered = listing('onus',q,rows,user).markup
  assert.match(rendered,/21–35 de 35/)
  assert.match(rendered,/Cliente14</)
  assert.doesNotMatch(rendered,/Cliente34</)
  const csv = csvContent('onus',matching(rows,q))
  assert.equal(csv.split('\r\n').length,36)
  assert.ok(csv.indexOf('Cliente34')<csv.indexOf('Cliente14'))
})

test('isola duas OLTs com porta e ID iguais e não cruza sugestões', () => {
  const fixture = structuredClone(snapshot)
  fixture.olts.push({...fixture.olts[0],id:'laboratorio',name:'Laboratório'})
  fixture.onus.push({...fixture.onus[0],olt_id:'laboratorio',template:'outro'})
  assert.equal(prepare(fixture,'laboratorio').onus.length,1)
  assert.equal(prepare(fixture,'amaro').onus.length,2)
})

test('escapa valores em atributos, marcação e CSV, mantendo números negativos', () => {
  const text = '"<img src=x onerror=alert(1)>'
  const out = html`<div title="${text}">${[text,html`<strong>${text}</strong>`]}</div>`
  assert.doesNotMatch(out.markup,/<img/)
  assert.match(out.markup,/&quot;&lt;img/)
  const rows = [{...snapshot.onus[0], name:' \t=1+2', description:'+"x";y'}]
  assert.match(csvContent('onus',rows),/"' \t=1\+2"/)
  assert.match(csvContent('onus',rows),/"'\+""x"";y"/)
  assert.match(csvContent('onus',rows),/"-17.774"/)
})

test('a ficha de uma OLT fixa o endereço, o usuário e a chave de host', () => {
  for (const id of ['amaro','outra']) {
    const output = oltForm({...snapshot.olts[0],id}).markup
    for (const key of ['host','ssh_port','fingerprint','username','id']) {
      assert.match(output,new RegExp('name="'+key+'"[^>]*readonly'))
    }
    assert.match(output,/name="legacy"[^>]*disabled/)
  }
})

test('autorização: nada é pré-escolhido pelo serial e leitores não têm acesso', () => {
  const data = prepare(snapshot)
  const row = data.pending[0]
  assert.match(provision(data,{role:'viewer'}).markup,/Apenas operadores/)
  assert.doesNotMatch(listing('pending',baseQuery(),data.pending,{role:'viewer'}).markup,/data-action="simulate"/)
  const page = provision(data,user).markup
  assert.match(page,/execução acontece somente no simulador/)
  assert.match(provision(prepare({...snapshot,simulated:false}),user).markup,/nada é enviado à OLT/)
  for (const text of ['TEST00000001','Slot','Porta GPON','1/8/1','Vista desde','Buscar agora']) assert.ok(page.includes(text),text)
  const options = laboratory('svc.provisioning.options("amaro", "1/8/1")')
  const form = planForm(row,options,data.templates).markup
  for (const name of ['model','template','name','description','vlan','user_vlan','upload','download','onu_id']) assert.match(form,new RegExp('name="'+name+'"'),name)
  // modelo, template, VLAN e perfis começam vazios; só o ID livre vem escolhido
  for (const name of ['model','template','vlan','upload','download']) assert.match(form,new RegExp('name="'+name+'" required>\\s*<option value="" selected'),name)
  assert.match(form,/<option value="1" selected/)
  assert.doesNotMatch(form,/<option value="48"/)
  assert.match(suggest(options,'').markup ?? suggest(options,''),/Escolha o modelo/)
  const combos = suggest(options,'HGU-MITRA/ASKY').markup
  assert.match(combos,/veip-v1/)
  assert.match(combos,/data-action="use-combo"/)
})

test('autorização: prévia, confirmação, bloqueio em produção e verificação sem afirmar internet', () => {
  const row = prepare(snapshot).pending[0]
  const body = planBody(row,{name:'João Luz',description:'',model:'HGU-MITRA/ASKY',template:'veip-v1',
    onu_id:'1',vlan:'10',user_vlan:'10',upload:'SMARTOLT-1G-UP',download:'SMARTOLT-1G-DOWN'})
  assert.equal(body.name,'Joao_Luz')
  const op = laboratory('svc.provisioning.draft(user, payload)',body)
  const preview = operationView(op,user).markup
  for (const text of ['name Joao_Luz','onu 1 type HGU-MITRA/ASKY sn TEST00000001','approve-form','Digite o serial','type="password"','Sem <code>write</code>'])
    assert.ok(preview.includes(text),text)
  assert.doesNotMatch(op.register_commands.concat(op.service_commands).join('\n'),/\bwrite\b/)
  assert.doesNotMatch(operationView(op,{role:'operator',username:'o'}).markup,/approve-form/)
  const blocked = operationView({...op,state:'approved',executable:false},user).markup
  assert.match(blocked,/modo somente leitura/)
  assert.doesNotMatch(blocked,/data-action="run-op"/)
  assert.match(operationView({...op,state:'approved'},user).markup,/data-action="run-op"/)
  const good = {checked:true,registered:true,configured:true,template:true,gpon_state:'working',onu_rx:-19.5,internet:'nao_verificada'}
  const shown = verification(good).markup
  assert.match(shown,/ONU autorizada na OLT/)
  assert.match(shown,/Internet do cliente funcionando/)
  assert.match(shown,/Não verificado/)
  assert.match(shown,/não significa cliente navegando/)
  const failed = operationView({...op,state:'uncertain',result:{reconciliation:{...good,configured:false}}},user).markup
  assert.match(failed,/resolve-form/)
  assert.match(failed,/Nada é repetido ou desfeito automaticamente/)
  assert.match(operationsList([op]).markup,/TEST00000001/)
  assert.doesNotMatch(preview+blocked+shown+failed,/\[object Object\]|undefined|NaN/)
})

test('gráficos de disponibilidade e potência ignoram valores ausentes', () => {
  const historical = snapshot.history
  assert.match(lineChart(historical,false).markup,/100 %/)
  assert.match(lineChart(historical).markup,/dBm/)
  assert.match(lineChart([{kind:'optical',onu_rx:null}]).markup,/Nenhuma medição/)
  assert.match(lineChart([{kind:'availability',online:0,total:0}],false).markup,/Nenhuma medição/)
  const outage = [100,null,98].map((online,i)=>({
    at:'2026-01-01T00:0'+i+':00Z', kind:'availability', online, total:100
  }))
  const graph = lineChart(outage,false).markup
  assert.equal(graph.match(/<polyline/g).length,2)
  assert.match(graph,/Coletas sem medição válida · 1/)
})

test('registros retidos após ausência não duplicam ocupação nem totais',()=>{
  const input=structuredClone(snapshot)
  input.onus.push({...input.onus[0],present:false,stale:true})
  const data=prepare(input)
  assert.equal(data.onus.length,2)
  assert.equal(data.ports[0].count,2)
})

test('gráfico de Rx: períodos, lacunas sem leitura e perda de sinal real', () => {
  const t = (h) => new Date(Date.UTC(2026,11,15,0,0,0) + h*3600e3).toISOString()
  const base = {period:'24h', resolution:'raw', since:t(0), until:t(24), gap_seconds:5400, rx_limit:-27, events:[], outages:[]}
  const pts = hs => hs.map(h=>({t:t(h), n:1, avg:-20-h/10, min:-20-h/10, max:-20-h/10}))
  const continuous = rxChart({...base, points:pts([1,1.5,2,2.5])}).markup
  assert.equal((continuous.match(/<polyline/g)||[]).length,1)
  assert.match(continuous,/leituras individuais/)
  // 10 horas sem leitura: a linha é cortada e o texto avisa
  const gap = rxChart({...base, points:pts([1,1.5,12,12.5])}).markup
  assert.equal((gap.match(/<polyline/g)||[]).length,2)
  assert.match(gap,/1 interrupção sem leitura/)
  assert.doesNotMatch(gap,/<rect[^>]*opacity/)
  // LOS aparece como faixa e evento, sem confundir com a lacuna
  const los = rxChart({...base, points:pts([1,1.5,12,12.5]), outages:[{kind:'los',at:t(3),to:t(11)}],
    events:[{at:t(3),kind:'los',rx:null,prev:null},{at:t(11),kind:'recovery'},{at:t(12),kind:'critical',rx:-28,prev:-20}]}).markup
  assert.match(los,/Perda de sinal \(LOS\)/)
  assert.match(los,/var\(--red\)/)
  assert.match(los,/Recuperação/)
  assert.match(los,/Sinal crítico · -28|Sinal crítico/)
  assert.doesNotMatch(los,/sem leitura \(linha cortada\)/)  // a lacuna é explicada pelo LOS
  assert.match(rxChart({...base, points:pts([1,8,16])}).markup,/2 interrupções sem leitura/)
  // Faixa mín-máx só em séries consolidadas
  const hourly = rxChart({...base, period:'30d', resolution:'hour', points:[{t:t(1),n:2,avg:-21,min:-23,max:-19},{t:t(2),n:2,avg:-22,min:-24,max:-20}]}).markup
  assert.match(hourly,/médias por hora/)
  assert.match(hourly,/fill="var\(--violet\)" opacity=".16"/)
  // Estados vazios distinguem ausência de leitura de perda de sinal
  assert.match(rxChart({...base, points:[]}).markup,/Nenhuma leitura neste período/)
  assert.match(rxChart({...base, points:[], outages:[{kind:'los',at:t(0),to:null}]}).markup,/perda de sinal \(LOS\)/)
  assert.match(rxChart({...base, points:[], outages:[{kind:'dying_gasp',at:t(0),to:null}]}).markup,/fora de operação/)
  assert.doesNotMatch(continuous+gap+los+hourly,/\[object Object\]|undefined|NaN|Infinity/)
  const tabs = periodTabs('7d','modal').markup
  for (const key of Object.keys(periods)) assert.match(tabs,new RegExp('data-period="'+key+'"'))
  assert.deepEqual(Object.keys(periods),['24h','7d','30d','90d','1y'])
  assert.match(tabs,/data-period="7d" aria-pressed="true"/)
})

test('reprovisionamento: só admin, conteúdo escapado e sem execução em produção', async () => {
  const { maintenance, replacementView } = await import('../frontend/maintenance.js')
  assert.equal(maintenance({olts:[],simulated:false}, {role:'operator'}), null)
  const op = {op_id:'a'.repeat(32), kind:'remove', state:'preview', executable:false, result:{}, events:[],
    backup:{serial:'TEST00000007', pon:'1/8/2', onu_id:7, name:'<img src=x>', model:'M', template:'veip-v1', vlan:10, user_vlan:10,
      upload:'U', download:'D', registration:'onu 7 type M sn TEST00000007', interface:['name <img src=x>'], omci:[], gpon_state:'working', onu_rx:null, taken_at:'2026-12-16T00:00:00Z'},
    commands:{deprovision:['no onu 7'], register:[], service:[]}}
  const page = replacementView(op).markup
  assert.doesNotMatch(page, /<img/)
  assert.match(page, /modo somente leitura/)
  assert.doesNotMatch(page, /replace-run-form/)
  assert.match(replacementView({...op, executable:true}).markup, /replace-run-form/)
  assert.doesNotMatch(page, /undefined|NaN|\[object Object\]/)
})

test('rotas que leem a OLT não desistem antes do servidor', async () => {
  const { OLT_READS, timeoutFor } = await import('../frontend/ui.js')
  for (const route of ['approve','check','discover','onu_live']) {
    assert.ok(OLT_READS.includes(route), route)
    assert.ok(timeoutFor(route) > 300000, route + ' precisa cobrir a espera da trava de sessão')
  }
  assert.equal(timeoutFor('overview'), 20000)
})

test('progresso da leitura em segundo plano', async () => {
  const { jobView } = await import('../frontend/maintenance.js')
  const running = jobView({job_id:'a', kind:'backup', state:'running', step:'Conferindo as portas GPON', done:4, total:22, seconds:7}).markup
  assert.match(running, /<progress max="22" value="4"/)
  assert.match(running, /4 de 22 · 7 s/)
  assert.match(jobView({state:'failed', error:'<b>x</b>'}).markup, /&lt;b&gt;/)
  assert.equal(jobView({state:'done'}), null)
})
