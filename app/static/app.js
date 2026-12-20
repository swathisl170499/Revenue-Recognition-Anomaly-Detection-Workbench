const $ = id => document.getElementById(id);
let run = null, selected = null, localAssistant = false;
function el(tag, text, cls) { const n = document.createElement(tag); if(text !== undefined) n.textContent=text; if(cls)n.className=cls; return n; }
async function api(path, options={}) {
  const r=await fetch(path, options); const body=await r.json();
  if(!r.ok) throw Error(typeof body.detail === 'string' ? body.detail : JSON.stringify(body.detail));
  return body;
}
function showError(e){ $('status').textContent='Error: '+e.message; }
function render(){
  $('metrics').replaceChildren();
  for(const [label,value] of [['Obligations',run.summary.obligations],['Flagged',run.summary.flagged],['High priority',run.summary.high]]){
    const box=el('div');box.append(el('div',label),el('div',value,'metric'));$('metrics').append(box);
  }
  renderCases();
}
function renderCases(){
  $('cases').replaceChildren();
  for(const c of run.cases){
    if($('flagged').checked&&!c.codes.length)continue;
    const b=el('button',c.id,'case'+(selected===c.id?' active':''));
    b.append(el('br'));
    for(const code of c.codes) b.append(el('span',code,'badge '+(c.priority==='high'?'high':'')));
    if(!c.codes.length)b.append(el('span','Clear','badge'));
    b.onclick=()=>detail(c.id).catch(showError); $('cases').append(b);
  }
}
async function detail(id){
  selected=id;renderCases();
  const data=await api('/api/runs/'+run.id+'/cases/'+encodeURIComponent(id)+'/evidence');
  if(selected!==id)return;
  const d=$('detail');d.replaceChildren(el('h3',id),el('p',data.explanation),el('h4','Control guidance'));
  const list=el('ul');for(const p of data.policies)list.append(el('li',p.code+' · '+p.policy));d.append(list);
  d.append(el('h4','Evidence'),el('pre',JSON.stringify(data.evidence,null,2)),el('h4','Review decision'));
  const select=el('select');for(const s of ['investigate','confirmed','dismissed']){const o=el('option',s);o.value=s;select.append(o);}
  const note=el('textarea');note.placeholder='Reason for decision'; const save=el('button','Save review');
  save.onclick=async()=>{try{
    run=await api('/api/runs/'+run.id+'/reviews',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({case_id:id,decision:select.value,note:note.value})});
    await detail(id);$('status').textContent='Review saved.';
  }catch(e){showError(e)}};
  if(localAssistant){
    const summarize=el('button','Generate local AI summary');
    const output=el('p','');
    summarize.onclick=async()=>{try{
      const result=await api('/api/runs/'+run.id+'/cases/'+encodeURIComponent(id)+'/summary',{method:'POST'});
      output.textContent=result.summary+' · Policies: '+result.policy_codes.join(', ');
    }catch(e){showError(e)}};
    d.append(summarize,output);
  }
  d.append(select,note,save,el('h4','Review history'));
  for(const r of run.reviews.filter(r=>r.case_id===id))d.append(el('p',r.created+' · '+r.decision+' · '+r.note));
}
async function load(path, options){
  $('status').textContent='Running controls…';
  run=await api(path,options);selected=null;$('detail').textContent='Select a case to inspect its evidence.';
  render();$('status').textContent='Reporting date '+run.as_of+' · Run '+run.id;
}
$('run').onclick=()=>load('/api/scenarios/'+$('scenario').value,{method:'POST'}).catch(showError);
$('flagged').onchange=()=>{if(run)renderCases()};
$('file').onchange=async()=>{try{const f=$('file').files[0];if(!f)return;
  const body=JSON.stringify(JSON.parse(await f.text()));
  await load('/api/runs',{method:'POST',headers:{'Content-Type':'application/json'},body});
}catch(e){showError(e)}};
api('/api/capabilities').then(c=>{localAssistant=c.local_assistant}).catch(showError);
$('run').click();
