const $ = id => document.getElementById(id);
let run = null, selected = null, localAssistant = false, offset = 0, page = null, generation = 0;
const pageSize = 50;
function el(tag, text, cls) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (cls) node.className = cls;
  return node;
}
async function api(path, options = {}) {
  const headers = new Headers(options.headers);
  if ($('key').value) headers.set('X-API-Key', $('key').value);
  const response = await fetch(path, {...options, headers});
  const body = await response.json();
  if (!response.ok) throw Error(typeof body.detail === 'string' ? body.detail : JSON.stringify(body.detail));
  return body;
}
function showError(error) { $('status').textContent = 'Error: ' + error.message; }
function renderMetrics() {
  $('metrics').replaceChildren();
  for (const [label, value] of [['Obligations',run.summary.obligations],['Flagged',run.summary.flagged],['High priority',run.summary.high]]) {
    const box = el('div'); box.append(el('div',label), el('div',value,'metric')); $('metrics').append(box);
  }
}
async function fetchPage() {
  if (!run) return;
  const token = ++generation;
  const filter = $('flagged').checked ? '&flagged=true' : '';
  const result = await api('/api/runs/'+run.id+'/cases?offset='+offset+'&limit='+pageSize+filter);
  if (token !== generation) return;
  page = result;
  renderCases();
}
function renderCases() {
  $('cases').replaceChildren();
  for (const item of page.items) {
    const button = el('button',item.id,'case'+(selected === item.id ? ' active' : ''));
    button.append(el('br'));
    for (const code of item.codes) button.append(el('span',code,'badge '+(item.priority === 'high' ? 'high' : '')));
    if (!item.codes.length) button.append(el('span','Clear','badge'));
    button.onclick = () => detail(item.id).catch(showError);
    $('cases').append(button);
  }
  $('previous').disabled = offset === 0;
  $('next').disabled = offset + pageSize >= page.total;
  $('page').textContent = page.total ? (offset+1)+'–'+Math.min(offset+pageSize,page.total)+' of '+page.total : 'No cases';
}
async function detail(id) {
  selected = id;
  if (page) renderCases();
  const runId = run.id;
  const data = await api('/api/runs/'+runId+'/cases/'+encodeURIComponent(id)+'/evidence');
  if (selected !== id || run?.id !== runId) return;
  const panel = $('detail');
  panel.replaceChildren(el('h3',id),el('p',data.explanation),el('h4','Control guidance'));
  const list = el('ul');
  for (const policy of data.policies) list.append(el('li',policy.code+' · '+policy.policy));
  panel.append(list,el('h4','Evidence'),el('pre',JSON.stringify(data.evidence,null,2)));
  if (localAssistant) {
    const button = el('button','Generate local AI summary'), output = el('p','');
    button.onclick = async () => {
      button.disabled = true;
      try {
        const result = await api('/api/runs/'+runId+'/cases/'+encodeURIComponent(id)+'/summary',{method:'POST'});
        output.textContent = result.summary+' · Policies: '+result.policy_codes.join(', ');
      } catch (error) { showError(error); } finally { button.disabled = false; }
    };
    panel.append(button,output);
  }
  const select = el('select');
  for (const value of ['investigate','confirmed','dismissed']) {
    const option = el('option',value); option.value = value; select.append(option);
  }
  const note = el('textarea'); note.placeholder = 'Reason for decision';
  const save = el('button','Save review');
  save.onclick = async () => {
    save.disabled = true;
    try {
      await api('/api/runs/'+runId+'/reviews',{method:'POST',headers:{'Content-Type':'application/json'},
        body:JSON.stringify({case_id:id,decision:select.value,note:note.value})});
      if (run?.id === runId && selected === id) await detail(id);
      $('status').textContent = 'Review saved.';
    } catch (error) { showError(error); } finally { save.disabled = false; }
  };
  panel.append(el('h4','Review decision'),select,note,save,el('h4','Review history'));
  for (const review of data.reviews) panel.append(el('p',review.created+' · '+review.decision+' · '+review.note));
}
async function load(path, options) {
  $('status').textContent = 'Running controls…';
  const result = await api(path,options);
  run = result; selected = null; page = null; offset = 0;
  $('detail').textContent = 'Select a case to inspect its evidence.';
  renderMetrics(); await fetchPage();
  $('status').textContent = 'Reporting date '+run.as_of+' · Run '+run.id;
}
$('run').onclick = async () => {
  try {
    localAssistant = (await api('/api/capabilities')).local_assistant;
    await load('/api/scenarios/'+$('scenario').value,{method:'POST'});
  } catch (error) { showError(error); }
};
$('flagged').onchange = () => { offset = 0; fetchPage().catch(showError); };
$('previous').onclick = () => { offset = Math.max(0,offset-pageSize); fetchPage().catch(showError); };
$('next').onclick = () => { offset += pageSize; fetchPage().catch(showError); };
$('file').onchange = async () => {
  try {
    const file = $('file').files[0]; if (!file) return;
    localAssistant = (await api('/api/capabilities')).local_assistant;
    await load('/api/runs',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(JSON.parse(await file.text()))});
  } catch (error) { showError(error); } finally { $('file').value = ''; }
};
$('run').click();
