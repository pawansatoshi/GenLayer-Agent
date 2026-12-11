'use strict';

const el = id => document.getElementById(id);
const set = (id,value) => { el(id).textContent = value ?? '—'; };
const time = new Intl.DateTimeFormat('en-IN',{dateStyle:'medium',timeStyle:'short',timeZone:'Asia/Kolkata'});
const date = value => value ? time.format(new Date(value)) + ' IST' : '—';
const trigger = {schedule:'Native schedule',push:'GitHub push',workflow_dispatch:'Manual dispatch'};
const router = {disabled:'Key not configured',available:'Zero-priced routes observed',no_route:'No eligible zero-priced route',
  unavailable:'Provider unreachable',unprobed:'Awaiting a provider check'};
const state = {verified:'Kernel certificate passed',failed:'Experiment failed',duplicate:'Checkpoint already recorded',
  exhausted:'Queued experiments complete',deferred:'Waiting for the finalized frontier'};
const reasons = {fewer_products:'Fewer word products',carry_margin:'More coefficient carry margin',
  wider_coverage:'Expand tested design coverage',baseline_comparison:'Compare with the control'};
const githubRun = id => 'https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/'+id;

function render({intelligence,schedule}) {
  const latest = intelligence.data?.latest;
  const verified = intelligence.data?.last_verified;
  if (latest) {
    const measured = verified || latest;
    set('designs',latest.verified_designs);
    set('decision-model',measured.model ?? 'Awaiting model evidence');
    set('source-count',latest.observed_sources);
    set('research-trigger',`${trigger[latest.trigger]} · ${date(latest.created_at)}`);
    set('router',router[latest.router]);
    set('quota', latest.router==='disabled'?'Not configured':`${latest.cloud_attempts_today} / ${latest.cloud_daily_cap}`);
    set('experiment',measured.design?`${measured.design} · ${state[latest.state]}`:state[latest.state]);
    set('decision-reason',reasons[measured.decision_reason] ?? 'Unavailable for this record');
    set('queued',latest.remaining_designs);
    set('corpus',measured.corpus_gas?`${measured.corpus_gas.toLocaleString('en-IN')} gas · ${measured.runtime_bytes.toLocaleString('en-IN')} bytes`:'Awaiting a corpus measurement');
    const formal = {passed:'Official EVM check passed',timed_out:'Official EVM check timed out',failed:'Official EVM check failed',
      screened_out:'Screened out before official equivalence',frontier_unavailable:'Finalized comparison unavailable',unmeasured:'Official EVM proof open'};
    set('verification',verified?`${verified.monomials.toLocaleString('en-IN')} source-kernel terms · ${formal[verified.full_proof]}`:'Awaiting a verified kernel');
    const run = el('research-run');
    run.href = githubRun(measured.run_id);
    run.hidden = false;
    if (latest.frontier) {
      const {best_gas,cutoff,upstream_pr} = latest.frontier;
      set('frontier',`${best_gas.toLocaleString('en-IN')} accepted gas · ${cutoff.toLocaleString('en-IN')} next cutoff · latest-final at the run`);
      set('frontier-source',`PR ${upstream_pr}`);
      el('frontier-source').href = `https://github.com/MuncleUscles/pq-ratchets/pull/${upstream_pr}`;
    }
  }
  const operations = schedule.data;
  if (operations) {
    set('consecutive',`${operations.consecutive_successful_slots} / 24`);
    set('public-coverage',`${operations.successful_slots_24h} of ${operations.expected_slots_24h} settled hours have verified native run evidence.`);
    set('last-scheduled',date(operations.last_success?.created_at));
    el('public-slots').replaceChildren(...operations.slots.map(slot=>{
      const item = document.createElement('li');
      const names = {success:'Verified',failed:'Failed',in_progress:'In progress',missed:'Missed',before_activation:'Before activation',unknown:'Unknown',unconfirmed:'Hourly artifact unconfirmed'};
      item.dataset.kind = slot.state === 'success' ? 'good' : ['missed','failed'].includes(slot.state) ? 'bad' : 'warn';
      item.textContent = slot.state === 'success' ? '✓' : '–';
      item.title = `${date(slot.nominal_at)} · ${names[slot.state]}`;
      item.setAttribute('aria-label',item.title);
      return item;
    }));
  }
  const states = [intelligence.state,schedule.state];
  set('public-message',states.includes('unavailable')?'Some public evidence is temporarily unavailable.':
    states.includes('stale')?'Some source records are cached while their upstream service recovers.':'Public evidence from GitHub Actions');
}

fetch('/status/data',{credentials:'omit'}).then(response=>{
  if (!response.ok) throw Error('Public status unavailable');
  return response.json();
}).then(render).catch(()=>set('public-message','Public evidence is temporarily unavailable.'));
