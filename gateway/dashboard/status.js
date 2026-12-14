'use strict';
const $ = id => document.getElementById(id);
const names = {wizard:'Wizard of Coin', odyssey:'Gen Odyssey', 'pnp-ethpq':'ETHPQ Research',
  'argue-fun':'Argue.fun', 'taskmarket-internet-court':'Taskmarket'};
const sections = ['overview','missions','research','rewards','automation','activity','settings'];
const github = 'https://github.com/pawansatoshi/GenLayer-Agent';
const upstream = 'https://github.com/MuncleUscles/pq-ratchets';
const portal = 'https://portal.genlayer.foundation';
const dates = new Intl.DateTimeFormat('en-IN',{dateStyle:'medium',timeStyle:'short',timeZone:'Asia/Kolkata'});
const num = new Intl.NumberFormat('en-IN');
const label = key => names[key] || key || 'Portal receipt';
const human = value => String(value || 'unavailable').replaceAll('_',' ').replace(/^./,letter=>letter.toUpperCase());
const ist = value => Number.isFinite(Date.parse(value)) ? `${dates.format(new Date(value))} IST` : 'Unavailable';
const amount = value => typeof value==='number' ? `${num.format(value)} GLP` : 'Unavailable';
const number = value => typeof value==='number' ? num.format(value) : 'Unavailable';
const meaning = {success:'good', credited:'good', pending_verification:'warn', superseded:'warn', unconfirmed:'warn',
  rejected:'bad', failed:'bad', in_progress:'warn', stale:'warn', historical:'good'};
const runLink = id => `${github}/actions/runs/${id}`;
let activity = [], activeRequest, isSigningOut = false;
let operationMode = null, updatingMode = false, controlVersion = 0;
const modeButtons = [...document.querySelectorAll('[data-operation-mode]')];

function showMode(value) {
  operationMode = ['running','paused','halted'].includes(value) ? value : null;
  $('owner-controls').hidden = operationMode === null;
  $('control-mode').textContent = operationMode ? human(operationMode) : '';
  for (const button of modeButtons) button.disabled = updatingMode || !operationMode ||
    button.dataset.operationMode === operationMode || (operationMode === 'halted' && button.dataset.operationMode === 'paused');
}

async function loadMode(signal) {
  const version = controlVersion;
  try {
    const response = await fetch('/dashboard/control',{cache:'no-store',signal});
    if (response.ok) {
      const status = await response.json();
      if (!signal.aborted && !isSigningOut && !updatingMode && version === controlVersion) {
        showMode(status.mode);
        if (operationMode) {
          $('logout').hidden=false;
          $('login').hidden=true;
        }
      }
    }
  } catch {}
}

for (const button of modeButtons) button.addEventListener('click',async()=>{
  if (updatingMode || !operationMode || isSigningOut) return;
  const mode = button.dataset.operationMode;
  const version = ++controlVersion;
  updatingMode = true;
  showMode(operationMode);
  try {
    const response = await fetch('/dashboard/control',{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({mode,expected:operationMode})});
    if (isSigningOut || version !== controlVersion) return;
    if (response.status===401) return signedOut();
    if (response.status===409) {
      $('control-message').textContent='Mode changed in another session. Refresh before trying again.';
      showMode(null);
      updatingMode = false;
      await load();
      return;
    }
    if (!response.ok) throw Error('Mode update rejected');
    const status = await response.json();
    if (isSigningOut || version !== controlVersion) return;
    showMode(status.mode);
    $('control-message').textContent = status.mode === 'halted' ?
      'New write authorizations are blocked. Already sent work can still settle.' :
      status.mode === 'paused' ? 'New reservations are stopped. Previously authorized work can finish.' :
      'Reviewed workflows can request authorization under their existing rules.';
  } catch {
    if (!isSigningOut && version === controlVersion) $('control-message').textContent='Mode update was not confirmed. Refresh to check the current mode.';
  } finally {
    updatingMode = false;
    showMode(operationMode);
  }
});

