import test from 'node:test'
import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { html } from '../frontend/ui.js'
import { dashboard, lineChart } from '../frontend/charts.js'
import { baseQuery, csvContent, listing, matching, onuDetails, prepare, titles } from '../frontend/pages.js'
import { oltForm, planBody, planForm, preview, provision, suggest } from '../frontend/forms.js'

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
  const data = prepare(fixture)
  data.onus[1].pon='1/8/2'
  data.onus[1].template='distante'
  const suggested = suggest(data.onus,data.pending[0],data.onus[0].model)
  assert.match(suggested.markup,/veip-v1/)
  assert.doesNotMatch(suggested.markup,/distante|outro/)
  data.onus[0].stale=true
  assert.match(suggest(data.onus,data.pending[0],data.onus[0].model).markup,/distante/)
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

test('oculta simulação para leitores e valida payload da interface no serviço Python', () => {
  const data = prepare(snapshot)
  const row = data.pending[0]
  assert.match(provision(data,{role:'viewer'}).markup,/Apenas operadores/)
  assert.doesNotMatch(listing('pending',baseQuery(),data.pending,{role:'viewer'}).markup,/data-action="simulate"/)
  assert.match(planForm(data,row,[1,2]).markup,/name="onu_id"/)
  const body = planBody(row,{name:'João Luz',description:'',model:'HGU-MITRA/ASKY',template:'veip-v1',
    onu_id:'1',vlan:'10',user_vlan:'10',upload:'SMARTOLT-1G-UP',download:'SMARTOLT-1G-DOWN'})
  assert.equal(body.name,'Joao_Luz')
  const response = laboratory('svc.simulate(user, payload, reserve=True)',body)
  assert.equal(response.read_only,true)
  assert.match(preview(response).markup,/name Joao_Luz/)
  assert.doesNotMatch(preview(response).markup,/\bwrite\b/)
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
