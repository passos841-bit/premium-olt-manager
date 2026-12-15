// Percorre as 18 telas com uma cópia local do inventário real (REAL_SNAPSHOT, JSON).
// Sem OLT, sem credenciais, sem conta real. Falha em qualquer erro de console ou texto inválido.
const { chromium } = require('playwright')
const { spawn } = require('node:child_process')
const { once } = require('node:events')
const { randomBytes } = require('node:crypto')
const { readFileSync } = require('node:fs')
const { strict: assert } = require('node:assert')
const delay = require('node:timers/promises').setTimeout

const data = JSON.parse(readFileSync(process.env.REAL_SNAPSHOT, 'utf8'))
const count = (rows, f) => rows.filter(f).length
const expected = {
  onus: data.onus.length,
  working: count(data.onus, o => o.state === 'working'),
  los: count(data.onus, o => o.state === 'LOS'),
  dying: count(data.onus, o => o.state === 'DyingGasp'),
  critical: count(data.onus, o => o.signal_class === 'critical'),
  normal: count(data.onus, o => o.signal_class === 'normal'),
  notQueried: count(data.onus, o => o.signal_class === 'not_queried'),
  ports: data.ports.length, models: data.models.length,
}
const BAD = /\[object Object\]|undefined|NaN|Infinity|null\b/

