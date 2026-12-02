// Shared navigation and helpers for every Drizzy page.
(() => {
  const fonts = document.createElement('link');
  fonts.rel = 'stylesheet';
  fonts.href = 'https://fonts.googleapis.com/css2?family=Bricolage+Grotesque:opsz,wght@12..96,500..800&family=Instrument+Sans:wght@400..700&family=JetBrains+Mono:wght@400;500;600&display=swap';
  document.head.append(fonts);
  const style = document.createElement('style');
  style.textContent = `
  .dz-nav{position:sticky;top:0;z-index:20;display:flex;align-items:center;gap:22px;padding:12px 24px;background:rgba(12,16,20,.86);backdrop-filter:blur(10px);border-bottom:1px solid #27323f;font:500 14px "Instrument Sans","Avenir Next",sans-serif}
  .dz-nav .brand{font:800 20px "Bricolage Grotesque","Avenir Next",sans-serif;letter-spacing:-.04em;color:#eef2f8;text-decoration:none;display:flex;align-items:center;gap:9px}
  .dz-nav .brand i{width:11px;height:11px;border-radius:3px;background:#9adecc;box-shadow:14px 0 0 #ffb454;margin-right:14px}
  .dz-nav .links{display:flex;gap:4px;overflow-x:auto;scrollbar-width:none;flex:1}
  .dz-nav .links a{color:#9babbf;text-decoration:none;padding:6px 11px;border-radius:7px;white-space:nowrap}
  .dz-nav .links a:hover{color:#eef2f8;background:#1a222b}
  .dz-nav .links a[aria-current=page]{color:#0d211c;background:#9adecc;font-weight:650}
  .dz-nav .api{color:#9babbf;font:500 12px "JetBrains Mono",ui-monospace,monospace;text-decoration:none;white-space:nowrap}
  @media(max-width:620px){.dz-nav{padding:10px 14px;gap:12px}.dz-nav .api{display:none}}`;
  document.head.append(style);
  const pages = [['/', 'Overview'], ['/forge', 'Forge'], ['/play', 'Watch'], ['/arcade', 'Play'], ['/games', 'Games'],
    ['/runs', 'Runs'], ['/learning', 'Learning'], ['/harness', 'Harness']];
  const nav = document.createElement('nav');
  nav.className = 'dz-nav';
  nav.setAttribute('aria-label', 'Drizzy');
  const brand = document.createElement('a');
  brand.className = 'brand';
  brand.href = '/';
  brand.append(document.createElement('i'), 'Drizzy');
  const links = document.createElement('div');
  links.className = 'links';
  for (const [href, label] of pages) {
    const a = document.createElement('a');
    a.href = href;
    a.textContent = label;
    if (location.pathname === href || (href === '/runs' && location.pathname === '/replay')) a.setAttribute('aria-current', 'page');
    links.append(a);
  }
  const api = document.createElement('a');
  api.className = 'api';
  api.href = '/docs';
  api.textContent = 'API /docs ↗';
  nav.append(brand, links, api);
  document.body.prepend(nav);
})();

window.dz = {
  async get(path) {
    const response = await fetch(path);
    if (!response.ok) throw Error((await response.json().catch(() => ({}))).detail || 'Request failed');
    return response.json();
  },
  async post(path, body) {
    const response = await fetch(path, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)});
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw Error(typeof data.detail === 'string' ? data.detail : 'Request was rejected.');
    return data;
  },
  el(tag, props = {}, ...children) {
    const node = document.createElement(tag);
    for (const [key, value] of Object.entries(props)) {
      if (key === 'class') node.className = value;
      else if (key === 'data') Object.assign(node.dataset, value);
      else if (key.startsWith('on')) node[key] = value;
      else if (value !== null && value !== undefined) node.setAttribute(key, value);
    }
    node.append(...children.filter(child => child !== null && child !== undefined));
    return node;
  },
  num: value => Number(value).toLocaleString('en-US', {maximumFractionDigits: 1}),
  miniGrid(grid) {
    const box = this.el('div', {class: 'minigrid'});
    box.style.gridTemplateColumns = `repeat(${grid[0].length}, 22px)`;
    for (const value of grid.flat()) box.append(this.el('i', {}, value === null || value === 0 ? '' : String(value).slice(0, 2)));
    return box;
  },
};

