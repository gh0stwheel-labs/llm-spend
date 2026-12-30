const $ = id => document.getElementById(id);
const server = document.documentElement.dataset.mode === 'server';
let operator = '';
let state = {keys: [], calls: []};
const demoTokens = new Map();
const money = cents => '$' + (cents / 100).toFixed(2);

function simulate(action, body, token) {
    if (action === 'state') return state;
    if (action === 'invoke') {
        const key = demoTokens.get(token);
        if (!key?.active) throw Error('Unknown or revoked key. No provider call was made.');
        const [input_tokens, output_tokens, cents, reply] = body.task === 'search'
            ? [1200, 80, 14, 'Found three matching documents.']
            : [3200, 240, 38, 'Summary ready for review.'];
        const id = 'inv_' + (state.calls.length + 1);
        state.calls.unshift({id, key_id:key.id, task:body.task, status:'success', input_tokens, output_tokens, cents});
        return {id, reply};
    }
    if (action === 'rotate' || action === 'revoke') {
        const old = state.keys.find(k => k.id === body.id);
        old.active = false;
        if (action === 'revoke') return {};
        body = old;
    }
    const id = 'key_' + (state.keys.length + 1);
    const key = {...body, id, active:true};
    const bearer = 'sandbox_' + id;
    state.keys.unshift(key);
    demoTokens.set(bearer, key);
    return {id, token:bearer};
}

async function request(action, body = {}, token = operator) {
    if (!server) return simulate(action, body, token);
    const response = await fetch('/api/' + action, {
        method:'POST',
        headers:{'Content-Type':'application/json', Authorization:'Bearer ' + token},
        body:JSON.stringify(body)
    });
    const result = await response.json();
    if (!response.ok) throw Error(result.error || 'Request rejected');
    return result;
}

function row(table, ...values) {
    const tr = $(table).insertRow();
    for (const value of values) tr.insertCell().append(value ?? '—');
}

function empty(table, text, count) {
    const cell = $(table).insertRow().insertCell();
    cell.colSpan = count;
    cell.textContent = text;
}

function renderLedger() {
    const keys = new Map(state.keys.map(k => [k.id,k]));
    const field = $('filter').selectedOptions[0].dataset.field;
    const calls = state.calls.filter(c => !field || keys.get(c.key_id)[field] === $('filter').value);
    const completed = calls.filter(c => c.status === 'success');
    const sum = name => completed.reduce((s,c) => s + c[name], 0);
    $('stats').innerHTML = [
        ['Attempts',calls.length], ['Input tokens',sum('input_tokens')],
        ['Output tokens',sum('output_tokens')], ['Recorded charges',money(sum('cents'))]
    ].map(([name,value]) => `<div><small>${name}</small><strong>${value}</strong></div>`).join('');
    $('ledger').replaceChildren();
    for (const c of calls) {
        const k = keys.get(c.key_id);
        row('ledger', c.id + ' / ' + k.id, [k.team,k.engineer,k.project].filter(Boolean).join(' · '),
            c.task,c.status,c.input_tokens,c.output_tokens,c.cents == null ? null : money(c.cents));
    }
    if (!calls.length) empty('ledger','No calls in this scope yet.',7);
}

function render() {
    $('registry').replaceChildren();
    for (const k of state.keys) {
        const actions = document.createElement('span');
        if (!k.active) actions.textContent = 'Revoked';
        else for (const name of ['Rotate','Revoke']) {
            const button = document.createElement('button');
            button.textContent = name;
            button.onclick = () => run(name.toLowerCase(), {id:k.id});
            actions.append(button);
        }
        row('registry',k.id,k.team,k.engineer,k.project,k.environment,actions);
    }
    if (!state.keys.length) empty('registry','Your first key will appear here.',6);
    $('filter').replaceChildren(new Option('All calls',''));
    for (const field of ['team','engineer','project','environment','id']) {
        for (const value of new Set(state.keys.map(k => k[field]).filter(Boolean))) {
            const option = new Option((field === 'id' ? 'key' : field) + ' · ' + value,value);
            option.dataset.field = field;
            $('filter').add(option);
        }
    }
    renderLedger();
}

async function run(action, body) {
    const feedback = $('feedback');
    feedback.className = '';
    document.querySelectorAll('button').forEach(b => b.disabled = true);
    try {
        const result = await request(action, body, action === 'invoke' ? $('bearer').value.trim() : operator);
        if (result.token) {
            $('bearer').value = result.token;
            feedback.textContent = result.id + ' issued. Copy the internal key from Run a request before leaving this page.';
        } else if (action === 'invoke') {
            feedback.textContent = result.id + ' · ' + result.reply + ' See the ledger below.';
        } else {
            feedback.textContent = action === 'revoke' ? body.id + ' revoked.' : '';
        }
        state = action === 'state' ? result : await request('state');
        $('login').hidden = true;
        $('workspace').hidden = false;
        render();
    } catch (error) {
        feedback.className = 'error';
        feedback.textContent = error.message;
        if (action === 'invoke' && server) {
            try { state = await request('state'); render(); }
            catch { feedback.textContent += ' Ledger refresh failed.'; }
        }
    } finally {
        document.querySelectorAll('button').forEach(b => b.disabled = false);
    }
}

$('filter').onchange = renderLedger;
$('issue').onsubmit = event => {
    event.preventDefault();
    const body = Object.fromEntries(new FormData(event.target));
    for (const field in body) body[field] = body[field].trim() || null;
    if (body.team) run('issue',body);
    else $('feedback').textContent = 'Enter a team name.';
};
$('invoke').onsubmit = event => {
    event.preventDefault();
    run('invoke',{task:$('task').value});
};
$('unlock').onsubmit = event => {
    event.preventDefault();
    operator = $('operator').value.trim();
    $('operator').value = '';
    run('state');
};
if (server) {
    $('login').hidden = false;
    $('workspace').hidden = true;
    $('mode').textContent = 'Local server';
    $('intro').textContent = 'Persistent local ledger · Mock provider';
    $('hint').textContent = '';
    $('instructions').textContent = 'Keys appear here only at issuance. Save your key before reloading.';
} else render();
