'use strict';
const $ = id => document.getElementById(id);
const names = {'wizard':'Wizard of Coin','odyssey':'Gen Odyssey','pnp-ethpq':'ETHPQ','argue-fun':'Argue.fun','taskmarket-internet-court':'Taskmarket'};
const label = key => names[key] || key || 'Portal receipt';
const session = '/dashboard/session';
const data = '/dashboard/data';
const message = text => { $('message').textContent = text; };
const localTime = value => value ? new Date(value).toLocaleString() : 'Unavailable';

function tokenAmount(baseUnits, decimals = 6) {
  const padded = baseUnits.padStart(decimals + 1, '0');
  const fractional = padded.slice(-decimals).replace(/0+$/, '');
  return `${padded.slice(0, -decimals)}${fractional ? '.' + fractional : ''}`;
}

function list(id, rows, empty) {
  $(id).replaceChildren();
  for (const [name, value] of rows.length ? rows : [[empty, '']]) {
    const row = document.createElement('li');
    const description = document.createElement('span');
    row.append(document.createTextNode(name));
    description.textContent = value;
    row.append(description);
    $(id).append(row);
  }
}

function showStudio(id, status) {
  $(id).textContent = status ? `${status.attempts_left} ${status.attempts_left === 1 ? 'attempt' : 'attempts'} left` : 'Status unavailable';
  $(`${id}-state`).textContent = status ? [status.in_flight ? 'Attempt in flight' : (status.active ? 'Active' : 'Inactive'),
    status.completed?.length ? `${status.completed.length} of 3 stops complete` : '',
    id === 'wizard' && typeof status.bounty_won === 'boolean' ? (status.bounty_won ? 'Bounty won' : 'Bounty open') : '',
    typeof status.earned_glp === 'number' ? `${status.earned_glp} GLP earned` : ''].filter(Boolean).join(' · ') : '';
}

