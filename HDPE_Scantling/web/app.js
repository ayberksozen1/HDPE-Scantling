"use strict";
const view=new PanelView($('canvas'));
const families={grid:[],disp:['w','u_mag','ux','uy','uz'],stress:['vm','bx','by','s1','s3','sxx','syy','sxx_bottom','syy_bottom','txy'],strain:['r','e1','e3']};
const lastField={grid:'mesh',disp:'w',stress:'vm',strain:'r'};
let fieldPending=false;
let job=null,res=null,model=null,data=null,group='disp',timer=0,epoch=0,serial=0;
function disable(val){
  busy=val;
  for(let id of ['run','reset','setup','recent'])$(id).disabled=val;
  $('run').disabled=val||!inputs;
  for(let b of document.querySelectorAll('#rules button,#isoComparison button'))b.disabled=val;
  show('cancel',!!job&&val);window.refreshDesk?.();
  if(!val&&!data&&inputs){contents($('mode'),'Mesh preview');$('capture').disabled=false}
  if(!val&&data&&inputs?.settings.mesh_study)display()
}
function convergence(list){
  show('convergence',!!list?.length);$('meshrows').replaceChildren();
  for(let s of list||[]){
    let tr=make($('meshrows'),'tr','');
    make(tr,'td',s.load_id.toUpperCase()+' / '+s.model);
    for(let n of [2,3,4])make(tr,'td',fmt(s['w_M'+n],4));
    for(let k of ['w','bx','by'])make(tr,'td',Number.isFinite(s[k+'_delta_pct'])?compared(s[k+'_delta_pct'],[k==='w'?2:5])+'%':'—');
    const ok=s.screen==='WITHIN_TARGET';
    make(tr,'td',ok?'Within target':'Check',ok?'up':'down');
    for(let k of ['vm','r']){
      const change=s[k+'_delta_pct'];
      make(tr,'td',Number.isFinite(change)?fmt(change,2)+'%':'—')
    }
  }
}

