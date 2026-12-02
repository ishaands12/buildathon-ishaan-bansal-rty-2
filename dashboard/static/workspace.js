/* Run workspace and builder controls use the same API available to external tools. */
(() => {
  const $ = id => document.getElementById(id);
  let runId = new URLSearchParams(location.search).get('run') || '';
  let activeRun = '';
  let threadItems = new Map();
  let generation = 0;

  async function request(path, data) {
    const options = data === undefined ? {} : {
      method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(data)
    };
    const response = await fetch('/api/v1' + path, options);
    const result = await response.json();
    if (!response.ok) throw Error(typeof result.detail === 'string' ? result.detail : 'Invalid request.');
    return result;
  }

  function showMessages(items) {
    const nodes = items.map(item => {
      const row = document.createElement('li');
      const role = document.createElement('strong');
      role.textContent = item.role + ' ';
      row.append(role, item.message);
      if (item.event_id) {
        const a = document.createElement('a');
        a.href = '/replay?run=' + encodeURIComponent(runId) + '&event=' + item.event_id;
        a.textContent = ' #' + item.event_id;
        a.onclick = event => { if (focusEvent(item.event_id)) event.preventDefault(); };
        row.append(a);
      }
      return row;
    });
    const thread = $('thread');
    const nearBottom = thread.scrollHeight - thread.scrollTop - thread.clientHeight < 32;
    thread.replaceChildren(...nodes);
    if (nearBottom) thread.scrollTop = thread.scrollHeight;
  }

  async function select(id) {
    if (id !== runId) {
      threadItems = new Map();
      showMessages([]);
      $('chat-event').value = '';
    }
    runId = id;
    const requestGeneration = ++generation;
    $('thread-status').textContent = id ? 'Run ' + id.slice(0,8) : 'Start or select a run.';
    $('replay-link').href = id ? '/replay?run=' + encodeURIComponent(id) : '/replay';
    if (!id) { showMessages([]); return; }
    try {
      const thread = await request('/runs/' + encodeURIComponent(id) + '/messages');
      if (requestGeneration === generation && thread.some(item => !threadItems.has(item.id))) {
        for (const item of thread) threadItems.set(item.id, item);
        showMessages([...threadItems.values()].sort((left, right) => left.id - right.id));
      }
    } catch (error) {
      if (requestGeneration === generation) $('thread-status').textContent = error.message;
    }
  }

  async function refreshRuns() {
    const runs = await request('/runs');
    const picker = $('run-history');
    picker.replaceChildren(new Option('Select a run', ''));
    runs.forEach(item => picker.add(new Option(item.game + ' · ' + item.status + ' · ' + item.id.slice(0,8), item.id)));
    picker.value = runId;
  }

  async function learning() {
    const game = $('game').value;
    if (!game) return;
    const policy = await request('/policies/' + game);
    if (game !== $('game').value) return;
    const trial = policy.trials[policy.trials.length - 1];
    const header = 'Policy v' + policy.version + ' · reward weight ' + policy.weight;
    const result = trial ? '\n' + (trial.promoted ? 'Promoted' : 'Rejected') + ' candidate ' + trial.candidate + '\n' +
       trial.pairs.map(pair => 'Seed ' + pair.seed + ': ' + pair.baseline.score + ' → ' + pair.candidate.score).join('\n') :
       '\nWaiting for the first replay trial.';
    $('learning').textContent = header + result;
    const evidence = $('learning-evidence');
    evidence.replaceChildren();
    if (trial?.source_run) {
      const row = document.createElement('div');
      row.append('Source: ' + trial.reason + ' ');
      for (const id of trial.event_ids) {
        const anchor = document.createElement('a');
        anchor.href = '/?run=' + encodeURIComponent(trial.source_run) + '&event=' + id;
        anchor.textContent = '#' + id;
        anchor.onclick = event => {
          if (runId === trial.source_run && focusEvent(id)) event.preventDefault();
        };
        row.append(anchor);
      }
      evidence.append(row);
    }
    $('rollback').disabled = !policy.history?.length;
  }

  async function loadArchive(id) {
    if (!id) return;
    archivedRun = id;
    const [run] = await Promise.all([request('/runs/' + encodeURIComponent(id)), select(id)]);
    if (archivedRun === id && runId === id) {
      showArchive(run);
      const params = new URLSearchParams(location.search);
      if (params.get('run') === id && params.has('event')) focusEvent(Number(params.get('event')));
    }
  }
  $('run-history').onchange = () => loadArchive($('run-history').value).catch(report);
  $('game').addEventListener('change', () => learning().catch(report));
  $('rollback').onclick = async () => {
    try { await request('/policies/' + $('game').value + '/rollback', {}); await learning(); }
    catch (error) { report(error); }
  };
  $('chat').onsubmit = async event => {
    event.preventDefault();
    if (!runId) return report(Error('Start or select a run first.'));
    try {
      await request('/runs/' + encodeURIComponent(runId) + '/messages', {
        message:$('chat-text').value, event_id:Number($('chat-event').value) || null,
        ask_coach:Boolean($('ask-coach')?.checked)
      });
      const asked = runId;
      for (const wait of [3000, 7000, 12000]) setTimeout(() => { if (runId === asked) select(asked); }, wait);
      $('chat-text').value = '';
      await select(runId);
    } catch (error) { report(error); }
  };
  $('load-blueprint').onclick = async () => {
    try { $('blueprint').value = JSON.stringify(await request('/blueprint'), null, 2); }
    catch (error) { report(error); }
  };
  $('remix-quest').onclick = async () => {
    if (!runId) return report(Error('Select a saved Quest Studio run first.'));
    try {
      const run = await request('/runs/' + encodeURIComponent(runId));
      if (!run.blueprint) throw Error('This run has no editable blueprint.');
      $('blueprint').value = JSON.stringify(run.blueprint, null, 2);
    } catch (error) { report(error); }
  };
  $('test-quest').onclick = () => {
    try { $('game').value = 'quest'; run(false, JSON.parse($('blueprint').value)); }
    catch (error) { report(error); }
  };

  window.addEventListener('drizzy:run', event => {
    activeRun = event.detail;
    if (runId !== activeRun) select(activeRun);
  });
  window.addEventListener('drizzy:event', ({detail:event}) => {
    if (event.type === 'RUN_START' && event.run_id) {
      activeRun = event.run_id;
      if (!archivedRun) select(activeRun);
    }
    if (event.type === 'CHAT_MESSAGE' && event.run_id === runId) {
      const item = event.message;
      threadItems.set(item.id, item);
      showMessages([...threadItems.values()].sort((left, right) => left.id - right.id));
    }
    if (event.type === 'WORKSPACE_READY') {
      refreshRuns().catch(report);
      select(runId || event.run_id);
      learning().catch(report);
    }
  });
  function report(error) { $('message').textContent = error.message; }
  setInterval(() => { if (runId) select(runId); }, 3000);
  refreshRuns().catch(report);
  if (runId) loadArchive(runId).catch(report);
})();
