/** Somente fragmentos construídos por html são interpolados sem escape. */
class Fragment {
  /** @param {string} markup */
  constructor(markup) { this.markup = markup }
}
const entities = { '&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;' }
/** @param {unknown} value @returns {string} */
function escaped(value) {
  if (value instanceof Fragment) return value.markup
  if (Array.isArray(value)) return value.map(escaped).join('')
  return String(value ?? '').replace(/[&<>"']/g, c => entities[c])
}

/** @param {TemplateStringsArray} parts @param {...unknown} args */
export function html(parts, ...args) {
  return new Fragment(parts.reduce((s, p, i) => s + p + escaped(args[i]), ''))
}

/** @param {Element} node @param {Fragment} fragment */
export function render(node, fragment) {
  if (!(fragment instanceof Fragment)) throw new TypeError('Fragmento inválido')
  node.innerHTML = fragment.markup
}
export const $ = selector => document.querySelector(selector)
export const number = n => Number.isFinite(n) ? n.toLocaleString('pt-BR', {maximumFractionDigits:3}) : '—'
export const date = (at, timeOnly = false) => {
  if (!at) return '—'
  const d = new Date(typeof at === 'number' && at < 1e12 ? at * 1000 : at)
  if (!Number.isFinite(d.getTime())) return '—'
  return d.toLocaleString('pt-BR', { ...(timeOnly ? {} : {day:'2-digit',month:'2-digit',year:'numeric'}), hour:'2-digit',minute:'2-digit', second:'2-digit' })
}

const paths = {
  dashboard:'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z',
  olt:'M3 4h18v6H3z M3 14h18v6H3z M7 7h.2M7 17h.2 M11 7h.2M11 17h.2',
  cards:'M5 5h14v14H5z M9 9h6v6H9z M8 2v3m4-3v3m4-3v3M2 8h3m-3 4h3m-3 4h3M8 19v3m4-3v3m4-3v3M19 8h3m-3 4h3m-3 4h3',
  ports:'M3 6h18v14H3zM7 6V3h10v3M7 14v3m3-3v3m4-3v3m3-3v3',
  onus:'M3 13h18v7H3z M6.5 16.5h.2m3.3 0h.2M12 13v-3M8 8q4-4 8 0M5 5q7-6 14 0',
  pending:'M12 2a10 10 0 1 1 0 20 10 10 0 1 1 0-20M12 7v5l3 2',
  models:'M12 2 3 7v10l9 5 9-5V7zM3 7l9 5 9-5M12 12v10M8 5l9 5',
  profiles:'M4 19a10 10 0 1 1 16 0zM12 15l5-6 M6 13h1m5-6v1m5 5h1',
  vlans:'M9 2h6v6H9zM2 16h6v6H2zM16 16h6v6h-6zM12 8v4m-7 4v-4h14v4',
  templates:'M5 2h10l4 4v16H5z M14 2v5h5 M9 11h6M9 15h6M9 19h3',
  provision:'M4 4h11v11H4zM9.5 7v5M7 9.5h5 M9 19h10V9',
  monitor:'M2 12h5l3-9 4 18 3-9h5',
  alarms:'M3 18h18l-2-3v-5a7 7 0 1 0-14 0v5zM10 21q2 2 4 0M12 2V1',
  history:'M3 11a9 9 0 1 1 2 7M3 5v6h6M12 7v5l4 2',
  backups:'M4 6c0-5 16-5 16 0s-16 5-16 0v12c0 5 16 5 16 0V6M4 12c0 5 16 5 16 0',
  users:'M14 8a4 4 0 1 1-8 0 4 4 0 1 1 8 0zM3 21c0-8 14-8 14 0M17 4a4 4 0 0 1 0 8M18 15q4 1 4 6',
  audit:'M12 2 4 5v6q0 7 8 11 8-4 8-11V5zM8 12l3 3 5-6',
  settings:'M3 7h7m4 0h7M3 17h12m4 0h2M14 7a2 2 0 1 1-4 0 2 2 0 1 1 4 0 M19 17a2 2 0 1 1-4 0 2 2 0 1 1 4 0',
  panel:'M3 4h18v16H3zM9 4v16',
  search:'M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0M15 15l6 6',
  moon:'M20 15A9 9 0 0 1 9 3a9.5 9.5 0 1 0 11 12Z',
  sun:'M17 12a5 5 0 1 1-10 0 5 5 0 1 1 10 0M12 1v2m0 18v2M1 12h2m18 0h2M4 4l1.5 1.5M18.5 18.5L20 20M4 20l1.5-1.5M18.5 5.5L20 4',
  refresh:'M4 10a8 8 0 0 1 15-3l2 3m0-6v6h-6M20 14a8 8 0 0 1-15 3l-2-3m0 6v-6h6',
  logout:'M10 4H4v16h6M9 12h12m-5-5 5 5-5 5',
  up:'M12 20V4m-6 6 6-6 6 6',
  down:'M12 4v16m-6-6 6 6 6-6',
  left:'M15 5l-7 7 7 7',
  right:'M9 5l7 7-7 7',
  close:'M5 5l14 14M5 19 19 5',
  export:'M12 3v12m-5-5 5 5 5-5M4 16v5h16v-5',
  lock:'M5 10h14v11H5zM8 10V7a4 4 0 0 1 8 0v3M12 14v3',
  plus:'M12 4v16M4 12h16',
  signal:'M4 20v-3m5 3v-7m5 7V9m5 11V4',
  alert:'M12 3 2 21h20zM12 10v4m0 3v.2',
  eye:'M2 12q10-15 20 0-10 15-20 0zM15 12a3 3 0 1 1-6 0 3 3 0 1 1 6 0',
  check:'M4 12l5 5L20 6',
  arrow:'M3 12h18m-7-7 7 7-7 7',
  power:'M12 2v9M7 5a9 9 0 1 0 10 0',
  chart:'M3 3v18h18M7 15l4-5 4 2 5-6',
}

export const icon = (key, size=18) => html`<svg aria-hidden="true" width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="${paths[key]}"/></svg>`
export const iconButton = (action, title, key=action) => html`<button type="button" class="square" data-action="${action}" title="${title}" aria-label="${title}">${icon(key)}</button>`
export const brand = html`<div class="brand"><img src="./brand.svg" alt="" width="38" height="38"><span>PREMIUM<small>OLT MANAGER</small></span></div>`
export const empty = (msg, key='chart') => html`<div class="empty">${icon(key,24)}<span>${msg}</span></div>`
export const badge = (text, type='') => html`<span class="badge ${type}">${text}</span>`
export const option = (value, text, current) => html`<option value="${value}" ${String(value) === String(current) ? 'selected' : ''}>${text}</option>`
export const themeButton = () => document.documentElement.dataset.theme === 'dark'
  ? iconButton('theme', 'Usar tema claro', 'sun') : iconButton('theme', 'Usar tema escuro', 'moon')

// Estas rotas leem a OLT dentro da requisição: o backup individual leva ~35 s na C300 e o servidor
// ainda pode esperar até 300 s por outra sessão. As demais respondem só com o banco.
export const OLT_READS = ['replace_prepare','replace_approve','replace_check','approve','check','discover']
export const timeoutFor = endpoint => OLT_READS.includes(endpoint) ? 360000 : 20000
