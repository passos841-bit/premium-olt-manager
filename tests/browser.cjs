const { chromium } = require('playwright')
const { spawn } = require('node:child_process')
const { once } = require('node:events')
const { randomBytes } = require('node:crypto')
const { mkdirSync } = require('node:fs')
const { strict: assert } = require('node:assert')
const delay = require('node:timers/promises').setTimeout

async function test() {
  const browser = await chromium.launch({headless:true,channel:'chrome',chromiumSandbox:process.getuid&&process.getuid()!==0})
  const child = spawn(process.env.PYTHON||'python3',['-m','tests.serve_browser'],{stdio:['pipe','pipe','inherit']})
  const password = randomBytes(24).toString('base64url')
  child.stdin.end(password+'\n')
  try {
    const port = Number(await Promise.race([
      once(child.stdout,'data').then(([line])=>String(line).trim()),
      once(child,'exit').then(()=>0)
    ]))
    assert.ok(port > 0 && port < 65536, 'Servidor de teste indisponível')
    const origin = 'https://127.0.0.1:'+port
    const page = await browser.newPage({ignoreHTTPSErrors:true,viewport:{width:1440,height:960}})
    page.setDefaultTimeout(10000)
    const errors = []
    page.on('pageerror',e=>errors.push(e.name))
    await page.route('**/*', route => {
      if (new URL(route.request().url()).origin===origin) return route.continue()
      return route.abort()
    })
    for (let i=0; i<30; i++) {
      try { if ((await page.request.get(origin+'/health')).ok()) break } catch {}
      await delay(200)
    }
    await page.goto(origin)
    const click = selector => page.locator(selector).click()
    const nav = name => click('nav a[href="#'+name+'"]')
    mkdirSync('artifacts',{recursive:true})
    await page.locator('#login-form').waitFor()
    await page.screenshot({path:'artifacts/login.png'})
    await page.locator('[name=username]').fill('browser')
    await page.locator('[name=password]').fill(password)
    await page.getByRole('button',{name:'Entrar no painel'}).click()
    await page.locator('.banner.demo').waitFor()
    await page.screenshot({path:'artifacts/dashboard.png',fullPage:true})
    await click('.top [data-action=theme]')
    assert.equal(await page.locator('html').getAttribute('data-theme'),'light')
    const links = await page.locator('nav a').evaluateAll(nodes=>nodes.map(n=>n.hash.slice(1)))
    assert.equal(links.length,18)
    for (const key of links) {
      await nav(key)
      await page.locator('nav [aria-current=page][href="#'+key+'"]').waitFor()
      assert.ok((await page.locator('main h1').textContent()).trim())
    }
    await nav('onus')
    await page.locator('#search').fill('INVP')
    assert.equal(await page.locator('tbody tr').count(),1)
    await click('[data-action=details]')
    await page.getByText('-20,557',{exact:false}).first().waitFor()
    await page.keyboard.press('Escape')
    const [download] = await Promise.all([page.waitForEvent('download'),click('[data-action=export]')])
    assert.match(download.suggestedFilename(),/onus.*csv$/)
    await nav('pending')
    await click('[data-action=simulate]')
    for (const [key,value] of Object.entries({model:'HGU-MITRA/ASKY',template:'veip-v1',vlan:'10',
            upload:'SMARTOLT-1G-UP',download:'SMARTOLT-1G-DOWN'})) {
      await page.locator('[name='+key+']').selectOption(value)
    }
    await page.locator('[name=name]').fill('Cliente teste')
    await page.locator('[name=user_vlan]').fill('10')
    await page.locator('#simulate-form input[type=checkbox]').check()
    await click('#simulate-form button[type=submit]')
    await page.locator('.preview pre').waitFor()
    assert.doesNotMatch(await page.locator('.preview pre').textContent(),/\bwrite\b/)
    await nav('olts')
    await click('[data-action=edit]')
    assert.ok(await page.locator('[name=host]').evaluate(node=>node.readOnly))
    await page.keyboard.press('Escape')
    await nav('dashboard')
    await page.setViewportSize({width:390,height:844})
    await click('.top [data-action=panel]')
    await nav('monitor')
    await page.locator('#search').waitFor()
    assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth))
    await page.screenshot({path:'artifacts/mobile.png',fullPage:true})
    await click('.top [data-action=panel]')
    await click('[data-action=logout]')
    await page.locator('#login-form').waitFor()
    assert.deepEqual(errors,[])
    console.log('Playwright validou 18 páginas, simulação e navegação móvel.')
  } finally {
    child.kill('SIGTERM')
    await browser.close()
  }
}
test().catch(e=>{console.error(e.message.split('\n')[0]); process.exitCode=1})
