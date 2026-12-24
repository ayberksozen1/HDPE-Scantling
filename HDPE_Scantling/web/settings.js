"use strict";
(()=>{
  const dialog=$('settingsDialog');
  let original=null,level=3,revision=0,waiting=0,confirmed=null;
  const counts=['mesh_nx','mesh_ny','mesh_nz'];
  const material=['fem_E_mpa','fem_nu','fem_qlv_scale','fem_yield_mpa','fem_temp_c','fem_support'];
  const info=[...material,...counts];
  // Short-term stiffness ratio to 23 C, Yan et al. (2025) Eq. 7 (PE100). Mirrors engine.temperature_factor.
  const tempFactor=t=>Number.isFinite(t)?Math.exp(-3.213*(t-23)/153):NaN;
  // Tensile-yield line of Shahin et al. (2020) Table 1. Mirrors engine.yield_factor.
  const yieldFactor=t=>(30.639-.25398*t)/(30.639-.25398*23);
  const conditions=m=>{
    const t=Number(m.fem_temp_c??23),parts=[];
    if(t!==23)parts.push(fmtN(t)+' °C');
    if((m.fem_support??'clamped')==='simple')parts.push('simply supported');
    return parts
  };
  const fmtN=n=>Number.isFinite(n)?String(Number(fmt(n,5))):'—';
  const tangent=940.7557007812945;
  window.showMaterial=a=>{
    const nominal=a.model==='QLV'?'QLV ×'+fmtN(a.fem_qlv_scale):
      'E '+fmtN(a.fem_E_mpa)+' MPa'+(a.model==='both'?' · QLV ×'+fmtN(a.fem_qlv_scale):'');
    contents($('materialSummary'),[nominal+' · ν '+fmtN(a.fem_nu),...conditions(a)].join(' · '));
    contents($('materialFlag'),material.some(k=>a[k]!==initial.defaults[k])?'Edited':'PE100')
  };
  window.showResultMaterial=(calc,solution)=>{
    const target=$('materialResult');target.replaceChildren();if(!calc)return;
    const m=calc.material||initial.defaults;
    const kind=solution?.model||calc.settings.model;
    const t=Number(m.fem_temp_c??23),f=tempFactor(t);
    const e=kind==='QLV'?'QLV initial tangent '+fmt(tangent*m.fem_qlv_scale*f,2)+' MPa':
      'E '+(t===23?fmtN(m.fem_E_mpa):fmt(m.fem_E_mpa*f,1))+' MPa'+(kind==='both'?' · QLV ×'+fmtN(m.fem_qlv_scale):'');
    make(target,'span',e+'  ·  ν '+fmtN(m.fem_nu));
    const edge=(m.fem_support??'clamped')==='simple'?'simply supported edges':'clamped edges';
    make(target,'span',fmtN(t)+' °C'+(t!==23?' (stiffness ×'+fmt(f,3)+')':'')+'  ·  '+edge);
    const ref=m.fem_yield_mpa*yieldFactor(t);
    const stress=solution?.max_von_mises_MPa;
    let ratio=Number.isFinite(stress)?'  ·  σvm / reference '+fmt(stress/ref,3):'';
    const entry=make(target,'span','Yield reference '+(t===23?fmtN(ref):fmt(ref,2))+' MPa'+(t!==23?' at '+fmtN(t)+' °C':'')+ratio);
    entry.title='A comparison marker only. No plastic yielding or approval check is performed.';
    const help=make(target,'button','?','ask');
    help.title='Material defaults and interpretation';help.setAttribute('aria-label',help.title);
    help.onclick=()=>window.openHelp('materials')
  };
  // Reference limits under the key results. The limits come from the rule records of the same
  // calculation (rules.py), so this view cannot drift from the Class Rules tab.
  const SPAN=1.5;   // bar length in units of the limit
  window.showLimitCheck=(calc,solution)=>{
    const target=$('limitCheck');target.replaceChildren();
    const rules=calc?.rules||[],rina=rules.find(r=>r.name==='RINA'),bv=rules.find(r=>r.name==='Bureau Veritas');
    const bend=Math.max(solution?.max_abs_by_MPa,solution?.max_abs_bx_MPa);
    const rows=[];
    if(solution&&Number.isFinite(rina?.limit_mm))
      rows.push(['Deflection','RINA guide · 2.5% of width',solution.w_mid_mm,rina.limit_mm,'mm']);
    if(Number.isFinite(bend)&&Number.isFinite(rina?.allowable_mpa))
      rows.push(['Bending stress','RINA allowable',bend,rina.allowable_mpa,'MPa']);
    if(Number.isFinite(bend)&&Number.isFinite(bv?.allowable_mpa))
      rows.push(['Bending stress','Bureau Veritas allowable',bend,bv.allowable_mpa,'MPa']);
    target.hidden=!rows.length;if(!rows.length)return;
    const head=make(target,'div','','limitHead');make(head,'strong','Reference limits');
    make(head,'span','Comparison only. No acceptance decision.');
    const help=make(head,'button','?','ask');
    help.title='How the reference limits are defined';help.setAttribute('aria-label',help.title);
    help.onclick=()=>window.openHelp('results');
    const m=calc.material||initial.defaults,t=Number(m.fem_temp_c??23),hinged=(m.fem_support??'clamped')==='simple';
    for(const [name,limit,value,bound,unit] of rows){
      const ratio=value/bound,over=ratio>1;
      const row=make(target,'div','','limitRow'+(over?' over':''));
      const label=make(row,'div','','limitLabel');make(label,'b',name);make(label,'span',limit);
      const bar=make(row,'div','','limitBar');
      bar.setAttribute('role','meter');bar.setAttribute('aria-valuemin','0');bar.setAttribute('aria-valuemax',String(SPAN));
      bar.setAttribute('aria-valuenow',String(Math.min(ratio,SPAN)));
      bar.setAttribute('aria-label',name+' relative to the '+limit.split(' · ')[0]);
      make(bar,'i','').style.width=Math.min(ratio/SPAN,1)*100+'%';
      make(bar,'u','').style.left=100/SPAN+'%';
      const text=make(row,'div','','limitValue');
      make(text,'b',compared(ratio,[1]));
      make(text,'span',fmt(value,unit==='mm'?3:2)+' / '+fmt(bound,2)+' '+unit+(over?' · above':''));
    }
    const notes=['Limits use the class reference properties at 23 °C (E 950 MPa, yield 22 MPa). Bending stress is the larger of the two through-thickness bending components.'];
    if(t!==23)notes.push('The panel is solved at '+fmtN(t)+' °C; the limits are not adjusted for temperature.');
    if(hinged)notes.push('The RINA deflection formula assumes fixed edges; this panel is simply supported.');
    make(target,'p',notes.join(' '),'limitNote')
  };
  function draft(){
    const a=values();
    a.level=level;a.mesh_study=$('studyToggle').checked;
    // Keep valid edits when switching to presets or the convergence study.
    // Inactive, unfinished custom grids fall back to the last applied grid.
    if(a.mesh_study||a.level!==7){
      const valid=counts.every(k=>Number.isInteger(a[k])&&$(k).validity.valid)
        &&a.mesh_nx*a.mesh_ny*a.mesh_nz<=9216;
      if(!valid)for(const k of counts)a[k]=original[k]??initial.defaults[k]
    }
    return a
  }
  function preview(){
    const a=draft(),custom=a.level===7&&!a.mesh_study;
    const qlv=a.model==='QLV'||a.model==='both';
    for(const node of dialog.querySelectorAll('[data-grid]')){
      const on=a.mesh_study?node.dataset.grid!=='7':Number(node.dataset.grid)===level;
      node.setAttribute('aria-pressed',String(on))
    }
    show('customCounts',custom);show('meshHint',custom);
    $('fem_E_mpa').disabled=a.model==='QLV';
    $('fem_qlv_scale').disabled=!qlv;
    const f=tempFactor(a.fem_temp_c),heat=Number.isFinite(f)&&a.fem_temp_c!==23?' At '+fmtN(a.fem_temp_c)+' °C the short-term stiffness is ×'+fmt(f,3)+' (Yan et al. 2025).':'';
    const edge=a.fem_support==='simple'?' Simply supported edges give an upper bound for the deflection.':'';
    contents($('materialHint'),(qlv?'QLV initial tangent '+fmt(tangent*a.fem_qlv_scale*(Number.isFinite(f)?f:1),2)+' MPa. The multiplier scales the fitted amplitudes. Shape and relaxation times remain fixed.':'The elastic modulus and Poisson’s ratio enter the solver. Select QLV to adjust its amplitude.')+heat+edge);
    const seq=++revision;confirmed=null;clearTimeout(waiting);
    $('applySettings').disabled=true;notice('settingsError','');
    const card=$('draftMesh');
    card.replaceChildren();make(card,'span','Updating grid…');
    const bad=incompleteNumber(dialog);
    if(bad){card.replaceChildren();notice('settingsError',numberHint(bad));return}
    waiting=setTimeout(async()=>{
      try{
        const result=await api('preview',a);
        if(seq!==revision||!dialog.open)return;
        card.replaceChildren();
        const active=result.meshes.filter(q=>a.mesh_study?[2,3,4].includes(q.level):q.level===a.level);
        for(const m of active){
          const row=make(card,'div','');
          make(row,'strong','M'+m.level+' · '+[m.nx_full,m.ny_full,m.nz].join(' × '));
          make(row,'span',count(m.full_elements)+' elements · '+count(m.nodes_full)+' nodes');
          make(row,'span',[m.dx_mm,m.dy_mm,m.dz_mm].map(v=>fmt(v,2)).join(' × ')+' mm');
          if(m.warning)make(card,'p',m.warning)
        }
        confirmed=a;$('applySettings').disabled=false
      }catch(e){
        if(seq!==revision||!dialog.open)return;
        card.replaceChildren();notice('settingsError',e.message)
      }
    },90)
  }
  function end(save){
    if(save&&!confirmed)return;
    const updated=save?confirmed:original;
    const modified=Object.keys(original).some(k=>updated[k]!==original[k]);
    ++revision;clearTimeout(waiting);dialog.close();fill(updated);original=confirmed=null;
    if(save&&modified)changed()
  }
  window.openSettings=custom=>{
    if(!initial||busy||dialog.open)return;
    original=values();level=custom?7:original.level;
    $('studyToggle').checked=custom?false:original.mesh_study;
    contents($('settingsSubtitle'),$('model').selectedOptions[0].textContent+' · '+original.length_mm+' × '+original.width_mm+' × '+original.thickness_mm+' mm');
    dialog.showModal();dialog.querySelector('.dmain').scrollTop=0;preview();
    if(custom&&window.innerWidth<650)$('mesh_nx').scrollIntoView({block:'center'})
  };
  $('editFEM').onclick=()=>openSettings(false);
  $('cancelSettings').onclick=$('closeSettings').onclick=()=>end(false);
  dialog.oncancel=e=>{e.preventDefault();end(false)};
  dialog.addEventListener('input',preview);
  $('applySettings').onclick=()=>end(true);
  for(const node of dialog.querySelectorAll('[data-grid]'))node.onclick=()=>{
    level=Number(node.dataset.grid);$('studyToggle').checked=false;preview()
  };
  $('resetFEM').onclick=()=>{
    for(const key of info)$(key).value=initial.defaults[key];
    level=initial.defaults.level;$('studyToggle').checked=false;preview()
  };
  $('aboutOpen').onclick=$('credits').onclick=()=>$('aboutDialog').showModal();
  $('closeAbout').onclick=()=>$('aboutDialog').close();
  $('copyCite').onclick=async()=>{
    const text=$('citeText').textContent,button=$('copyCite');
    try{await navigator.clipboard.writeText(text)}
    catch(e){
      // Clipboard access can be refused. Select the text so Ctrl+C still works.
      const range=document.createRange();range.selectNodeContents($('citeText'));
      const picked=getSelection();picked.removeAllRanges();picked.addRange(range);
      button.textContent='Press Ctrl+C';setTimeout(()=>button.textContent='Copy citation',2500);return
    }
    button.textContent='Copied';setTimeout(()=>button.textContent='Copy citation',1800)
  }
})();
