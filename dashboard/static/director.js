// The Director: reads how this person plays, narrates the game to their style, and
// remixes any game for them through the Forge. The profile is game behaviour only
// and stays in this browser (localStorage). Nothing personal is collected.
(() => {
  const host = document.getElementById('director');
  if (!host || !window.dz) return;
  const {el, post, get} = dz;
  const KEY = 'drizzy-profile-v1';
  const blank = () => ({games: 0, wins: 0, moves: 0, hints: 0, agent_moves: 0, rejected: 0, scores: []});
  let profile = blank();
  try { profile = {...blank(), ...JSON.parse(localStorage.getItem(KEY) || '{}')}; } catch (error) { profile = blank(); }
  const save = () => { try { localStorage.setItem(KEY, JSON.stringify(profile)); } catch (error) { /* private mode */ } };
  let story = [];
  let game = '';
  let lastState = null;
  let accepted = 0;
  let calls = 0;
  let busy = false;
  let lastCall = 0;

  const styleName = el('strong', {}, 'Newcomer');
  const styleWhy = el('span', {class: 'muted'}, '');
  const beats = el('div', {class: 'beats'});
  const status = el('p', {class: 'mono muted'}, 'Play a few moves and the Director starts narrating.');
  const theme = el('input', {type: 'text', maxlength: '80', placeholder: 'Optional story theme, e.g. a lighthouse keeper in a storm', 'aria-label': 'Story theme'});
  const personalise = el('button', {class: 'primary'}, 'Personalise this game for me');
  const reset = el('button', {}, 'Reset my profile');
  const jobLog = el('div', {class: 'log', style: 'margin-top:12px'});
  const style = document.createElement('style');
  style.textContent = '.beats{display:grid;gap:8px;margin:12px 0}.beats p{margin:0;padding:10px 14px;border-left:2px solid var(--amber);background:rgba(255,180,84,.06);border-radius:0 8px 8px 0;color:#eadfca;font-size:15px;animation:rise .4s both}.beats p:last-child{border-color:var(--lime);color:var(--paper)}';
  document.head.append(style);
  host.append(el('h2', {}, 'The Director'),
    el('p', {class: 'sub'}, 'Reads how you play, narrates the game to your style, and can rebuild this game around you: difficulty, rules emphasis and storyline. Your play profile is stored only in this browser.'),
    el('div', {class: 'grid g2'},
      el('div', {class: 'card'}, el('p', {class: 'eyebrow'}, 'Your play style'), el('div', {}, styleName, ' · ', styleWhy), beats, status),
      el('div', {class: 'card'}, el('p', {class: 'eyebrow'}, 'A version made for you'),
        el('p', {}, 'The Forge remixes this game for your style and win rate, adds a storyline that changes as you progress, playtests it, and publishes it.'),
        el('div', {style: 'margin:12px 0'}, theme), el('div', {class: 'row'}, personalise, reset), jobLog)));

  async function refreshStyle() {
    try {
      const data = await post('/api/v1/director/style', profile);
      styleName.textContent = data.style;
      styleWhy.textContent = data.reasons.slice(1).join(' · ') + (data.difficulty !== 'keep' ? ` · next version: ${data.difficulty}` : '');
    } catch (error) { /* style is optional */ }
  }
  async function narrate(kind, move) {
    if (busy || calls >= 14 || Date.now() - lastCall < 3500 || !lastState) return;
    busy = true; calls += 1; lastCall = Date.now();
    try {
      const data = await post('/api/v1/director/narrate', {game, kind, move: move ?? null, state: lastState, profile, story: story.slice(-6)});
      story.push(data.beat);
      beats.append(el('p', {}, data.beat));
      while (beats.children.length > 5) beats.firstChild.remove();
      status.textContent = `Narrated for a ${data.style.toLowerCase()} · beat ${story.length}`;
    } catch (error) { status.textContent = 'Narration unavailable: ' + error.message; calls = 99; }
    busy = false;
  }
  window.addEventListener('arcade:update', event => {
    const d = event.detail || {};
    game = d.game || game;
    lastState = d.state || lastState;
    if (d.kind === 'new') { story = []; accepted = 0; calls = 0; beats.replaceChildren(); jobLog.replaceChildren(); narrate('opening'); }
    if (d.kind === 'move') { profile.moves += 1; accepted += 1; if (accepted % 3 === 0) narrate('move', d.move); }
    if (d.kind === 'agent') { profile.moves += 1; profile.agent_moves += 1; accepted += 1; if (accepted % 3 === 0) narrate('agent move', d.move); }
    if (d.kind === 'hint') profile.hints += 1;
    if (d.kind === 'rejected') { profile.rejected += 1; narrate('a move the rules refused', d.move); }
    if (d.kind === 'over' || (d.over && d.kind !== 'new' && !event.counted)) {
      if (!host.dataset.done || host.dataset.done !== String(d.state?.move_count) + game) {
        host.dataset.done = String(d.state?.move_count) + game;
        profile.games += 1;
        const text = String(d.state?.status || '');
        if (d.state?.solved === true || /\b(won|win|victory|solved|complete)/i.test(text)) profile.wins += 1;
        profile.scores = [...profile.scores, Number(d.state?.score) || 0].slice(-12);
        lastCall = 0; calls = Math.min(calls, 13); narrate('the ending');
      }
    }
    save();
    refreshStyle();
  });
  reset.onclick = () => { profile = blank(); save(); refreshStyle(); status.textContent = 'Profile cleared.'; };
  personalise.onclick = async () => {
    if (!game) return;
    personalise.disabled = true;
    jobLog.replaceChildren();
    try {
      const job = await post('/api/v1/director/personalise', {game, profile, theme: theme.value});
      jobLog.append(el('div', {}, el('span', {class: 't'}, '0.0s'), el('b', {}, 'director'), el('span', {data: {s: 'passed'}}, job.style), el('span', {}, job.brief)));
      let seen = 0;
      for (;;) {
        const state = await get('/api/v1/forge/' + job.id);
        for (const step of state.steps.slice(seen)) jobLog.append(el('div', {}, el('span', {class: 't'}, step.at.toFixed(1) + 's'), el('b', {}, step.stage), el('span', {data: {s: step.status}}, step.status), el('span', {}, step.detail)));
        seen = state.steps.length;
        jobLog.scrollTop = jobLog.scrollHeight;
        if (state.status === 'published') {
          jobLog.after(el('p', {style: 'margin-top:12px'}, el('a', {class: 'btn primary', href: '/arcade?game=' + state.game}, `Play “${state.name}” →`)));
          break;
        }
        if (state.status === 'failed') { jobLog.after(el('p', {class: 'note', style: 'margin-top:12px'}, state.error)); break; }
        await new Promise(resolve => setTimeout(resolve, 700));
      }
    } catch (error) { jobLog.append(el('div', {}, el('span', {}, ''), el('b', {}, 'director'), el('span', {data: {s: 'failed'}}, 'failed'), el('span', {}, error.message))); }
    personalise.disabled = false;
  };
  refreshStyle();
})();
