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