async function load() {
  $('refresh').disabled = true;
  try {
    const response = await fetch(data, {cache:'no-store'});
    if (response.status === 401) {
      $('login').hidden = false;
      $('data').hidden = $('logout').hidden = true;
      $('missions').replaceChildren();
      $('receipts').replaceChildren();
      $('rewards').replaceChildren();
      $('learning').replaceChildren();
      $('research').replaceChildren();
      $('workers').replaceChildren();
      message('Sign in to view current mission and reward records.');
      return;
    }
    if (!response.ok) throw Error('status');
    const snapshot = await response.json();
    $('login').hidden = true;
    $('data').hidden = $('logout').hidden = false;
    $('wallet').textContent = snapshot.wallet || '';
    showStudio('wizard', snapshot.wizard);
    showStudio('odyssey', snapshot.odyssey);
    const run = snapshot.reconciliation_run;
    $('latest-run').hidden = !run;
    $('run-unavailable').hidden = Boolean(run);
    if (run) {
      $('latest-run').href = `https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/${run.id}`;
      $('latest-run').textContent = `${run.status.replaceAll('_', ' ')} · ${run.event?.replaceAll('_', ' ') || 'unknown trigger'} · ${localTime(run.created_at)}`;
    }
    const schedule = snapshot.schedule;
    list('schedule', schedule ? [['Next nominal slot',localTime(schedule.next_nominal_at)],
      ['Successful scheduled slots',`${schedule.successful_slots_24h} of 24 settled hourly slots`]] : [], 'Schedule evidence unavailable');
    $('last-scheduled').hidden = !schedule?.last;
    if (schedule?.last) {
      $('last-scheduled').href = `https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/${schedule.last.id}`;
      $('last-scheduled').textContent = `Scheduled · ${schedule.last.status || 'unknown'} · ${localTime(schedule.last.created_at)}`;
    }
    const rewards = snapshot.rewards || {};
    const amount = value => typeof value === 'number' ? `${value} GLP` : 'Not verified';
    list('rewards', [['Credited',amount(rewards.credited_glp)],['Pending',amount(rewards.pending_glp)],
      ['Identified receipts',String(rewards.receipts_counted ?? 0)]], 'No identified receipts');
    list('missions', snapshot.missions.map(item => [label(item.key), [item.locked ? 'Locked' : item.done ? 'Complete' : 'Available',
      !item.done && typeof item.potential_glp === 'number' ? `${item.potential_glp} GLP potential` : ''].filter(Boolean).join(' · ')]), 'No missions reported');
    list('research', (snapshot.research || []).map(row=>[`${row.title} · #${row.pr}`,
      [row.status.replaceAll('_', ' '), row.preflight ? 'Hosted preflight passed for this revision' : '',
        row.superseded_by ? `Frontier superseded by #${row.superseded_by}` : 'Verify claim credit in the Portal'].filter(Boolean).join(' · ')]),
    'Upstream status unavailable');
    const workers = snapshot.worker_opportunities;
    const openWorkers = (workers?.candidates || []).filter(row=>Date.parse(row.deadline) > Date.now());
    $('workers-observed').textContent = workers ? `Read-only snapshot · ${localTime(workers.observed_at)}` : '';
    list('workers',openWorkers.map(row=>[row.reference,[`${tokenAmount(row.net_reward_base_units)} ${row.token} listed`,
      row.identity_gate === 'tap_unverified' ? 'TAP identity required' : '',
      row.worker_fee === 'global_free_quota_exhausted' ? 'Free submission quota exhausted' : 'Review entry terms and fees',
      row.finalized_funding_tx ? 'Funding receipt finalized' : '', localTime(row.deadline)].filter(Boolean).join(' · ')]),'No current shortlist');
    list('receipts', snapshot.receipts.map(item => [label(item.task || item.trial), [item.status, item.receipt_id || item.attempt_id,
      typeof item.credited_glp === 'number' ? `${item.credited_glp} GLP credited` : '',
      typeof item.pending_glp === 'number' ? `${item.pending_glp} GLP pending` : '', item.tx_hash || ''].filter(Boolean).join(' · ')]), 'No recent receipts reported');
    const learning = snapshot.learning, operation = snapshot.operation;
    list('learning', [['Wizard history',learning ? `${learning.given ?? 0} given · ${learning.kept} kept · ${learning.repeated_failures ?? 0} repeated failures` : 'Unavailable'],
      ['Wizard settled primary fees',learning?.verified_primary_spend_wei === null || !learning?.fee_records ? 'Unavailable' :
        `${tokenAmount(learning.verified_primary_spend_wei, 18)} GEN · ${learning.fee_records} receipts`],
      ['Wizard execution',snapshot.wizard?.bounty_won ? 'Bounty recorded' : 'Owner-reviewed candidate required'],
      ['Shared transaction journal',!operation ? 'Unavailable' : operation.stage === 'idle' ? 'Idle' :
        `${operation.workflow || 'Existing operation'} · ${operation.stage}${operation.tx ? ` · ${operation.tx}` : ''}`]], 'No execution evidence');
    message(`Portal status checked ${new Date(snapshot.observed_at).toLocaleString()}`);
  } catch {
    message('Current status could not be loaded.');
  } finally {
    $('refresh').disabled = false;
  }
}

$('login').addEventListener('submit', async event => {
  event.preventDefault();
  const button = event.currentTarget.querySelector('button');
  const owner_code = $('owner-code').value;
  $('owner-code').value = '';
  button.disabled = true;
  try {
    const response = await fetch(session, {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({owner_code})});
    if (!response.ok) { message(response.status === 429 ? 'Too many attempts. Wait before trying again.' : 'Could not sign in.'); return; }
    await load();
  } catch { message('Sign-in service unavailable.'); }
  finally { button.disabled = false; }
});
$('logout').addEventListener('click', async () => {
  try {
    const response = await fetch(session, {method:'DELETE'});
    if (!response.ok) throw Error('logout');
    await load();
  } catch { message('Could not sign out.'); }
});
$('refresh').addEventListener('click', load);
load();
