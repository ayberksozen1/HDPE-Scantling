"use strict";
// Cases of the accompanying study: load one, solve it here, and see the result beside the study value.
(()=>{
  const dialog=$('casesDialog');
  let book=null,last=null;
  const near=(x,y)=>Number.isFinite(x)&&Number.isFinite(y)&&Math.abs(x-y)<=1e-9*Math.max(Math.abs(x),Math.abs(y),1e-12);
  const quantities=[['Centre deflection','w_mid_mm','mm',6],['Bending stress along X','max_abs_bx_MPa','MPa',4],
    ['Bending stress along Y','max_abs_by_MPa','MPa',4],['Peak von Mises stress','max_von_mises_MPa','MPa',4]];
  function match(calc,solution){
    if(!book||!calc||!solution)return null;
    const a=calc.inputs,m=calc.material;
    return book.cases.find(c=>{
      const i=c.inputs;
      return near(a.length_mm,i.length_mm)&&near(a.width_mm,i.width_mm)&&near(a.thickness_mm,i.thickness_mm)&&
        near(solution.p_kPa,i.pressure_kpa)&&solution.model===i.model&&solution.mesh===i.level&&
        m.fem_support===i.fem_support&&near(m.fem_temp_c,i.fem_temp_c)&&near(m.fem_E_mpa,i.fem_E_mpa)&&near(m.fem_nu,i.fem_nu)
    })||null
  }
  // Shown under the reference limits whenever the solved panel is one of the study cases.
  window.showCaseCheck=(calc,solution)=>{
    last=[calc,solution];
    const target=$('caseCheck'),found=match(calc,solution);
    target.replaceChildren();target.hidden=!found;
    if(!found)return;
    const rows=quantities.map(([name,key,unit,digits])=>{
      const here=solution[key],study=found.expected[key];
      return {name,unit,digits,here,study,diff:100*(here/study-1)}
    });
    const worst=Math.max(...rows.map(r=>Math.abs(r.diff))),agree=worst<=book.tolerance_pct;
    const head=make(target,'div','','limitHead');
    make(head,'strong','Study case '+found.label);
    make(head,'span',agree?'Reproduced within '+book.tolerance_pct+' %':'Differs from the study value',agree?'agree':'differ');
    const table=make(target,'table',''),top=make(make(table,'thead',''),'tr','');
    for(const name of ['Result','This run','Study','Difference'])make(top,'th',name);
    const body=make(table,'tbody','');
    for(const r of rows){
      const line=make(body,'tr','');
      make(line,'td',r.name+' ('+r.unit+')');make(line,'td',r.here.toFixed(r.digits));make(line,'td',r.study.toFixed(r.digits));
      make(line,'td',(Math.abs(r.diff)<5e-5?'0.0000':(r.diff>0?'+':'−')+Math.abs(r.diff).toFixed(4))+' %')
    }
    make(target,'p','Study values: '+book.source+', '+found.matrix_id+'. Mesh M4, nonlinear elastic, 23 °C.','limitNote')
  };
  function list(){
    contents($('caseIntro'),book.note);
    const body=$('caseRows');body.replaceChildren();
    for(const c of book.cases){
      const i=c.inputs,line=make(body,'tr','');
      make(line,'td',c.label,'left');
      make(line,'td',[i.length_mm,i.width_mm,i.thickness_mm.toFixed(2)].join(' × '));
      make(line,'td',i.pressure_kpa.toFixed(1));
      make(line,'td',c.expected.w_mid_mm.toFixed(3));
      const pick=make(make(line,'td',''),'button','Load');
      pick.setAttribute('aria-label','Load '+c.label);
      pick.onclick=async()=>{
        dialog.close();
        if(await window.openCase?.(i,'Study case '+c.id.replace('_',' ')))
          window.tellUser?.('Study case loaded. Run the FEM analysis to solve it on this computer.')
      }
    }
  }
  $('openCases').onclick=async()=>{
    try{book=book||await api('cases');list();dialog.showModal()}catch(e){error(e.message)}
  };
  $('closeCases').onclick=$('dismissCases').onclick=()=>dialog.close();
  api('cases').then(b=>{book=b;if(last)window.showCaseCheck(...last)}).catch(()=>{});
})();