async function test() {
  const browser = await chromium.launch({headless:true, channel:'chrome', chromiumSandbox:process.getuid && process.getuid() !== 0})
  const child = spawn(process.env.PYTHON || 'python3', ['-m','tests.serve_real_copy'], {stdio:['pipe','pipe','inherit'], env:process.env})
  const password = randomBytes(24).toString('base64url')
  child.stdin.end(password + '\n')
  const report = {}
  try {
    const port = Number(await Promise.race([once(child.stdout,'data').then(([l]) => String(l).trim()), once(child,'exit').then(() => 0)]))
    assert.ok(port > 0 && port < 65536, 'Servidor de teste indisponível')
    const origin = 'https://127.0.0.1:' + port
    const page = await browser.newPage({ignoreHTTPSErrors:true, viewport:{width:1440, height:960}})
    page.setDefaultTimeout(10000)
    const problems = []
    page.on('pageerror', e => problems.push('pageerror ' + e.name))
    page.on('console', m => { if (['error','warning'].includes(m.type())) problems.push('console ' + m.text().slice(0, 120)) })
    let phase = 'login'
    page.on('framenavigated', f => { if (process.env.DEBUG_NAV) console.error('nav', f.url().replace(/:\d+/, ''), phase) })
    page.on('requestfailed', r => problems.push('requestfailed ' + r.method() + ' ' + (r.headers()['sec-fetch-dest']||'') + ' ' + r.resourceType() + new URL(r.url()).pathname + ' ' + r.failure()?.errorText + ' @' + phase + ' ' + page.url().split('#')[1]))
    await page.route('**/*', route => new URL(route.request().url()).origin === origin ? route.continue() : route.abort())
    for (let i = 0; i < 30; i++) { try { if ((await page.request.get(origin + '/health')).ok()) break } catch {} await delay(200) }
    await page.goto(origin)
    await page.locator('#login-form').waitFor()
    await page.locator('[name=username]').fill('browser')
    await page.locator('[name=password]').fill(password)
    await page.getByRole('button', {name:'Entrar no painel'}).click()
    await page.locator('nav a').first().waitFor()
    const nav = key => page.locator('nav a[href="#' + key + '"]').click()
    const links = await page.locator('nav a').evaluateAll(n => n.map(a => a.hash.slice(1)))
    assert.equal(links.length, 18)
    const total = async () => {
      const text = await page.locator('.pagination span').first().textContent().catch(() => '')
      return Number((/de (\d+)/.exec(text) || [])[1] ?? 0)
    }
    phase = 'paginas'
    for (const key of links) {
      await nav(key)
      await page.locator('nav [aria-current=page][href="#' + key + '"]').waitFor()
      assert.ok((await page.locator('main h1').textContent()).trim(), key)
      await delay(150)
      const text = await page.locator('main').innerText()
      assert.doesNotMatch(text, BAD, 'texto inválido em ' + key)
      report[key] = await total()
    }
    phase = 'dashboard'
    // Dashboard
    await nav('dashboard')
    const dash = await page.locator('main').innerText()
    assert.match(dash, new RegExp(String(expected.onus)))
    assert.match(dash, /Coleta e impacto na OLT/)
    assert.match(dash, new RegExp(`${expected.onus} / ${expected.onus}`), 'progresso dos detalhes')
    assert.match(dash, /Importação completa/)
    assert.match(dash, /óptico a cada/)
    phase = 'onus'
    // ONUs
    await nav('onus')
    assert.equal(await total(), expected.onus)
    const filter = async (name, value) => { await page.locator(`select[data-filter=${name}]`).selectOption({label:value}) ; await delay(120) }
    await filter('state', 'Working'); assert.equal(await total(), expected.working)
    await page.locator('[data-action=reset]').click()
    await filter('signal', 'Crítico'); assert.equal(await total(), expected.critical)
    await page.locator('[data-action=reset]').click()
    await filter('signal', 'Normal'); assert.equal(await total(), expected.normal)
    await page.locator('[data-action=reset]').click()
    const signals = await page.locator('select[data-filter=signal] option').allTextContents()
    report.signalOptions = signals
    const [download] = await Promise.all([page.waitForEvent('download'), page.locator('[data-action=export]').click()])
    const csv = readFileSync(await download.path(), 'utf8').trim().split(/\r?\n/)
    assert.equal(csv.length, expected.onus + 1, 'linhas do CSV')
    await page.locator('[data-action=details]').first().click()
    await page.locator('.facts').waitFor()
    assert.doesNotMatch(await page.locator('.facts').innerText(), BAD)
    // Gráfico de Rx por período: cada aba carrega a série ou mostra um estado vazio explicado
    await page.locator('#rx-series svg, #rx-series .empty').first().waitFor()
    for (const period of ['24h','7d','30d','90d','1y']) {
      await page.locator(`.tabs[data-scope=modal] [data-period="${period}"]`).click()
      await page.locator(`.tabs[data-scope=modal] [data-period="${period}"][aria-pressed=true]`).waitFor()
      await page.locator('#rx-series svg, #rx-series .empty').first().waitFor()
      await delay(150)
      assert.doesNotMatch(await page.locator('#rx-series').innerText(), BAD, 'gráfico Rx ' + period)
    }
    report.rxChart = (await page.locator('#rx-series').innerText()).slice(0, 80)
    await page.keyboard.press('Escape')
    // Portas, modelos, alarmes
    await nav('ports'); assert.equal(await total(), expected.ports)
    await nav('models'); assert.equal(await total(), expected.models)
    await nav('alarms'); assert.ok(await total() >= expected.los + expected.dying, 'alarmes ' + await total())
    // OLTs e configurações trazem os dois intervalos
    await nav('olts'); assert.match(await page.locator('main').innerText(), /Última coleta óptica/)
    await nav('settings'); assert.match(await page.locator('main').innerText(), /Coleta óptica \(s\)/)
    await page.locator('[data-action=edit]').click()
    assert.equal(await page.locator('[name=optical_interval]').inputValue(), '1800')
    await page.keyboard.press('Escape')
    phase = 'movel'
    // Móvel
    await page.setViewportSize({width:390, height:844})
    for (const key of ['dashboard','onus','monitor']) {
      await page.evaluate(k => { location.hash = '#' + k }, key)
      await page.locator('main h1').waitFor()
      await delay(200)
      assert.doesNotMatch(await page.locator('main').innerText(), BAD, 'texto inválido no modo móvel em ' + key)
    }
    assert.deepEqual(problems.filter(p => !/401/.test(p) && !/requestfailed GET\s+fetch\/api\/me net::ERR_ABORTED/.test(p)), [], 'erros de navegador')
    report.esperado = expected
  } finally {
    child.kill()
    await browser.close()
  }
  console.log(JSON.stringify(report))
}
test().catch(e => { console.error(e.message); process.exit(1) })