const titles={1:'Legacy',2:'Coarse',3:'Medium',4:'Fine',7:'Custom'};
const count=n=>n.toLocaleString('en-US');
function meshPicker(a){
  const solvedStudy=!!(a.mesh_study&&inputs?.settings.mesh_study&&model&&data);
  for(const b of document.querySelectorAll('[data-level]')){
    const chosen=solvedStudy?Number(b.dataset.level)===model.mesh:
      a.mesh_study?b.dataset.level!=='7':Number(b.dataset.level)===a.level;
    b.classList.toggle('on',chosen);b.setAttribute('aria-pressed',String(chosen));
    b.disabled=!!a.mesh_study&&(!solvedStudy||busy)
  }
}
function geometry(c){
  if(!c)return null;
  let m=c.settings.mesh_study?3:c.settings.level;
  return c.meshes.find(q=>q.level===m)
}
function describeMesh(m){
  document.querySelector('.meshstats').hidden=!m;
  for(let k of ['meshquick','meshid','meshbody','quarterbody'])$(k).replaceChildren();
  if(!m)return;
  const list=inputs.meshes,selected=list.find(row=>row.level===m.mesh);
  if(!selected)return;
  const q=selected,sizes=x=>[x.dx_mm,x.dy_mm,x.dz_mm].map(v=>Math.abs(v)<.01?notation(v):fmt(v,2)).join(' × '),
    grid=x=>[x.nx_full,x.ny_full,x.nz].join(' × ');
  contents($('meshid'),titles[q.level]+' · M'+q.level+' · '+q.element_type+' · 20 nodes per element');
  for(const [name,value] of [['Full panel grid',grid(q)],['Elements',count(q.full_elements)],['Unique nodes',count(q.nodes_full)],['Element size (mm)',sizes(q)],['Free DOF · ¼ panel',count(q.free_dof)]]){
    const it=make($('meshquick'),'div','');make(it,'span',name);make(it,'b',value)
  }
  for(const cell of list){
    const label='M'+cell.level+' · '+titles[cell.level], cls=cell===selected?'selected':'';
    let tr=make($('meshbody'),'tr','',cls);
    for(let value of [label,grid(cell),count(cell.full_elements),count(cell.nodes_full),sizes(cell),fmt(cell.element_ratio)])make(tr,'td',value);
    let tq=make($('quarterbody'),'tr','',cls);
    for(let value of [label,...[cell.quarter_elements,cell.nodes_quarter,cell.free_dof,cell.constrained_dof].map(count)])make(tq,'td',value);
  }
  notice('gridwarning',q.warning);
}
function display(){
  $('run').disabled=busy||!inputs||fieldPending;
  window.refreshDesk?.();
  const a=inputs?.inputs,solved=!!data&&!!model,mesh=model||geometry(inputs);
  $('capture').disabled=!mesh||!a||fieldPending||busy&&!solved;
  $('figureSize').disabled=$('capture').disabled;
  let current=solved?group:'grid',key=lastField[current],f=data?.fields[key];
  for(let b of $('families').querySelectorAll('button')){
    b.classList.toggle('on',b.dataset.v===current);b.disabled=!solved&&b.dataset.v!=='grid';
    b.setAttribute('aria-pressed',String(b.dataset.v===current));
  }
  $('field').replaceChildren();show('field',!!f);
  if(f)for(let k of families[current])$('field').add(new Option(data.fields[k].label+' ('+data.fields[k].unit+')',k,false,key===k));
  const section=!!(view.section&&solved&&f);
  $('profile').disabled=!solved||!f;
  $('overlay').disabled=!f;$('amp').disabled=!f||view.plan;
  for(let b of document.querySelectorAll('[data-scale]')){
    b.disabled=$('amp').disabled;b.classList.toggle('on',!b.disabled&&$('amp').value===b.dataset.scale);
    b.setAttribute('aria-pressed',String(b.classList.contains('on')))
  }
  if(section){$('field').hidden=true}
  contents($('viewhint'),section?'Centreline · Y = 0 mm':view.plan?'Scroll to zoom':'Drag to rotate · Scroll to zoom');
  describeMesh(mesh);window.showResultMaterial?.(inputs,model);window.showLimitCheck?.(inputs,solved?model:null);window.showCaseCheck?.(inputs,solved?model:null);
  contents($('mode'),solved?(res.id==='demo'?'Example solution':'Solved case')+'  ·  '+model.model+'  ·  '+pressureText(model.p_kPa):busy?'Solver workspace':'Mesh preview');
  contents($('case'),a?[a.length_mm,a.width_mm,Number(a.thickness_mm.toFixed(5))].join(' × ')+' mm  '+(a.zone==='bottom'?'bottom':'side')+' panel':'Panel response');
  $('metrics').replaceChildren();
  const metrics=solved?[
    ['Centre deflection',model.w_mid_mm,3,'mm'],['Peak von Mises',model.max_von_mises_MPa,3,'MPa'],
    ['Peak effective strain',model.final_max_r_pct,3,'%'],['Nominal load',model.force_N/1000,3,'kN']
  ]:[];
  for(const [name,v,n,u] of metrics){
    const it=make($('metrics'),'div','');make(it,'span',name);make(it,'b',fmt(v,n));make(it,'small',u);
  }
  show('metrics',solved);
  const note=section?'Centreline through the midplane. The dashed line marks the undeformed position. Labels show physical values in mm.':f?f.note+' Probe values use the nearest sample.'+(f.grid==='gauss'?' Grey margins lie outside the sampled grid.':''):solved?'Undeformed mesh. Full panel shown by symmetry.':'Preview of the undeformed grid. Run the analysis to inspect result fields.';
  let refinement='';
  if(solved&&!section&&(key==='vm'||key==='r')){
    const study=res.mesh?.find(s=>s.load_id===model.load_id&&s.model===model.model);
    const change=study?.[key+'_delta_pct'];
    const label=key==='vm'?'Peak von Mises stress':'Peak effective strain';
    refinement=Number.isFinite(change)
      ?' '+label+' changes by '+fmt(change,2)+'% between M3 and M4 (relative to M4). The mesh targets cover deflection and bending only.'
      :' '+label+' needs a separate mesh sensitivity check.';
  }
  contents($('fieldnote'),note+refinement+(model?.mesh_warning?' '+model.mesh_warning:''));
  view.scale=$('amp').value;view.overlay=$('overlay').checked;
  view.update(a,mesh,data,section?'w':key);
  contents($('scaleinfo'),!f?'Undeformed grid':view.plan?'Plan · original geometry':view.mult===0?'Undeformed shape':(view.scale==='auto'?'Auto ×'+notation(view.mult):view.mult===1?'True size ×1':'Scale ×'+notation(view.mult))+' · values unchanged');
  if(inputs?.settings.mesh_study)meshPicker(inputs.settings);
}
// A saved map can be missing, corrupted or left over from a different case.
// Only publish the new selection after checking its geometry and summaries.
function validateFields(row,maps){
  const q=inputs.meshes.find(m=>m.level===row.mesh);
  const a=inputs.inputs,load=inputs.loads.find(l=>l.id===row.load_id);
  const near=(x,y)=>Number.isFinite(x)&&Number.isFinite(y)&&Math.abs(x-y)<=1e-8*Math.max(1e-9,Math.abs(x),Math.abs(y));
  if(!q||!load||row.id!==row.load_id+'_'+row.model+'_M'+row.mesh||
     !(inputs.settings.mesh_study?[2,3,4]:[inputs.settings.level]).includes(row.mesh)||
     !(inputs.settings.model==='both'?['NL','QLV']:[inputs.settings.model]).includes(row.model)||
     !near(row.p_kPa,load.pressure_kpa)||!near(row.t_mm,a.thickness_mm)||
     !near(row.length_mm,a.length_mm)||!near(row.spacing_mm,a.width_mm)||
     ['nx','ny','nz'].some(k=>row[k]!==q[k])||
     Object.keys(inputs.material).some(k=>{const saved=row[k]??initial.defaults[k],now=inputs.material[k];
       return typeof now==='string'?saved!==now:!near(saved,now)})){
    throw Error('Saved solution differs from the active panel, load, mesh or material. Run FEM again.')
  }
  const bad='Saved field data are incomplete or inconsistent. Run FEM again.';
  for(const name of ['nodes','gauss']){
    const coords=maps?.grids?.[name];
    for(const axis of ['x','y']){
      const n=q['n'+axis],pos=coords?.[axis],span=axis==='x'?a.length_mm:a.width_mm;
      const nodes=name==='nodes';
      if(!Array.isArray(pos)||pos.length!==(nodes?2*n+1:4*n))throw Error(bad);
      for(let i=0;i<pos.length;i++){
        const step=nodes?i:Math.floor(i/2)+.5+(i%2?1:-1)/(2*Math.sqrt(3));
        if(!Number.isFinite(pos[i])||Math.abs(pos[i]-span*(step/n-1)/2)>span*1e-8)throw Error(bad)
      }
    }
  }
  for(const [family,grid,unit] of [['disp','nodes','mm'],['stress','gauss','MPa'],['strain','gauss','%']]){
    const coords=maps.grids[grid];
    for(const key of families[family]){
      const f=maps.fields?.[key];
      if(f?.grid!==grid||f.unit!==unit||!Array.isArray(f.values)||f.values.length!==coords.y.length)throw Error(bad);
      let lo=Infinity,hi=-Infinity;
      for(const line of f.values){
        if(!Array.isArray(line)||line.length!==coords.x.length||!line.every(Number.isFinite))throw Error(bad);
        lo=Math.min(lo,...line);hi=Math.max(hi,...line)
      }
      if(!near(f.min,lo)||!near(f.max,hi))throw Error(bad)
    }
  }
  if(!near(maps.fields.w.values[q.ny][q.nx],row.w_mid_mm)||
     !near(maps.fields.vm.max,row.max_von_mises_MPa)||!near(maps.fields.r.max,row.final_max_r_pct))throw Error(bad)
}
async function setCase(id){
  const s=++serial;
  fieldPending=true;data=null;model=null;error('');display();
  const r=res?.sets.find(row=>row.id===id);
  try{
    if(!r)throw Error('Choose an available solution.');
    const loaded=await api(res.id+'/'+id+'/fields');
    if(s!==serial)return;
    validateFields(r,loaded);
    fieldPending=false;data=loaded;model=r;display()
  }catch(e){
    if(s!==serial)return;
    fieldPending=false;data=null;model=null;display();error(e.message)
  }
}
function clearSolution(){
  serial++;fieldPending=false;res=null;model=null;data=null;if(view.section)camera('iso');
  show('dataset',false);convergence([]);
}
function updateUnit(){
  configure();
  if(!inputs){changed();return}
  inputs.inputs.pressure_unit=activeUnit();
  if(res)for(const [i,row] of res.sets.entries()){
    $('dataset').options[i].text=row.load_label+' · '+pressureText(row.p_kPa)+' · '+row.model+' · M'+row.mesh
  }
  ruleTable(inputs);display()
}
function changed(event){
  if(event?.target?.id==='pressure_unit'){updateUnit();return}
  const e=++epoch;
  clearTimeout(timer);

  $('recent').value='';clearSolution();error('');inputs=null;configure();
  $('run').disabled=true;ruleTable(null);display();
  // Capture before debouncing. Modal controls are live DOM edits until Apply.
  const bad=incompleteNumber($('setup'));
  if(bad){error(numberHint(bad));return}
  const snapshot=values();
  timer=setTimeout(async()=>{
    try{
      let preview=await api('preview',snapshot);
      if(e!==epoch)return;
      inputs=preview;ruleTable(preview);display();disable(busy);
    }catch(err){if(e===epoch){error(err.message);$('run').disabled=true}}
  },140)
}
function recent(id){
  let list=$('recent');list.replaceChildren();
  list.add(new Option('New analysis',''));
  if(initial.has_demo)list.add(new Option('Example panel','demo'));
  for(let s of initial.recent)list.add(new Option(s.slice(0,4)+'-'+s.slice(4,6)+'-'+s.slice(6,8)+'  ·  '+s.slice(9,11)+':'+s.slice(11,13)+':'+s.slice(13,15),s));
  if(id&&![...list.options].some(o=>o.value===id))list.add(new Option('Linked project result',id));
  list.value=id
}
async function reopen(id,requested=''){
  if(!id){fill(initial.defaults);changed();return}
  const e=++epoch;clearTimeout(timer);clearSolution();error('');
  disable(true);display();
  try{
    const [raw,summary]=await Promise.all([api(id+'/input'),api(id+'/result')]);
    if(e!==epoch)return;
    const merged={...initial.defaults,...raw};
    const updated=await api('preview',merged);
    if(e!==epoch)return;
    if(!Array.isArray(summary?.sets)||!summary.sets.length||summary.sets.some(row=>!row?.id))throw Error('No complete solutions in this run.');
    res=summary;res.id=id;fill(merged);inputs=updated;

    ruleTable(inputs);convergence(res.mesh);
    $('dataset').replaceChildren();
    for(let row of res.sets)$('dataset').add(new Option(row.load_label+' · '+pressureText(row.p_kPa)+' · '+row.model+' · M'+row.mesh,row.id));
    let target=res.sets.find(z=>z.id===requested)||res.sets.find(z=>z.mesh===3)||res.sets[0];$('dataset').value=target.id;
    show('dataset',true);
    await setCase(target.id)
  }catch(err){
    if(e===epoch){
      clearSolution();recent('');display();error(err.message)
    }
  }finally{if(e===epoch)disable(false)}
}
async function track(id){
  job=id;disable(true);
  try{
    while(job===id){
      const obj=await api(id+'/status');
      if(obj.status==='done'){
        job=null;notice('progress','');show('cancel',false);
        initial=await api('start');recent(id);
        await reopen(id,carried?.view?.dataset);return
      }
      if(obj.status!=='running')throw Error(obj.message);
      notice('progress',obj.message+' · '+obj.completed+' / '+obj.total+' complete');
      await new Promise(resolve=>setTimeout(resolve,750))
    }
  }catch(err){error(err.message);notice('progress','')}
  finally{job=null;disable(false)}
}
$('run').onclick=async()=>{
  if(!inputs||busy||fieldPending)return;
  window.restoreResults?.();window.switchWorkspace?.('fem');error('');disable(true);clearSolution();display();$('recent').value='';
  notice('progress','Starting the solver…');
  try{const task=await api('solve',values());await track(task.id)}
  catch(e){notice('progress','');error(e.message);disable(false)}
};
$('cancel').onclick=async()=>{
  $('cancel').disabled=true;
  try{await api('cancel',{id:job})}catch(e){error(e.message)}
  finally{$('cancel').disabled=false}
};
$('setup').addEventListener('input',changed);
$('recent').onchange=async()=>{
  const desired=$('recent').value;
  $('recent').value=res?.id||'';
  if(!await window.mayReplace())return;
  window.restoreResults?.();await window.openRun(desired)
};
$('reset').onclick=async()=>{if(await window.mayReplace()){window.restoreResults?.();reopen('')}};
$('dataset').onchange=()=>setCase($('dataset').value);
$('field').onchange=()=>{lastField[group]=$('field').value;display()};
$('overlay').onchange=$('amp').onchange=display;

