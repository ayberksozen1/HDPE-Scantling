"use strict";
// Verification: the record shipped with this release and an optional recomputation on this computer.
// Every number on this page comes from a record written by verification.py. Nothing is typed in here.
(()=>{
  const dialog=$('verifyDialog');
  let state=null,shown='stored',polling=0;
  const raised=n=>String(n).replace(/[-0-9]/g,c=>'⁻⁰¹²³⁴⁵⁶⁷⁸⁹'['-0123456789'.indexOf(c)]);
  const sci=v=>{
    if(v===0)return '0';
    const e=Math.floor(Math.log10(Math.abs(v)));
    if(e>=-3&&e<5)return Number(v.toPrecision(4)).toString();
    return (v/10**e).toFixed(1)+' × 10'+raised(e)
  };
  const p4=v=>Number.isFinite(v)?v.toPrecision(4):'—';
  const signed=v=>Number.isFinite(v)?(v>0?'+':v<0?'−':'')+Math.abs(v).toFixed(2)+' %':'—';
  const verdict=r=>r.passed===null?'':r.passed?'Within':'Outside';
  const reference=name=>[name,r=>p4(r.reference),'num'],solver=[ 'This solver',r=>p4(r.value),'num'];
  const judged=[['Criterion',r=>r.criterion,'num'],['Result',verdict,'verdict']];
  const layout={
    numerical:[['Check',r=>r.case],['Compared with',r=>r.source],['Measure',r=>r.quantity],['Value',r=>sci(r.value)+' '+r.unit,'num'],...judged],
    plates:[['Case',r=>r.case],reference('Plate theory (mm)'),['This solver (mm)',r=>p4(r.value),'num'],['Difference',r=>signed(r.difference_pct),'num'],...judged],
    levy:[['Load',r=>r.case],reference('Levy and Greenman (w/h)'),['This solver (w/h)',r=>p4(r.value),'num'],['Difference',r=>signed(r.difference_pct),'num'],...judged],
    external:[['Case',r=>r.case],['CalculiX (mm)',r=>r.reference.toFixed(6),'num'],['This solver (mm)',r=>r.value.toFixed(6),'num'],['Difference (mm)',r=>sci(r.difference_abs),'num'],...judged],
    abaqus:[['Case',r=>r.case],reference('Abaqus (mm)'),['This solver (mm)',r=>p4(r.value),'num'],['Difference',r=>signed(r.difference_pct),'num'],...judged],
    nastran:[['Case',r=>r.case],reference('Nastran (mm)'),['This solver (mm)',r=>p4(r.value),'num'],['Difference',r=>signed(r.difference_pct),'num'],...judged],
    coupon:[['Strain history',r=>r.case],['Measure',r=>r.quantity],['Error (MPa)',r=>r.value.toFixed(3),'num'],['Mean abs. error',r=>r.difference_pct.toFixed(1)+' %','num']],
    temperature:[['Tensile tests',r=>r.case],['Ratio',r=>r.quantity],['Measured',r=>r.reference.toFixed(3),'num'],['Model',r=>r.value.toFixed(3),'num'],['Difference',r=>signed(r.difference_pct),'num']]
  };
  const svg=(parent,tag,attrs,text)=>{
    const node=document.createElementNS('http://www.w3.org/2000/svg',tag);
    for(const [k,v] of Object.entries(attrs||{}))node.setAttribute(k,v);
    if(text!==undefined)node.textContent=text;
    parent.append(node);return node
  };
  // Load against centre deflection for the clamped plate: published points, this solver, and the
  // small-deflection line 12(1 − ν²)αP with α = 0.00220 and ν = 0.316 to show where it stops holding.
  function levyChart(target,rows){
    const W=560,H=250,L=50,R=16,T=14,B=38,xmax=300,ymax=2.2;
    const x=v=>L+(W-L-R)*v/xmax,y=v=>H-B-(H-T-B)*v/ymax;
    const fig=make(target,'figure','','levyFigure');
    const plot=svg(fig,'svg',{viewBox:`0 0 ${W} ${H}`,role:'img','aria-label':'Centre deflection over thickness against the load parameter P: published values, this solver and linear theory'});
    for(const v of [0,.5,1,1.5,2]){
      svg(plot,'line',{x1:L,x2:W-R,y1:y(v),y2:y(v),class:v?'grid':'axis'});
      svg(plot,'text',{x:L-7,y:y(v)+4,'text-anchor':'end',class:'tick'},v.toFixed(1))
    }
    for(const v of [0,100,200,300]){
      svg(plot,'line',{x1:x(v),x2:x(v),y1:H-B,y2:H-B+4,class:'axis'});
      svg(plot,'text',{x:x(v),y:H-B+17,'text-anchor':'middle',class:'tick'},String(v))
    }
    svg(plot,'line',{x1:L,x2:L,y1:T,y2:H-B,class:'axis'});
    svg(plot,'text',{x:(L+W-R)/2,y:H-5,'text-anchor':'middle',class:'label'},'Load parameter P = p a⁴ / (E h⁴)');
    svg(plot,'text',{x:13,y:(T+H-B)/2,'text-anchor':'middle',class:'label',transform:`rotate(-90 13 ${(T+H-B)/2})`},'Centre deflection / thickness');
    const slope=12*(1-.316**2)*.0022,end=ymax/slope;
    svg(plot,'line',{x1:x(0),y1:y(0),x2:x(end),y2:y(ymax),class:'linear'});
    svg(plot,'text',{x:x(end)+7,y:y(ymax)+12,class:'note'},'Linear theory');
    const points=rows.map(r=>[r.load,r.reference,r.value]);
    svg(plot,'polyline',{points:[[0,0],...points].map(q=>x(q[0])+','+y(q[1])).join(' '),class:'published'});
    for(const q of points)svg(plot,'circle',{cx:x(q[0]),cy:y(q[2]),r:4,class:'solver'});
    const last=points[points.length-1];
    svg(plot,'line',{x1:W-R-196,x2:W-R-176,y1:H-B-34,y2:H-B-34,class:'published'});
    svg(plot,'text',{x:W-R-170,y:H-B-30,class:'note'},'Levy and Greenman (1942)');
    svg(plot,'circle',{cx:W-R-186,cy:H-B-16,r:4,class:'solver'});
    svg(plot,'text',{x:W-R-170,y:H-B-12,class:'note'},'This solver, mesh M4')
  }
  function section(target,group,stored){
    const box=make(target,'section','','vgroup'),head=make(box,'div','','vhead');
    make(head,'h3',group.title);
    if(group.kind==='criterion'){
      const met=group.rows.filter(r=>r.passed).length,all=met===group.rows.length;
      make(head,'span',met+' of '+group.rows.length+' within criterion','vcount'+(all?'':' fail'))
    }else make(head,'span','Descriptive · no criterion','vcount plain');
    if(stored)make(head,'span','Stored','vtag');
    make(box,'p',group.note,'vnote');
    const body=make(box,'div','','vbody');
    if(group.id==='levy'&&group.rows.length>1)levyChart(body,group.rows);
    const wrap=make(body,'div','','vtable'),table=make(wrap,'table',''),columns=layout[group.id];
    const top=make(make(table,'thead',''),'tr','');
    for(const [name,,kind] of columns)make(top,'th',name,kind==='num'||kind==='verdict'?'':'left');
    const rows=make(table,'tbody','');
    for(const row of group.rows){
      const line=make(rows,'tr','');
      for(const [,read,kind] of columns){
        const cell=make(line,'td',read(row),kind==='num'?'':kind==='verdict'?(row.passed?'within':'outside'):'left');
        if(kind==='verdict')cell.title=row.source
      }
    }
    const sources=[...new Set(group.rows.map(r=>r.source))];
    if(group.id!=='numerical')make(box,'p','Source: '+sources.join(' · '),'vsource');
  }
  function render(){
    if(!state)return;
    const local=state.local,record=shown==='local'&&local?local:state.stored;
    if(record===state.stored)shown='stored';
    for(const b of $('verifySource').querySelectorAll('button')){
      b.setAttribute('aria-pressed',String(b.dataset.record===shown));
      if(b.dataset.record==='local')b.disabled=!local
    }
    const groups=[...record.groups,...state.stored.external.groups];
    const rows=groups.filter(g=>g.kind==='criterion').flatMap(g=>g.rows),met=rows.filter(r=>r.passed).length;
    const summary=$('verifySummary');summary.replaceChildren();
    summary.className=met===rows.length?'':'fail';
    make(summary,'strong',met+' of '+rows.length+' criteria met');
    const e=record.environment,when=new Date(record.computed_utc);
    make(summary,'span',(shown==='local'?'Recomputed on this computer':'Computed for this release')+' · '+
      when.toLocaleDateString('en-GB',{day:'numeric',month:'short',year:'numeric'})+' · '+(record.mode==='quick'?'quick set':'full set')+
      ' · '+record.seconds.toFixed(0)+' s · Python '+e.python+', NumPy '+e.numpy+', SciPy '+e.scipy+' · '+e.system+' '+e.machine);
    make(summary,'p',record.scope+' An independent pressure test of a welded panel is still needed.');
    const body=$('verifyBody');body.replaceChildren();
    for(const group of record.groups)section(body,group,false);
    for(const group of state.stored.external.groups)section(body,group,shown==='local');
    progress()
  }
  function progress(){
    const status=state?.status,running=status?.status==='running';
    show('verifyCancel',running);
    $('verifyRun').disabled=running;$('verifyMode').disabled=running;
    const failed=status&&['failed','cancelled'].includes(status.status);
    notice('verifyProgress',running?status.message+' · '+status.completed+' / '+status.total:failed?status.message:'');
    $('verifyProgress').classList.toggle('fail',!!failed);
    for(const option of $('verifyMode').options)
      option.text=(option.value==='quick'?'Quick set':'Full set')+' · '+state.steps[option.value]+' solves'
  }
  async function refresh(){
    try{
      const before=state?.status?.status;
      state=await api('verification');
      if(before==='running'&&state.status?.status==='done'&&state.local){shown='local';render()}
      else if(!$('verifyBody').childElementCount||before!==state.status?.status)render();
      else progress()
    }catch(e){notice('verifyProgress',e.message);$('verifyProgress').classList.add('fail')}
    clearTimeout(polling);
    if(state?.status?.status==='running'&&dialog.open)polling=setTimeout(refresh,900)
  }
  $('verifyOpen').onclick=async()=>{$('verifyBody').replaceChildren();dialog.showModal();dialog.querySelector('.dmain').scrollTop=0;await refresh()};
  $('closeVerify').onclick=()=>dialog.close();
  dialog.addEventListener('close',()=>clearTimeout(polling));
  for(const b of $('verifySource').querySelectorAll('button'))b.onclick=()=>{shown=b.dataset.record;render()};
  $('verifyRun').onclick=async()=>{
    $('verifyRun').disabled=true;
    try{state=await api('verification/run',{quick:$('verifyMode').value==='quick'});progress();polling=setTimeout(refresh,900)}
    catch(e){notice('verifyProgress',e.message);$('verifyProgress').classList.add('fail');$('verifyRun').disabled=false}
  };
  $('verifyCancel').onclick=async()=>{
    try{state=await api('verification/cancel',{confirm:true});progress()}catch(e){notice('verifyProgress',e.message)}
  };
  $('verifyCsv').onclick=()=>{
    if(!state)return;
    const record=shown==='local'&&state.local?state.local:state.stored;
    const quote=v=>v===null||v===undefined?'':/[",\n]/.test(String(v))?'"'+String(v).replace(/"/g,'""')+'"':String(v);
    const lines=[['record','group','case','quantity','reference','value','unit','difference_pct','criterion','within','source'].join(',')];
    for(const [label,groups] of [[shown==='local'?'this computer':'release',record.groups],['stored',state.stored.external.groups]])
      for(const g of groups)for(const r of g.rows)
        lines.push([label,g.title,r.case,r.quantity,r.reference,r.value,r.unit,r.difference_pct,r.criterion,r.passed,r.source].map(quote).join(','));
    const link=document.createElement('a'),address=URL.createObjectURL(new Blob(['\ufeff'+lines.join('\n')+'\n'],{type:'text/csv'}));
    link.href=address;link.download='HDPE_Scantling_verification.csv';link.click();setTimeout(()=>URL.revokeObjectURL(address),30000)
  }
})();
