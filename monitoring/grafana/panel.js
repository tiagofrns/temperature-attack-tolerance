// Business Text runs this after each Infinity refresh. The selected ID and
// scroll position belong to the tab, not to the Grafana dashboard definition.
const root = context.element.querySelector('.mtd-route');
const data = context.dataFrame?.meta?.custom?.data;
if (!root || !Array.isArray(data?.requests)) {
  if (root) root.textContent = 'No data from the MTD proxy.';
  return;
}
const { active, variants, changes, requests, mode, at } = data;
const names = {flask:'Flask', go:'Go', rust:'Rust', none:'No route'};
const reasons = {timer:'Timer', failover:'Failover', recovery:'Recovery', startup:'Startup'};
const sources = {storage:'Storage', cache:'Cache', fallback:'Cache fallback'};
const labels = ['flask','go','rust'];
const esc = s => String(s ?? '—').replace(/[&<>"']/g, c =>
  ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'})[c]);
const clock = t => new Date(t).toLocaleTimeString('en-GB', {hour12:false});
const precise = t => clock(t) + '.' + String(t % 1000).padStart(3,'0');
const number = v => typeof v === 'number' ? v.toFixed(2) : '—';
const image = v => v?.image?.startsWith('10.171.72.91:5050/')
  ? esc(v.image.split('/').pop()+' · '+v.imageID?.replace('sha256:','').slice(0,12))
  : esc(v?.image?.replace(/^docker\.io\/library\//,'') || '—');
const read = k => sessionStorage.getItem('mtd.route.'+k);
const save = (k,v) => sessionStorage.setItem('mtd.route.'+k,v);
const recent = requests[0];
const replica = e => e?.responded && e.pod ? e.pod.split('-').pop() : '—';
const storage = e => e?.storagePod ? 'ID matched' : e?.source==='storage' ? 'Unconfirmed'
  : e?.source==='fallback' ? 'Fallback' : e?.source==='cache' ? 'Cache' : e?.status===429 ? 'Skipped' : '—';
const outcomes = {
  success:'Passed', wrong_average:'Wrong average', invalid_response:'Invalid response',
  http_error:'HTTP error', timeout:'Timeout', connection_error:'Connection error',
  no_data:'No measurements', data_changed:'Data changed', reference_unavailable:'Reference unavailable'
};
const temperature = v => Number.isFinite(v) ? number(v)+' °C' : '—';
function result(e) {
  const key = e.validation?.outcome;
  if (!key) return ['—', data.validationAvailable ? 'No matching check' : 'Client unavailable', ''];
  if (key==='success') return ['Pass', outcomes[key], 'ok'];
  if (['no_data','data_changed','reference_unavailable'].includes(key))
    return ['N/A', outcomes[key], ''];
  return ['Fail', outcomes[key] || 'Unknown result', 'warn'];
}

function trace(e, selected) {
  if (!e) return '';
  const [, label, tone] = result(e);
  const field = (label, value) => `<span><b>${label}</b> <span class="identifier">${esc(value)}</span></span>`;
  return `<div class="validation">
    <span><b>Client check</b> <span class="${tone}">${esc(label)}</span></span>
    ${field('Expected', temperature(e.validation?.expected))}
    ${field('Observed', temperature(e.validation?.observed))}
  </div><div class="trace">
    ${field('Request ID', e.id)}
    ${field('Analytics pod', e.responded ? e.pod : null)}
    ${field('Storage', e.storagePod || storage(e))}
    ${selected ? field('Pod UID', e.podUID) + field('Image digest', variants[e.backend]?.imageID) : ''}
  </div>`;
}

// Trace one completed request. The current deployment remains visible above it.
function diagram(e, faded) {
  const b = e?.backend;
  const hit = Boolean(e?.storagePod);
  const lines = [], nodes = [];
  function node(x,y,w,name,detail,on,tip='') {
    nodes.push(`<g transform="translate(${x} ${y})" class="node ${x===690?"backend":""} ${on?'used':''}">
      <title>${esc(tip || name)}</title>
      <rect x="${-w/2}" y="-28" width="${w}" height="56" rx="1"/>
      <text y="-3">${esc(name)}</text><text class="desc" y="16">${esc(detail)}</text></g>`);
  }
  function line(d,x,y,on) {
    // Draw the active segments last, including the shared stem of each fork.
    lines[on ? "push" : "unshift"](`<g class="link ${on?'used':''}"><path d="${d}"/><path d="M${x-6} ${y-4}l6 4 -6 4"/></g>`);
  }
  node(93,110,156,'Client','GET /average',!!e);
  node(365,110,166,'MTD Proxy',mode,!!e);
  node(1007,110,156,'Storage',storage(e),hit,e?.storagePod);
  line('M171 110H279',279,110,!!e);
  labels.forEach((key,i) => {
    const y = 38 + i*72, v = variants[key], used = b===key;
    const detail = used && e.pod ? 'Pod · '+replica(e) : !v ? 'Not configured'
      : !used && !v.healthy ? 'Unavailable' : v.target.replace(/\.analytics\.svc\.cluster\.local/, '');
    node(690,y,226,names[key],detail,used,[used && e.pod,used && e.podUID,v?.target,v?.image,v?.imageID].filter(Boolean).join('\n'));
    line(`M448 110H510V${y}H574`,574,y,used);
    line(`M803 ${y}H863V110H926`,926,110,used && hit);
  });
  const path = [e && 'Client', e && 'MTD Proxy', names[b], e?.pod, hit ? e.storagePod : e && storage(e)].filter(Boolean).join(' → ');
  return `<svg role="img" aria-label="${esc(path)}" class="flow ${faded?'old':e?.status>=400?'failed':''}" viewBox="0 0 1100 220">
    ${lines.join('')}${nodes.join('')}</svg>`;
}

function rows(rotations, selected) {
  if (rotations) return changes.map(c => `<div class="record">
    <span>${precise(c.at)}</span><span>${names[c.from]}</span><span>${names[c.to]}</span>
    <span>${image(variants[c.to])}</span><span>${reasons[c.reason]}</span></div>`).join('');
  return requests.map(r => {
    const [short, label, tone] = result(r);
    return `<button data-id="${esc(r.id)}" class="record" aria-pressed="${selected === r.id}">
    <span>${precise(r.at)}</span><span title="${esc(r.id)}">${esc(r.id.slice(0,12))}</span>
    <span>${r.first ? names[r.first]+' → ' : ''}${names[r.backend]}</span>
    <span title="${esc(r.pod)}&#10;${esc(r.podUID)}">${esc(replica(r))}</span>
    <span title="${esc(variants[r.backend]?.imageID)}">${esc(variants[r.backend]?.imageID?.replace(/^sha256:/,'').slice(0,12) || variants[r.backend]?.image)}</span>
    <span title="${esc(r.storagePod || sources[r.source])}">${storage(r)}</span>
    <span class="${tone}" title="${esc(label)}">${short}</span>
    <span class="${r.status!==200?'warn':''}">${esc(r.status)}</span>
    <span>${number(r.ms)}</span><span>${number(r.value)}</span></button>`;
  }).join('');
}

// Treat security tests as assertions. Only the verifier knows why admission failed.
async function releaseRows(list) {
  const tests = {
    'go-unsigned':'Unsigned image', 'go-untrusted':'Untrusted signer',
    'proxy-cross':'Wrong signing authority', 'go-wrong':'Incorrect temperature (95 °C)'
  };
  const deployments = {proxy:'MTD proxy', flask:'Flask', go:'Go', rust:'Rust'};
  const date = t => new Date(t*1000).toLocaleString('en-GB');
  const cell = (text, tone='') => `<td class="${tone}">${esc(text)}</td>`;
  function table(title, columns, items, renderRow) {
    return `<table><caption>${title}</caption>
      <thead><tr>${columns.map(c=>`<th scope="col">${c}</th>`).join('')}</tr></thead>
      <tbody>${Object.entries(items).map(([id,name])=>
        `<tr><th scope="row">${esc(name)}</th>${renderRow(id)}</tr>`).join('')}</tbody></table>`;
  }
  try {
    const query = encodeURIComponent('image_release_timestamp_seconds{job="image_release"}');
    const response = await fetch('/api/datasources/proxy/uid/prometheus/api/v1/query?query='+query);
    const {data} = await response.json();
    if (!response.ok || !Array.isArray(data?.result)) throw new Error();
    const latest = new Map();
    for (const {metric:m,value} of data.result) {
      const key = m.kind+'/'+m.component;
      const t = Number(value[1]);
      if (Number.isFinite(t) && t > (latest.get(key)?.t || 0)) latest.set(key,{...m,t});
    }
    const missing = '<td colspan="4">No check recorded</td>';
    list.innerHTML = table('Deployed images', ['Component','Signature','Functional check','Status','Last check'], deployments, id=>{
      const m = latest.get('deployment/'+id);
      if (!m) return missing;
      const valid = m.result==='Passed' && m.decision==='Running';
      const wrong = m.reason==='Wrong mean';
      const signature = valid || wrong ? 'Valid' : m.decision==='Rejected' ? 'Invalid' : 'Unknown';
      return cell(signature)+cell(valid ? 'Passed' : wrong ? 'Failed' : 'Unconfirmed')+
        cell(valid ? 'Running' : m.reason,valid?'ok':'warn')+cell(date(m.t));
    }) + table('Security tests', ['Scenario','Expected','Observed','Result','Last check'], tests, id=>{
      const m = latest.get('test/'+id);
      if (!m) return missing;
      const passed = m.result==='Passed' && m.decision==='Rejected';
      return cell('Reject')+`<td title="${esc(m.reason)}">${esc(m.decision)}</td>`+
        cell(passed ? 'Passed' : 'Failed', passed?'ok':'warn')+cell(date(m.t));
    });
    list.scrollTop = Number(read('scroll'));
  } catch {
    list.textContent = 'Release checks unavailable from Prometheus.';
  }
}

function render() {
  const selected = read('id'), rotations = read('tab')==='changes';
  const supply = read('tab')==='supply';
  const e = selected ? requests.find(r=>r.id===selected) : recent;
  const stale = Date.now()-at > 7500;
  const idle = !recent || Date.now()-recent.at > 10000;
  const v = variants[active];
  const columns = rotations ? ['Time','From','To','Image','Reason']
    : ['Time','Request ID','Backend','Pod','Image','Storage','Check','HTTP','ms','°C'];
  const counts = rotations && labels.map(key=>names[key]+' '+requests.filter(r=>r.responded && r.backend===key).length);
  const title = selected ? e ? `Request at ${precise(e.at)}` : 'Request no longer in history'
    : idle ? 'No recent requests' : '';
  root.innerHTML = `
    <div class="topline">
      <strong>${stale ? 'Last known image' : 'Active image'}</strong>
      <button class="image" aria-expanded="${!!read('details')}" title="${esc(v?.image)}&#10;${esc(v?.imageID)}">${v?.imageID?.startsWith('sha256:') ? names[active]+' · '+esc(v.imageID.slice(7,19)) : image(v)}</button>
      <span class="time ${stale?'warn':''}">${stale?'No updates since':'Updated at'} ${clock(at)}</span>
    </div>
    ${read('details') ? `<div class="full-id">${esc(v?.image)}<br>${esc(v?.imageID)}</div>` : ''}
    ${supply ? '' : `<div class="drawing">${diagram(e, !selected && (stale || idle))}</div>`}
    ${!supply && !rotations ? trace(e, selected) : ''}
    <div class="tabs">
      <button data-tab="requests" aria-pressed="${!rotations && !supply}">Requests</button>
      <button data-tab="changes" aria-pressed="${rotations}">Rotations</button>
      <button data-tab="supply" aria-pressed="${supply}">Supply chain</button>
      <span>${supply ? 'Status at last check · Prometheus' : rotations ? `Responses from the last ${requests.length} ${requests.length === 1 ? 'request' : 'requests'} · `+counts.join(' · ') : title}</span>
      ${selected ? '<button class="resume">Back to live</button>' : ''}
    </div>
    <div class="sheet ${supply?'supply':rotations?'rotations':'requests'}">
      ${supply ? '' : `<div class="record heading">${columns.map(c=>`<span>${c}</span>`).join('')}</div>`}
      <div class="records">${supply ? '' : rows(rotations,selected)}</div>
    </div>`;
  const list = root.querySelector('.records');
  if (supply) releaseRows(list);
  const index = requests.findIndex(r=>r.id===read('anchor'));
  const height = list.firstElementChild?.offsetHeight || 1;
  list.scrollTop = rotations ? Number(read('scroll')) : Math.max(0,index)*height;
  list.onscroll = () => {
    if (rotations || supply) save('scroll',list.scrollTop);
    else save('anchor',list.scrollTop>=height ? requests[Math.floor(list.scrollTop/height)]?.id || '' : '');
  };
  root.onclick = ev => {
    const b = ev.target.closest('button');
    if (!b) return;
    if (b.matches('.image')) save('details',read('details') ? '' : '1');
    else if (b.dataset.id) {
      save('id',b.dataset.id);
      const n = requests.findIndex(r=>r.id===b.dataset.id);
      save('anchor',requests[Math.max(0,n-2)].id);
    } else {
      save('tab',b.dataset.tab || 'requests');
      save('id','');
      save('anchor','');
      save('scroll','0');
    }
    render();
  };
}
render();
const timeout = setTimeout(render, Math.max(100, at+7600-Date.now()));
return () => clearTimeout(timeout);