for(let b of document.querySelectorAll('[data-level]'))b.onclick=()=>{
  const number=Number(b.dataset.level);
  if(number===7){window.openSettings(true);return}
  if(inputs?.settings.mesh_study&&data&&res){
    let target=res.sets.find(row=>row.mesh===number&&row.model===model.model&&row.load_id===model.load_id);
    if(target){$('dataset').value=target.id;setCase(target.id)}
    return;
  }
  if(Number($('level').value)===number)return;
  $('level').value=number;changed()
};
function camera(mode){
  for(let node of document.querySelectorAll('[data-camera]'))node.classList.toggle('on',node.dataset.camera===mode);
  view.section=mode==='profile';view.reset(mode==='plan')
}
for(let b of $('families').querySelectorAll('button'))b.onclick=()=>{
  if(data)group=b.dataset.v;
  if(group!=='disp'&&view.section)camera('iso');
  if(group==='grid')$('meshd').open=true;
  display()
};
for(let b of document.querySelectorAll('[data-scale]'))b.onclick=()=>{$('amp').value=b.dataset.scale;display()};
for(let b of document.querySelectorAll('[data-camera]'))b.onclick=()=>{
  if(b.dataset.camera==='profile'){group='disp';lastField.disp='w'}
  camera(b.dataset.camera);display()
};
$('resetView').onclick=()=>{view.reset(view.plan);display()};
// Print-size figure of the current view: the map, its scale and labels only. Title, caption and
// the research notice belong in the article, so they are left out of the image.
$('figureSize').onchange=async()=>{
  const menu=$('figureSize'),mm=Number(menu.value);menu.value='';
  if(!mm||!inputs||!view.result)return;
  const field=view.field;
  menu.disabled=true;
  try{
    await new Promise(next=>setTimeout(next,30));      // let the menu close before the render
    await saveFigure(view.figure(mm,600,view.section?.8:.62),
      'HDPE_Scantling_'+(model?.id||'preview')+'_'+(field?lastField[group]:'mesh')+(view.section?'_section':view.plan?'_plan':'')+'_'+mm+'mm_600dpi',600)
  }finally{menu.disabled=$('capture').disabled}
};
$('capture').onclick=()=>{
  if(!inputs||!view.result||!view.canvas.clientWidth)return;
  const field=view.field;
  saveImage($('canvas'),$('case').textContent,$('mode').textContent+'  ·  '+$('meshid').textContent,
  (field?field.label+' ('+field.unit+')':'Mesh')+'  ·  '+$('scaleinfo').textContent,
  'HDPE_Scantling_'+(model?.id||'preview')+'_'+(field?lastField[group]:'mesh')+(view.section?'_section':''))
};