function el(tag, text, klass) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent=text;
  if (klass) node.className=klass;
  return node;
}
function badge(value, kind) {
  const node=el('span',human(value),'status');
  if (meaning[kind || value]) node.dataset.kind=meaning[kind || value];
  return node;
}
function tokenAmount(base, decimals=6) {
  const digits=base.padStart(decimals+1,'0');
  const decimal=digits.slice(-decimals).replace(/0+$/,'');
  return digits.slice(0,-decimals)+(decimal ? `.${decimal}` : '');
}
function record(row) {
  const item=el('li',undefined,'record');
  item.append(el('b',row.title));
  if (row.state) item.append(badge(row.state,row.kind));
  if (row.text || row.at) item.append(el('p',[row.text,row.at ? ist(row.at) : ''].filter(Boolean).join(' · ')));
  if (row.url || row.at || row.details) {
    const details=el('details');
    details.append(el('summary','Evidence'));
    if (row.details) details.append(el('p',row.details));
    if (row.at && Number.isFinite(Date.parse(row.at))) details.append(el('p',new Date(row.at).toISOString()));
    if (row.url) {
      const link=el('a',row.link || 'View source ↗');
      link.href=row.url;
      details.append(link);
    }
    item.append(details);
  }
  return item;
}
function list(id, rows, empty) {
  $(id).replaceChildren(...(rows.length ? rows.map(record) : [el('li',empty,'empty')]));
}
function pairs(id, rows, metric=false) {
  $(id).replaceChildren(...rows.map(([name,value,qualifier])=>{
    const row=el('div',undefined,metric ? 'metric' : '');
    row.append(el('dt',name),el('dd',value));
    if (qualifier) row.append(el('p',qualifier));
    return row;
  }));
}
function navigation() {
  const current=location.hash.slice(1);
  const destination=sections.includes(current) ? current : 'overview';
  if ($('data').hidden) return;
  $('location').textContent=human(destination);
  for (const id of sections) $(id).hidden=id!==destination;
  for (const link of $('navigation').querySelectorAll('a')) {
    if (link.hash===`#${destination}`) link.setAttribute('aria-current','page');
    else link.removeAttribute('aria-current');
  }
}
function renderActivity() {
  const filter=$('activity-filter').value;
  list('activity-records',activity.filter(row=>filter==='all' || row.category===filter),'No verified events in this view.');
}
function ops(snapshot) {
  const s=snapshot.schedule, trigger=snapshot.reconciliation_run, heartbeat=s?.last_success;
  const freshness=snapshot.freshness || {};
  const scheduleEvidence = [s?.heartbeat_steps?.restore && `Restore step ${s.heartbeat_steps.restore}`,
    s?.heartbeat_steps?.reconcile && `Reconciliation step ${s.heartbeat_steps.reconcile}`,
    s?.heartbeat_steps?.artifact && `Journal upload ${s.heartbeat_steps.artifact}`].filter(Boolean).join(' · ');
  const rows = [{title:'Routine task execution',state:snapshot.operation?.stage || 'unavailable',
    text:'The existing Taskmarket settlement has receipt 507. No duplicate report. Wizard is manual only.',
    details:'Start allows reviewed reservations. It cannot enable the GitHub write switch or grant account quota.',
    url:github+'/actions/workflows/mission-monitor.yml',category:'operation'}];
  if (trigger) rows.push({title:'Latest reconciliation run',state:trigger.status,at:trigger.created_at,
    text:`GitHub trigger · ${human(trigger.event)}`,url:runLink(trigger.id),category:'operation'});
  if (heartbeat && trigger?.id!==heartbeat.id) rows.push({title:'Scheduled heartbeat',state:'success',at:heartbeat.created_at,
    text:scheduleEvidence || 'Scheduled run on main',url:runLink(heartbeat.id),category:'operation'});
  const slots=s?.slots || [];
  $('coverage-count').textContent=s ? `${s.successful_slots_24h} / ${s.expected_slots_24h ?? 24} expected successful` : 'Unavailable';
  $('slot-grid').replaceChildren(...slots.map(slot=>{
    const symbol={success:'✓',failed:'×',missed:'–',in_progress:'…',before_activation:'·'}[slot.state] || '?';
    const cell=el('li',symbol);
    cell.dataset.kind=meaning[slot.state] || '';
    cell.title=`${ist(slot.nominal_at)} · ${human(slot.state)}`;
    cell.setAttribute('aria-label',cell.title);
    return cell;
  }));
  list('slot-records',slots.toReversed().map(slot=>({title:ist(slot.nominal_at),state:slot.state,
    text:slot.state==='unconfirmed' ? 'Native run finished. Hourly artifact unconfirmed.' :
      slot.id ? `${slot.source==='fallback' ? 'Fallback · ' : ''}${slot.delayed ? 'Delayed · ' : ''}${slot.delay_minutes} min after its trigger` :
      slot.state==='before_activation' ? 'Workflow was not active yet' : 'No matching scheduled run in GitHub evidence',
    at:slot.created_at,url:slot.id ? runLink(slot.id) : null})),'GitHub run history is unavailable.');
  pairs('operations',[
    ['Last successful schedule',ist(heartbeat?.created_at)],['Next expected slot',ist(s?.next_nominal_at)],
    ['Portal profile sync',ist(snapshot.observed_at)],['Operations journal',human(snapshot.operation?.stage)] ]);
  pairs('schedule-detail',[
    ['Next primary trigger',ist(s?.next_nominal_at)],['Current slot',human(s?.current?.state)],
    ['Consecutive successful slots',number(s?.consecutive_successful_slots)],
    ['GitHub evidence',`${human(freshness.automation)} · ${ist(freshness.automation_checked_at)}`],
    ['Successful heartbeat',ist(heartbeat?.created_at)] ]);
  list('reconciliations',rows.concat(heartbeat ? [{title:'Scheduled job evidence',text:scheduleEvidence || 'Step details unavailable',
    at:heartbeat.created_at,url:runLink(heartbeat.id),details:'The linked run records the reconciliation logs and duplicate-proof decisions.'}] : []),'No workflow evidence available.');
  return rows;
}
function missions(snapshot) {
  const byPartner = new Map((snapshot.partners || []).map(item=>[item.key,item]));
  const catalog=new Map((snapshot.missions || []).map(item=>[item.key,item]));
  const keys=new Set([...Object.keys(names),...catalog.keys()]);
  return [...keys].map(key=>{
    const entry=catalog.get(key), p=byPartner.get(key), wizard=snapshot.wizard, odyssey=snapshot.odyssey;
    let state = p?.state || (entry?.locked ? 'locked' : entry?.done === true ? 'complete' : entry?.done === false ? 'available' : 'unavailable');
    let text=typeof entry?.potential_glp==='number' && entry.done!==true ? `${amount(entry.potential_glp)} listed reward` : '';
    let url=portal, details='';
    if (key==='wizard' && wizard) {
      const remaining=wizard.account_remaining;
      state=wizard.bounty_won === true ? 'verify bounty receipt' :
        wizard.in_flight || odyssey?.in_flight ? 'awaiting verification' :
        wizard.global_slots===0 ? 'bounty closed' :
        !entry || entry.locked || !wizard.active || wizard.bounty_won!==false ||
        wizard.contract_review_required!==false || wizard.in_flight!==false || odyssey?.in_flight!==false ||
        !Number.isSafeInteger(wizard.global_slots) || !Number.isSafeInteger(remaining) || remaining<=0 ?
          'blocked' : 'owner controlled';
      text=['Manual play only',number(wizard.attempts_left)+' reported',
        Number.isSafeInteger(remaining) ? number(remaining)+' account attempts left' : 'Account quota unconfirmed',
        Number.isSafeInteger(wizard.global_slots) ? number(wizard.global_slots)+' global slots left' : 'Bounty availability unknown',
        wizard.contract_review_required ? 'Deployment review required' :
          entry?.done ? 'Participation complete' : 'Participation unconfirmed'].join(' · ');
      url=portal+'/wizard';
      details='The participation reward and the separate bounty have independent evidence.';
    }
    if (key==='odyssey' && odyssey) text=`${odyssey.completed?.length ?? 0}/3 stops · ${['ask','bench','court'].map((id,i)=>`${['Ask the Internet','Debate','Internet Court'][i]} ${odyssey.completed?.includes(id) ? '✓' : '–'}`).join(' · ')}`;
    if (key==='pnp-ethpq' && p) {
      const credited=typeof p.credited_glp==='number' ? `${amount(p.credited_glp)} credited` : 'Credited amount unavailable';
      const pending=typeof p.pending_glp==='number' ? `${amount(p.pending_glp)} pending` : 'Pending amount unavailable';
      text = ['Current run',credited,pending].join(' · ');
      details = p.verified_runs_minimum ? 'Portal confirms at least one of the ten allowed runs. Full account history is unavailable in this feed.' :
        'Portal has not exposed a verified run in this status response.';
    }
    if (key==='argue-fun' && p?.tx) {
      url=`https://basescan.org/tx/${p.tx}`;
      const verifiedTime=p.submitted_at || p.report_completed_at;
      const hours=verifiedTime ? Math.max(0,Math.floor((Date.now()-Date.parse(verifiedTime))/3600000)) : null;
      text=[p.state==='pending_verification' ? `${amount(p.potential_glp)} pending Portal verification` : amount(p.credited_glp),
        verifiedTime ? `${p.submitted_at ? 'Portal submission' : 'Report workflow completed'} ${ist(verifiedTime)} · ${hours}h elapsed` : 'Submission evidence unavailable'].join(' · ');
    }
    if (key==='argue-fun' && snapshot.account?.argue_history) {
      const prior=snapshot.account.argue_history;
      details='Earlier authenticated task verification · '+amount(prior.amount)+' · '+ist(prior.observed_at)+
        '. Historical evidence can overlap recent receipts.';
      if (!p?.tx || p.state==='unavailable') {
        text='Earlier task verification · '+amount(prior.amount)+' · Current status unavailable';
        state='historical';
      }
      url=prior.url;
    }
    if (key==='taskmarket-internet-court') {
      text='Verified receipt 507 · Duplicate proof blocked';
      state='complete';
    }
    if (key==='pnp-ethpq') details+=' Research and claims require owner review.';
    if (key==='odyssey' && odyssey?.completed?.length!==3 && !entry?.locked)
      state=odyssey?.in_flight ? 'awaiting verification' : 'owner review';
    if (!Object.hasOwn(names,key) || entry?.locked) {
      state='blocked';
      details='Locked or unsupported task. No automatic action.';
    }
    return {title:label(key),state,text,url,details,at:snapshot.observed_at};
  });
}
function research(snapshot) {
  const rows=(snapshot.research || []).map(row=>({title:`${row.title} · #${row.pr}`,
    state:row.superseded_by ? 'superseded' : row.status,
    text:[row.preflight ? 'Hosted preflight passed for this revision' : 'Exact hosted preflight unavailable',
      row.candidate_gas ? `${number(row.candidate_gas)} gas` : '',
      row.next_limit ? `Next qualifying limit ${number(row.next_limit)} gas` : ''].filter(Boolean).join(' · '),
    details:row.superseded_by ? `Superseding accepted PR #${row.superseded_by}. Frontier ${number(row.frontier_gas)} gas, checked ${ist(row.frontier_checked_at)}. Claim unqualified.` : '',
    url:`${upstream}/pull/${row.pr}`,category:'research'}));
  const runtime=snapshot.research_runtime;
  const experiment=runtime?.data?.last_verified;
  const frontier=runtime?.data?.latest?.frontier;
  const activity=experiment ? [{title:`Latest certified coset design · ${experiment.design}`,state:experiment.full_proof,
    text:experiment.corpus_gas ? `${number(experiment.corpus_gas)} corpus gas · ${number(experiment.runtime_bytes)} bytes` : 'Awaiting corpus measurement',
    details:`${number(experiment.monomials)} kernel terms · ${human(runtime.state)} GitHub evidence`,
    at:experiment.created_at,url:runLink(experiment.run_id),category:'research'}] : [];
  const frontierRows=frontier ? [{title:`Observed finalized coset frontier · #${frontier.upstream_pr}`,state:'accepted',
    text:`${number(frontier.best_gas)} gas · ${number(frontier.cutoff)} maximum for the next rung`,
    at:runtime.data.latest.created_at,url:`${upstream}/pull/${frontier.upstream_pr}`,category:'research'}] : [];
  return [...activity,...frontierRows,{title:'Best measured coset design · r4-bottom',state:'Proof timed out',
    text:'9,456 corpus gas · 1,824 bytes',details:'The latest local run of the official checker reached its 900-second limit.',
    url:`${github}/blob/main/research/ethpq/experiment-journal.md#leanpcs-coset-proof-obstruction`,category:'research'},
  {title:'LeanDA membership weights · #260',state:'accepted',text:'Upstream research note',
    at:'2026-12-07T05:45:56Z',url:'https://github.com/MuncleUscles/verified-ethereum/pull/260',category:'research'},
  {title:'Staged Keccak literal pool',state:'Full equivalence passed',text:'13,529 bytes · 22,876 gas',
    details:'The gas cutoff observed during testing was 22,451. Upstream submission remains gated.',
    url:`${github}/blob/main/research/ethpq/experiment-journal.md#keccak-literal-pool`,category:'research'},...rows];
}
function render(snapshot) {
  const account=snapshot.account || {}, rewards=account.recent || snapshot.rewards || {}, counts=snapshot.mission_counts || {};
  const summary=ops(snapshot), researchRows=research(snapshot);
  const history=(account.verified_history || []).map(row=>({title:label(row.mission),state:'credited',text:amount(row.amount),
    details:[row.id,row.tx].filter(Boolean).join(' · '),url:row.url,at:row.observed_at,category:'reward',id:row.id}));
  const receipts=(snapshot.receipts || []).map(row=>({title:label(row.task || row.trial),state:row.status,
    text:[typeof row.credited_glp==='number' && row.credited_glp>0 ? `${amount(row.credited_glp)} credited` : '',
      typeof row.pending_glp==='number' && row.pending_glp>0 ? `${amount(row.pending_glp)} pending` : '',row.receipt_id || row.attempt_id].filter(Boolean).join(' · '),
    details:row.tx_hash || '',at:row.observed_at,url:portal,category:'reward',id:row.receipt_id}));
  const paid = amount(account.verified_history_glp), current=amount(account.season_2_glp), pending=amount(account.pending_argue_glp);
  pairs('overview-metrics',[
    ['Season 2 GLP',current,'Official account total'],['Season 2 rank',number(account.season_2_rank),'Official global rank'],
    ['Earlier mission credits',paid,'8 Dec snapshot · separate from Argue.fun'],['Argue.fun verification',amount(account.argue_history?.amount),'Historical task evidence'],
    ['Completed / open',`${number(counts.completed)} / ${number(counts.open)}`,'Eligible Portal catalog'],
    ['Community points',number(account.community_points),`Rank · ${number(account.community_rank)}`],
    ['Builder points',number(account.builder_points),`Contributions · ${number(account.contributions)}`],
    ['Scheduled coverage',snapshot.schedule ? `${snapshot.schedule.successful_slots_24h} / ${snapshot.schedule.expected_slots_24h ?? 24}` : 'Unavailable','Settled expected slots'] ],true);
  pairs('reward-metrics',[
    ['Season 2 account GLP',current,'Account scope unavailable through agent API'],['Earlier mission history',paid,'8 Dec snapshot · separate from Argue.fun'],
    ['Recent Portal receipts',amount(rewards.credited_glp),'Identified, deduplicated receipts'],['Pending verification',pending,'Argue.fun proof'] ],true);
  const heartbeat=snapshot.schedule?.last_success;
  const stale=snapshot.freshness?.automation==='stale';
  $('health').textContent=stale ? 'Stale schedule evidence' : heartbeat ? 'Heartbeat recorded' : 'Awaiting schedule evidence';
  $('health').dataset.kind=heartbeat && !stale ? 'good' : 'warn';
  list('mission-records',missions(snapshot),'Official mission data unavailable.');
  list('verified-history',history,'Verified mission history unavailable.');
  list('receipts',receipts,'Portal returned no recent receipts.');
  list('research-records',researchRows,'Research evidence unavailable.');
  const board=snapshot.ethpq_board;
  $('board-caption').textContent=board ? `Matched finalized Season 1 records · ${ist(board.observed_at)} · ${board.unmatched_finalized_records} unmatched and excluded` : 'Official snapshot unavailable.';
  list('research-board',(board?.rows || []).map((row,index)=>({title:`${index+1}. @${row.login}`,
    text:`${row.accepted}/${row.decided} credits (${Math.round(row.accepted/row.decided*100)}%) · ${number(row.research_points)} native research points`,
    url:`https://github.com/${row.login}`})),'No matched records.');
  const learn=snapshot.learning, outcome=snapshot.research_runtime?.data;
  const daily=outcome?.daily, execution=outcome?.last_daily_execution;
  const decisions=[];
  if (daily) decisions.push({title:'Daily research',state:daily.state,
    text:`${human(daily.trigger)} · ${daily.queued} queued · ${daily.executed} tested in this run · ${daily.ready} current candidates ready for review`,
    at:daily.at,url:runLink(daily.run_id)});
  if (execution && execution.run_id !== daily?.run_id) decisions.push({title:'Last daily run with experiments',
    text:`${human(execution.trigger)} · ${execution.executed} tested`,at:execution.at,url:runLink(execution.run_id)});
  for (const row of snapshot.tracked_research?.data?.experiments || []) decisions.push({
    title:row.branch,state:row.status,text:row.commit ? `Latest CI · ${row.commit.slice(0,7)}` : 'GitHub Actions evidence unavailable.',
    at:row.at,url:row.run_id ? runLink(row.run_id) : undefined});
  for (const row of snapshot.tracked_research?.data?.upstream || []) decisions.push({
    title:`ETHPQ upstream #${row.pr}`,state:row.status,url:`${upstream}/pull/${row.pr}`});
  if (learn) decisions.push({title:'Wizard learning history',text:`${learn.kept} kept · ${learn.given} given · ${learn.repeated_failures} repeated failures`,
    details:learn.fee_records ? `Settled primary fees ${tokenAmount(learn.verified_primary_spend_wei,18)} GEN across ${learn.fee_records} receipts.` : 'Settled fee evidence unavailable.',
    url:github+'/blob/main/learning/wizard-strategy-review.md'});
  list('learning',decisions,'Learning evidence unavailable.');
  const workers=snapshot.worker_opportunities;
  $('workers-observed').textContent=workers ? `Last evidence check · ${ist(workers.observed_at)}` : 'Source unavailable';
  list('workers',(workers?.candidates || []).filter(row=>Date.parse(row.deadline)>Date.now()).map(row=>({title:row.reference,
    state:row.identity_gate==='tap_unverified' ? 'TAP required' : row.worker_fee==='global_free_quota_exhausted' ? 'Free quota exhausted' : 'Terms review',
    text:`${tokenAmount(row.net_reward_base_units)} ${row.token} listed · closes ${ist(row.deadline)}`,
    url:row.finalized_funding_tx ? `${row.chain===8453 ? 'https://basescan.org' : 'https://explore.tempo.xyz'}/tx/${row.finalized_funding_tx}` : 'https://taskmarket.dev/explorer'})),'No current opportunity snapshot.');
  activity=[...new Map([...history,...receipts,...researchRows,...summary].filter(row=>row.at).map(row=>[`${row.category}:${row.id || row.title}`,row])).values()]
    .sort((a,b)=>Date.parse(b.at)-Date.parse(a.at));
  list('overview-activity',activity.slice(0,4),'No recent evidence.');
  renderActivity();
  pairs('settings-records',[['Agent','698'],['Linked wallet',snapshot.wallet || 'Unavailable'],
    ['Chain','Studio · 61999'],['Access','Owner session · expires after 15 minutes']]);
  $('data').hidden=$('navigation').hidden=$('logout').hidden=$('refresh').hidden=$('side-foot').hidden=false;
  $('login').hidden=true;
  navigation();
  $('message').textContent=`Portal profile checked ${ist(snapshot.observed_at)}`;
}
function signedOut() {
  ++controlVersion;
  showMode(null);
  $('data').hidden=$('navigation').hidden=$('logout').hidden=$('refresh').hidden=$('side-foot').hidden=true;
  for (const node of $('data').querySelectorAll('dl,ul,ol,.metrics')) node.replaceChildren();
  for (const id of ['health','coverage-count','workers-observed','board-caption']) $(id).textContent='';
  activity=[];
  $('login').hidden=false;
  $('location').textContent='Owner access';
  $('message').textContent='';
}
async function load() {
  activeRequest?.abort();
  const request=new AbortController();
  activeRequest=request;
  const modeRequest=loadMode(request.signal);
  $('refresh').disabled=true;
  try {
    const response=await fetch('/dashboard/data',{cache:'no-store',signal:request.signal});
    if (activeRequest!==request || isSigningOut) return;
    if (response.status===401) return signedOut();
    if (!response.ok) throw Error('Portal unavailable');
    const snapshot=await response.json();
    if (activeRequest===request && !isSigningOut) render(snapshot);
  } catch {
    if (activeRequest!==request || isSigningOut) return;
    $('message').textContent=$('data').hidden ? 'Portal profile is currently unavailable. Sign in or retry shortly.' : 'Refresh failed. The last verified snapshot is still displayed.';
    if ($('data').hidden && !operationMode) $('login').hidden=false;
  } finally {
    await modeRequest;
    if (activeRequest===request) $('refresh').disabled=false;
  }
}
$('login').addEventListener('submit',async event=>{
  event.preventDefault();
  const button=event.currentTarget.querySelector('button');
  const owner_code=$('owner-code').value;
  $('owner-code').value='';
  button.disabled=true;
  try {
    const response=await fetch('/dashboard/session',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({owner_code})});
    if (response.ok) await load();
    else $('message').textContent=response.status===429 ? 'Too many attempts. Try again shortly.' : 'Could not sign in.';
  } catch { $('message').textContent='Sign-in service unavailable.'; }
  finally { button.disabled=false; }
});
$('logout').addEventListener('click',async()=>{
  isSigningOut=true;
  activeRequest?.abort();
  $('logout').disabled=true;
  try {
    const response=await fetch('/dashboard/session',{method:'DELETE'});
    if (!response.ok) throw Error('Sign-out failed');
    signedOut();
    $('owner-code').focus();
  } catch { $('message').textContent='Could not sign out. Try again.'; }
  finally { isSigningOut=false; $('logout').disabled=false; }
});
const systemTheme=matchMedia('(prefers-color-scheme: dark)');
function setTheme(value,persist=false) {
  const preference=['system','light','dark'].includes(value) ? value : 'system';
  document.documentElement.dataset.theme=preference==='system' ? (systemTheme.matches ? 'dark' : 'light') : preference;
  $('theme').value=preference;
  if (persist) try { localStorage.setItem('agent698-theme',preference); } catch {}
}
let stored;
try { stored=localStorage.getItem('agent698-theme'); } catch {}
setTheme(stored);
systemTheme.addEventListener('change',()=>setTheme($('theme').value));
$('theme').addEventListener('change',()=>setTheme($('theme').value,true));
$('theme-toggle').addEventListener('click',()=>setTheme(document.documentElement.dataset.theme==='dark' ? 'light' : 'dark',true));
$('refresh').addEventListener('click',load);
$('activity-filter').addEventListener('change',renderActivity);
window.addEventListener('hashchange',navigation);
load();
