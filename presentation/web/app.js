const main = document.querySelector('#main');
const nav = document.querySelector('#nav');
const search = document.querySelector('#search');
const notice = document.querySelector('#notice');
const pages = [['⌂','Mission'], ['◇','Agents'], ['▧','Results'], ['⚙','Settings']];
const escape = value => String(value ?? '').replace(/[&<>"']/g, letter =>
  ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'})[letter]);
const pill = value => `<span class="pill ${escape(value?.split(' ')[0])}">${escape(value)}</span>`;
const button = (label, action, variant = '') => `<button class="${variant}" data-action="${action}">${label}</button>`;
const panel = (title, html) => `<section class="panel"><h2>${title}</h2>${html}</section>`;
const empty = message => `<p class="empty">${message}</p>`;
const details = (label, value) => `<details data-record><summary>${label}</summary><pre>${escape(JSON.stringify(value, null, 2))}</pre></details>`;
const item = (label, sub, right = '') => `<div class="item row" data-record><div><h3>${label}</h3><p>${sub}</p></div>${right}</div>`;
let page = 0, state, agents = {}, skills = {}, missions = [], events = [], stream, evaluation, knowledge = {}, selectedAgent = "orchestrator", fresh = false;
let buildSequence = 0;

async function api(path, method = 'GET', value) {
  const options = {method};
  if (value !== undefined) {
    options.headers = {'Content-Type': 'application/json'};
    options.body = JSON.stringify(value);
  }
  const response = await fetch('/api' + path, options);
  if (!response.ok) {
    const payload = await response.json().catch(() => ({}));
    const message = Array.isArray(payload.detail)
      ? payload.detail.map(error => error.loc.slice(1).join('.') + ' — ' + error.msg).join(' | ')
      : payload.detail;
    throw new Error(message || `Request failed (${response.status})`);
  }
  return response.json();
}
const path = suffix => '/missions/' + state.id + suffix;
function notify(message) {
  notice.className = message ? 'notice' : '';
  notice.textContent = message;
}
async function select(id) {
  stream?.close();
  state = await api('/missions/' + id);
  events = await api(path('/events'));
  const source = new EventSource('/api' + path('/stream'));
  stream = source;
  source.onmessage = async ({data}) => {
    if (source !== stream) return;
    const entry = JSON.parse(data);
    if (events.some(event => event.seq === entry.seq)) return;
    events.push(entry);
    const sequence = ++buildSequence;
    try {
      const next = await api('/missions/' + id);
      if (source !== stream || sequence !== buildSequence) return;
      state = next;
      if ([0,2].includes(page) && !main.querySelector('input:focus, textarea:focus, select:focus') && !main.querySelector('details[open]')) render();
    } catch (error) { notify(error.message); }
  };
  source.onerror = () => { if (source === stream) notify('Activity connection interrupted. Reconnecting…'); };
  source.onopen = () => { if (notice.textContent.startsWith('Activity connection')) notify(''); };
}
const agentName = id => agents[id]?.name || id;
const timestamp = value => new Date(value).toLocaleTimeString([], {hour:'2-digit',minute:'2-digit'});
const missionForm = () => panel('Create a mission', `<form data-form="create">
  <label>Mission title<input name="title" required maxlength="100" placeholder="Legacy payroll evidence review"></label>
  <label>Target IPv4 address<input name="target" inputmode="decimal" placeholder="192.168.56.10"></label>
  <label>Review objective<textarea name="objective" required maxlength="1500" placeholder="Describe the objectives and constraints"></textarea></label>
  <label class="check"><input name="model_analysis" type="checkbox"> Enable model analysis for sanitized evidence and objectives</label>
  <button class="primary">Create draft</button></form>`);
const upload = () => panel('Import evidence', `<form data-form="upload">
  <label>Evidence JSON file<input name="file" type="file" accept=".json,application/json" required></label>
  <small>One record per file with source, asset, kind and observation. <a href="/static/evidence-example.json" download>Download example</a></small>
  <button>Import evidence record</button></form>`);
const timeline = (limit = events.length, compact = false) => events.length
  ? `<ol class="timeline">${events.slice(-limit).reverse().map(entry =>
    `<li data-record><time datetime="${escape(entry.timestamp)}">${timestamp(entry.timestamp)}</time><h3>${escape(compact ? entry.type.replaceAll('_',' ').replace(/^./, letter=>letter.toUpperCase()) : entry.description)}</h3><small>${escape(entry.agent ? agentName(entry.agent) : compact ? entry.description : entry.type.replaceAll('_',' '))}</small></li>`).join('')}</ol>`
  : empty('Mission events will appear here.');
const summary = (icon, value, name, sub) => `<div class="metric"><span class="icon" aria-hidden="true">${icon}</span><div><strong>${value}</strong>${name}<small>${sub}</small></div></div>`;
function dashboard() {
  if (!state) return `<div class="hero"><div><small>Mission workspace</small><h2>Review lab evidence with human oversight</h2><p>Start with a synthetic mission or create a draft for supplied observations.</p></div><div></div><div class="actions">${button('Load demo →','demo')}</div></div>${missionForm()}`;
  const progress = Math.round(state.tasks.filter(t=>['completed','rejected','failed','blocked'].includes(t.status)).length / state.tasks.length*100);
  const done = state.tasks.filter(t=>t.status==='completed').length;
  const pending = state.approvals.filter(a=>a.status==='pending').length;
  const denied = events.filter(e=>e.type==='policy_blocked').length;
  const controls = {draft:['start','stop'], running:['pause','stop'], paused:['resume','stop']}[state.status] || [];
  return `<section class="hero"><div><small>${state.demo ? 'Synthetic demonstration' : 'Evidence review mission'}</small>
    <h2>${escape(state.title)}</h2><p>${escape(state.objective)}</p>${state.target ? `<small>Target ${escape(state.target)}</small>` : ''}</div>
    <div>${pill(state.status)}<small>${progress}% resolved</small><progress value="${progress}" max="100" aria-label="Resolved mission tasks"></progress></div>
    <div class="actions">${controls.map(action=>button(action[0].toUpperCase()+action.slice(1),action)).join('')}${button('Review approvals','approvals')}</div></section>
    <div class="metrics">${summary('◎',progress+'%','Mission Progress','Resolved tasks')}${summary('◇',state.tasks.length,'Total Tasks',done+' completed')}${summary('◈',state.findings.length,'Findings','Candidate observations')}${summary('♙',pending,'Pending Approvals','Human validation')}${summary('ϟ',denied,'Policy Denials','Blocked requests')}</div>
    <div class="grid">${panel('Mission Plan',state.tasks.map(task=>`<details data-record><summary>${escape(task.id)} · ${escape(agentName(task.agent))} ${pill(task.status)}</summary><p>${escape(task.rationale)}</p><small>${escape(task.acceptance)} · Depends on ${escape(task.dependencies.join(', ') || 'mission input')}</small></details>`).join(''))}
    ${panel('Agent Activity',Object.keys(agents).map(id=>{
      const tasks = state.tasks.filter(t=>t.agent===id);
      return item(escape(agentName(id)),escape(agents[id].description),pill(tasks.find(t=>t.status==='awaiting approval')?.status || tasks.find(t=>t.status==='pending')?.status || tasks.at(-1)?.status || 'idle'));
    }).join(''))}${panel('Recent Activity',`<div class="compact">${timeline(5,true)}</div>`)}</div>
    <div class="grid lower">${panel('Key Findings',state.findings.map(f=>item(escape(f.title),escape(f.description),pill(f.verification))).join('')||empty('Candidate findings will appear after evidence review.'))}
    ${panel('Model activity', modelMetrics())}</div>
    ${['draft','paused'].includes(state.status) ? `<div class="forms">${upload()}${panel('Scope & Review Policy','<p>192.168.56.0/24 · Excludes 192.168.56.1 and 192.168.56.150.</p><p>Imported records remain unverified. Impact reviews require a documented approval.</p>')}</div>` : ''}
    <section id="approvals" class="stack">${state.demo ? panel('Synthetic Scope Check',`<div class="actions">${button('Check 192.168.56.1','scope:1')}${button('Check 192.168.56.150','scope:150')}</div>`) : ''}${approvals()}</section>`;
}
function studio() {
  const id = selectedAgent, a = agents[id];
  if (!a) return empty('Agent configuration unavailable.');
  const cards = state?.decisions.filter(card => card.agent === id) || [];
  const memory = state?.memory.filter(record => record.agent === id) || [];
  return panel('Agent roster',`<div class="actions">${Object.keys(agents).map(key=>button(escape(agentName(key)), 'agent:'+key, key===id?'primary':'')).join('')}</div>`) + panel(escape(a.name),`<form data-form="agent" data-id="${id}">
    <label>Name<input name="name" value="${escape(a.name)}" required maxlength="80"></label>
    <label>Description<input name="description" value="${escape(a.description)}" required maxlength="250"></label>
    <label>Model review instructions<textarea name="prompt" required maxlength="1000">${escape(a.prompt)}</textarea></label>
    <label>Analysis provider<select name="provider">${['deterministic','groq','local','remote'].map(value=>`<option value="${value}" ${a.provider===value?'selected':''}>${value}</option>`).join('')}</select></label>
    <label>Model identifier<input name="model" value="${escape(a.model)}" required maxlength="120"></label>
    <div class="forms"><label>Temperature<input name="temperature" type="number" min="0" max="1" step=".05" value="${a.temperature}" required></label>
    <label>Output token limit<input name="max_tokens" type="number" min="32" max="500" value="${a.max_tokens}" required></label></div>
    <label>Confidence weights in source, quality, consistency, agreement order<input name="weights" value="${a.weights.join(', ')}" required></label>
    <div class="forms"><label>Memory records<input name="memory_limit" type="number" min="0" max="10" value="${a.memory_limit}" required></label>
    <label>Reference chunks<input name="reference_limit" type="number" min="0" max="5" value="${a.reference_limit}" required></label></div>
    <small>Assigned skill · ${escape(skills[id])}. Impact and extent reviews use local processing.</small>
    <button>Save agent configuration</button></form>
    <div class="actions">${button('Restore file defaults','reset-agent:'+id)}</div>`) +
    panel('Recent decisions',cards.map(decision).join('')||empty('No decisions for this role.')) +
    panel('Mission memory',memory.map(m=>item(escape(m.type+' · '+m.verification),escape(m.content))).join('')||empty('No memory for this role.'));
}
function approvals() {
  return state.approvals.map(a => panel(`Offline impact review ${pill(a.status)}`, `<p>${escape(a.envelope.operation.asset)} · ${escape(a.envelope.policy)}</p>
    ${details('Bound proposal',a.envelope)}
    ${a.reason ? `<p>${escape(a.reason)}</p>` : ''}
    ${a.status==='pending' && state.status==='running' ? `<form data-form="approval" data-id="${a.id}"><label>Decision reason<input name="reason" required maxlength="500"></label>
    <div class="actions"><button class="primary" name="decision" value="approved">Approve offline review</button><button name="decision" value="rejected">Reject</button></div></form>` : ''}`)).join('') || empty('No proposals recorded.');
}
function findings() {
  return panel('Executive Summary',`<p>${escape(state.objective)}</p><p>${state.findings.length} candidate configuration observation(s).</p>`) +
    panel('Scope & Methodology', '<p>Offline review of supplied evidence in the configured lab scope. Impact review requires a recorded human decision.</p>') +
    panel('Findings & Recommendations',state.findings.map(f=>{
      const original = state.evidence.filter(e=>f.evidence_ids.includes(e.id));
      const sources = state.evidence.filter(e=>e.asset===f.asset && ['configuration','impact'].includes(e.kind)
        && (e.kind!=='impact' || state.approvals.some(a=>a.status==='approved' && a.envelope.operation.evidence_id===e.id))
        && e.provenance==='imported' && !original.some(o=>o.id===e.id || o.source.toLowerCase()===e.source.toLowerCase()));
      return `<div class="item" data-record>${item(escape(f.title+' · '+f.asset),escape(f.description),pill(f.verification))}
        <p>${escape(f.remediation)}</p>${details('Evidence and validation record',f)}
        ${!state.demo && state.status!=='stopped' && f.verification==='unverified' && sources.length ? `
          <form data-form="validate" data-id="${f.id}"><label>Independent evidence<select name="evidence_id">${sources.map(e=>
            `<option value="${e.id}">${escape(e.source+' · '+e.kind)}</option>`).join('')}</select></label>
          <label>Validation rationale<input name="reason" required maxlength="500"></label>
          <button>Record operator validation</button></form>` : ''}</div>`;
    }).join('')||empty('No configuration observations recorded.')) +
    panel('Evidence Appendix', state.evidence.map(e=>details(escape(e.source+' · '+e.kind),e)).join('')||empty('No evidence imported.')) +
    panel('Governance & Maturity','<p>Conclusions remain unverified pending independent corroboration. Confidence expresses evidence support.</p>') +
    '<div class="actions">'+`<a class="link primary" href="/api${path('/report.pdf')}">Download report PDF</a>`+button('Download report JSON','report')+'</div>';
}
function decision(d) {
  const hypothesis = d.model_analysis?.result;
  const body = [
    ['Observation', d.observation], ['Model hypothesis', hypothesis?.conclusion],
    ['Explanation', d.explanation], ['Justification', d.justification],
    ['Verification', d.verification], ['Limits', d.limitations], ['Policy', d.policy],
    ['Human decision', d.human_decision && d.human_decision + ' · ' + d.human_reason],
    ['Evidence confidence', d.confidence + ' (heuristic)'],
    ['Evidence and references', d.evidence_ids.join(', ') || 'No evidence'],
    ['Confidence components', Object.entries(d.components).map(([key, value])=>key.replaceAll('_',' ')+': '+value.toFixed(2)).join(' · ')],
    ['Retrieved memory', d.retrieved_memory?.map(m=>m.content).join(' · ')],
    ['Verification issues', d.critic_feedback?.map(f=>f.claim+' · '+f.issue).join(' · ')]
  ].filter(([,text])=>text).map(([label,text])=>`<dt>${label}</dt><dd>${escape(text)}</dd>`).join('');
  return `<details data-record><summary>${escape(agentName(d.agent)+' · '+d.task+' · '+d.outcome)}</summary>
    <dl>${body}</dl>${details('Complete captured record',d)}
    ${button('Draft completeness note','note:'+d.id)}<p class="model-note" aria-live="polite"></p></details>`;
}
function modelMetrics() {
  const completed = events.filter(event=>event.type==='model_completed');
  const failed = events.filter(event=>event.type==='model_failed');
  if (!completed.length && !failed.length) return empty('No model calls recorded.');
  const measured = completed.filter(event=>Number.isInteger(event.tokens?.total_tokens));
  const tokens = measured.reduce((sum,event)=>sum+event.tokens.total_tokens,0);
  return `<p>${completed.length} responses · ${failed.length} failures · ${measured.length ? tokens+' reported tokens' : 'Token usage unavailable'}</p>`+
    [...completed,...failed].slice(-8).map(e=>item(escape(agentName(e.agent)), escape(e.description), pill(e.latency_ms+' ms'))).join('');
}
function content() {
  if (page===0) return dashboard();
  if (page===1) return studio();
  if (page===2) return state ? findings()+panel('Decision Replay',state.decisions.map(decision).join('')||empty('No decisions recorded.'))+
    panel('Audit Timeline',timeline()) : empty('Create a mission to review results.');
  return panel('Locked scope', '<p>192.168.56.0/24 · Excluded: 192.168.56.1 and 192.168.56.150. All review tools process supplied records.</p>')+
    panel('Knowledge sources', `<p>Local index · ${escape(knowledge.local_sources?.join(', ') || 'No indexed sources')}</p><p>Model-shareable index · ${escape(knowledge.shareable_sources?.join(', ') || 'No shareable sources indexed')}</p>
    <p>Unreadable files · ${escape([...(knowledge.local_errors || []), ...(knowledge.shareable_errors || [])].join(', ') || 'None')}</p>`)+
    panel('Model service', '<p>Configure providers per role in Agents. Endpoints and API credentials come from the server environment.</p>')+
    panel('Evaluation', '<p>Run the deterministic regression checks.</p><div class="actions">'+button('Run benchmark','evaluate')+'</div>')+
    (evaluation?.cases ? panel('Measured checks',evaluation.cases.map(c=>item(escape(c.name),escape(c.detail),pill(c.passed?'completed':'failed'))).join('')+`<p>${evaluation.passed} / ${evaluation.cases.length} cases passed · ${evaluation.latency_ms} ms</p>`) : '');
}
function filter() {
  const query = search.value.trim().toLowerCase();
  main.querySelectorAll('[data-record]').forEach(record=>{record.hidden=!!query&&!record.textContent.toLowerCase().includes(query);});
}
function render() {
  document.title = 'Sentinel AI · ' + pages[page][1];
  nav.innerHTML = pages.map(([icon,label],i)=>`<button data-action="view:${i}" ${page===i?'aria-current="page"':''}><span class="icon" aria-hidden="true">${icon}</span>${label}</button>`).join('');
  const options = missions.map(m=>`<option value="${m.id}" ${state?.id===m.id?'selected':''}>${escape(m.title)}</option>`).join('');
  main.innerHTML = `<div class="heading"><div><h1>${pages[page][1]}</h1><p>${page===0?'Monitor evidence reviews, agent activity and human decisions.':state?escape(state.title):'Sentinel AI workspace'}</p></div>
    <div class="actions">${options?`<select id="mission" aria-label="Select a mission">${options}</select>`:''}
    ${page===0&&state?button('New mission','new'):''}${page===0&&state?button('Load demo','demo'):''}</div></div>
    <div class="stack">${fresh&&page===0?missionForm():content()}</div>`;
  filter();
}
async function create(value) {
  const created = await api('/missions','POST',value);
  missions = await api('/missions');
  await select(created.id);
  fresh = false;
  page = 0;
}
search.addEventListener('input',filter);
document.addEventListener('change',async event=>{
  if(event.target.id!=='mission') return;
  try {await select(event.target.value);fresh=false;render();}catch(error){notify(error.message);}
});
document.addEventListener('click', async event=>{
  const target=event.target.closest('[data-action]');
  if(!target) return;
  const [action,value]=target.dataset.action.split(':');
  target.disabled=true;
  notify('');
  try {
    if(action==='view'){page=Number(value);fresh=false;search.value='';}
    else if(action==='agent'){selectedAgent=value;}
    else if(action==='reset-agent'){agents[value]=await api('/agents/'+value+'/reset','POST',{});}
    else if(action==='approvals'){document.querySelector('#approvals')?.scrollIntoView();return;}
    else if(action==='new'){fresh=!fresh;}
    else if(action==='demo'){await create({title:'Legacy Payroll Evidence Assessment',objective:'Review synthetic legacy payroll and file-service evidence.',demo:true});}
    else if(action==='scope'){await api(path('/policy-check'),'POST',{asset:'192.168.56.'+value,evidence_id:'synthetic-scope-probe'});state=await api(path(''));}
    else if(action==='note'){
      const result=await api(path('/decisions/'+value+'/draft-note'),'POST',{});
      target.nextElementSibling.textContent=result.provider+' / '+result.model+' — '+result.note;
      return;
    }
    else if(action==='evaluate'){evaluation=await api('/evaluation');}
    else if(action==='report'){
      const data=await api(path('/report'));
      const url=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:'application/json'}));
      const link=document.createElement('a');link.href=url;link.download='sentinel-report.json';link.click();
      setTimeout(()=>URL.revokeObjectURL(url),1000);
      return;
    } else {state=await api(path('/control/'+action),'POST',{});}
    render();
  }catch(error){notify(error.message);}finally{target.disabled=false;}
});
main.addEventListener('submit',async event=>{
  event.preventDefault();
  const form=event.target;
  const data=Object.fromEntries(new FormData(form,event.submitter));
  event.submitter.disabled=true;
  notify('');
  try{
    if(form.dataset.form==='create') await create({...data,target:data.target.trim()||null,model_analysis:data.model_analysis==="on",demo:false});
    if(form.dataset.form==='upload'){
      if(data.file.size>8192) throw new Error('Evidence files must be 8 KB or smaller.');
      await api(path('/evidence'),'POST',JSON.parse(await data.file.text()));
      state=await api(path(''));
    }
    if(form.dataset.form==='approval'){
      await api(path('/approvals/'+form.dataset.id),'POST',data);
      state=await api(path(''));
    }
    if(form.dataset.form==='validate'){
      await api(path('/findings/'+form.dataset.id+'/validate'),'POST',data);
      state=await api(path(''));
    }
    if(form.dataset.form==='agent'){
      const id=form.dataset.id;
      const weights=data.weights.split(',').map(value=>Number(value.trim()));
      agents[id]=await api('/agents/'+id,'PUT',{...agents[id],...data,weights,
        temperature:Number(data.temperature),max_tokens:Number(data.max_tokens),memory_limit:Number(data.memory_limit),reference_limit:Number(data.reference_limit)});
    }
    render();
  }catch(error){notify(error.message);}finally{event.submitter.disabled=false;}
});
try{
  [agents,missions,skills,knowledge]=await Promise.all([api('/agents'),api('/missions'),api('/skills'),api('/knowledge')]);
  if(missions.length) await select(missions[0].id);
  render();
}catch(error){main.textContent='Workspace unavailable.';notify(error.message);}