// ---- motion: scroll reveals, count-ups, cursor glow, loop pulse
(() => {
  const still = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const seen = new WeakSet();
  const io = new IntersectionObserver(entries => {
    for (const entry of entries) if (entry.isIntersecting) { entry.target.classList.add('in'); io.unobserve(entry.target); countUp(entry.target); }
  }, {rootMargin: '0px 0px -8% 0px'});
  function countUp(root) {
    if (still) return;
    for (const node of root.matches?.('.stat') ? [root] : root.querySelectorAll?.('.stat') || []) {
      const text = node.firstChild;
      if (!text || text.nodeType !== 3 || seen.has(node)) continue;
      const raw = text.textContent.trim();
      if (!/^[+-]?[\d,]+(\.\d+)?$/.test(raw)) continue;
      seen.add(node);
      const target = Number(raw.replace(/,/g, '')), decimals = (raw.split('.')[1] || '').length, sign = raw.startsWith('+') ? '+' : '';
      const start = performance.now();
      const tick = now => {
        const t = Math.min(1, (now - start) / 900), eased = 1 - Math.pow(1 - t, 3);
        text.textContent = sign + (target * eased).toLocaleString('en-US', {minimumFractionDigits: decimals, maximumFractionDigits: decimals});
        if (t < 1) requestAnimationFrame(tick); else text.textContent = raw;
      };
      requestAnimationFrame(tick);
    }
  }
  function scan(root = document) {
    if (!document.body.classList.contains('dz')) return;
    let index = 0;
    for (const node of root.querySelectorAll('.card, .block > h2, .block > .sub, .loop, .pipe, .note, .ticker')) {
      if (node.classList.contains('reveal') || node.closest('#build-view, #result, #director, #detail')) continue;
      if (still) { countUp(node); continue; }
      node.classList.add('reveal');
      node.style.setProperty('--d', (index++ % 4) * 70 + 'ms');
      io.observe(node);
    }
  }
  scan();
  new MutationObserver(records => { for (const record of records) for (const node of record.addedNodes) if (node.nodeType === 1) { scan(node.parentElement || document); if (node.matches?.('.stat') || node.querySelector?.('.stat')) setTimeout(() => countUp(node.closest('.reveal.in') || node), 30); } })
    .observe(document.body, {childList: true, subtree: true});
  document.addEventListener('pointermove', event => {
    const card = event.target.closest?.('.card');
    if (!card) return;
    const box = card.getBoundingClientRect();
    card.style.setProperty('--mx', event.clientX - box.left + 'px');
    card.style.setProperty('--my', event.clientY - box.top + 'px');
  }, {passive: true});
  if (!still) for (const loop of document.querySelectorAll('.loop')) {
    const steps = [...loop.children];
    let at = 0;
    setInterval(() => { steps.forEach(step => step.classList.remove('lit')); steps[at++ % steps.length].classList.add('lit'); }, 1500);
  }
})();

// ---- interactive line chart (SVG, no libraries)
dz.lineChart = function (host, {series, markers = [], yLabel = '', xLabel = ''}) {
  const {el} = dz, NS = 'http://www.w3.org/2000/svg';
  const W = 720, H = 360, pad = {l: 56, r: 16, t: 14, b: 34};
  const n = Math.max(...series.map(s => s.values.length));
  const svg = (tag, attrs = {}, ...kids) => { const node = document.createElementNS(NS, tag); for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v); node.append(...kids); return node; };
  const hidden = new Set();
  const legend = el('div', {class: 'legend'});
  const tip = el('div', {class: 'tip'});
  const root = svg('svg', {viewBox: `0 0 ${W} ${H}`, role: 'img', 'aria-label': `${yLabel} by ${xLabel}`});
  host.classList.add('chart');
  host.replaceChildren(legend, root, tip);
  function draw() {
    const shown = series.filter(s => !hidden.has(s.name));
    const top = Math.max(1, ...shown.flatMap(s => s.values)) * 1.06;
    const x = i => pad.l + (W - pad.l - pad.r) * (n > 1 ? i / (n - 1) : 0), y = v => H - pad.b - (H - pad.t - pad.b) * v / top;
    root.replaceChildren();
    const axis = svg('g', {class: 'axis'});
    for (let k = 0; k <= 4; k++) {
      const v = top * k / 4;
      axis.append(svg('line', {class: 'gridline', x1: pad.l, x2: W - pad.r, y1: y(v), y2: y(v)}), svg('text', {x: pad.l - 8, y: y(v) + 4, 'text-anchor': 'end'}, Math.round(v).toLocaleString('en-US')));
    }
    for (let k = 0; k <= 5; k++) { const i = Math.round((n - 1) * k / 5); axis.append(svg('text', {x: x(i), y: H - 12, 'text-anchor': 'middle'}, String(i + 1))); }
    axis.append(svg('text', {x: W - pad.r, y: H - 12 + 0, 'text-anchor': 'end', dy: -18}, xLabel));
    root.append(axis);
    for (const m of markers) root.append(svg('line', {x1: x(m.index), x2: x(m.index), y1: pad.t, y2: H - pad.b, stroke: '#ffb454', 'stroke-dasharray': '4 4'}),
      svg('text', {x: x(m.index) + 6, y: pad.t + 10, fill: '#ffb454', style: 'font:10.5px var(--mono)'}, m.label));
    for (const s of shown) {
      if (s.raw) { const dots = svg('g', {class: 'dots', fill: s.color}); s.raw.forEach((v, i) => { if (v <= top) dots.append(svg('circle', {cx: x(i), cy: y(v), r: 1.6})); }); root.append(dots); }
      const d = s.values.map((v, i) => `${i ? 'L' : 'M'}${x(i).toFixed(1)},${y(v).toFixed(1)}`).join('');
      const path = svg('path', {class: 'line', d, stroke: s.color});
      root.append(path);
      path.style.setProperty('--len', path.getTotalLength());
    }
    const cross = svg('line', {y1: pad.t, y2: H - pad.b, stroke: '#eef2f8', 'stroke-opacity': .35, visibility: 'hidden'});
    const pins = shown.map(s => svg('circle', {r: 4.5, fill: s.color, stroke: '#0c1014', 'stroke-width': 2, visibility: 'hidden'}));
    const hit = svg('rect', {x: pad.l, y: pad.t, width: W - pad.l - pad.r, height: H - pad.t - pad.b, fill: 'transparent'});
    root.append(cross, ...pins, hit);
    const move = event => {
      const box = root.getBoundingClientRect(), px = (event.clientX - box.left) * W / box.width;
      const i = Math.max(0, Math.min(n - 1, Math.round((px - pad.l) / (W - pad.l - pad.r) * (n - 1))));
      cross.setAttribute('x1', x(i)); cross.setAttribute('x2', x(i)); cross.setAttribute('visibility', 'visible');
      shown.forEach((s, k) => { pins[k].setAttribute('cx', x(i)); pins[k].setAttribute('cy', y(s.values[i])); pins[k].setAttribute('visibility', 'visible'); });
      tip.replaceChildren(el('div', {class: 'muted'}, `${xLabel} ${i + 1}`), ...shown.map(s => el('div', {}, el('span', {style: `color:${s.color}`}, '● '), `${s.name}: ${Math.round(s.values[i]).toLocaleString('en-US')}` + (s.raw ? `  (this game ${s.raw[i].toLocaleString('en-US')})` : ''))),
        ...markers.filter(m => m.index === i).map(m => el('div', {style: 'color:#ffb454'}, m.label)));
      tip.style.opacity = 1;
      const left = (x(i) / W) * box.width;
      tip.style.left = Math.min(box.width - tip.offsetWidth - 4, Math.max(0, left + 14)) + 'px';
      tip.style.top = root.offsetTop + 8 + 'px';
    };
    hit.addEventListener('pointermove', move);
    hit.addEventListener('pointerdown', move);
    hit.addEventListener('pointerleave', () => { tip.style.opacity = 0; cross.setAttribute('visibility', 'hidden'); pins.forEach(pin => pin.setAttribute('visibility', 'hidden')); });
  }
  for (const s of series) {
    const button = el('button', {'aria-pressed': 'true', onclick: () => { hidden.has(s.name) ? hidden.delete(s.name) : hidden.add(s.name); button.setAttribute('aria-pressed', String(!hidden.has(s.name))); draw(); }}, el('i', {style: `background:${s.color}`}), s.name);
    legend.append(button);
  }
  draw();
};
