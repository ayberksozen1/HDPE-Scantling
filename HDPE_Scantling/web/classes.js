"use strict";
// One scalar per class method. No FEM strain or displacement field is inferred here.
(()=>{
let mode='thickness_mm',planView=false;
// The third pressure can be ISO, whereas the third thickness method is IRS.
// Keep the two choices separate so changing quantities cannot change their meaning.
let loadChoice='',ruleChoice=0;
const canvas=$('plate');
const measures={
  thickness_mm:['Required thickness','mm'],
  pressure_kpa:['Pressure','kPa'],
  margin_mm:['Thickness margin','mm']
};
const figureValue=v=>mode==='thickness_mm'?thicknessText(v):mode==='pressure_kpa'?fmt(v,pressureDigits(activeUnit())):fmt(v);
function selected(){
  const rows=plotRows(),r=rows[Number($('method').value)];
  const vals=rows.map(k=>k[mode]).filter(Number.isFinite);
  const bipolar=mode==='margin_mm';
  const base=Math.max(1e-10,...vals.map(Math.abs),mode==='thickness_mm'?inputs.inputs.thickness_mm:0);
  const hi=base*1.12,lo=bipolar?-hi:0;
  const fraction=x=>clamp((x-lo)/(hi-lo),0,1);
  const rgb=x=>maps[+bipolar][Math.round(511*fraction(x))];
  const color=x=>'rgb('+rgb(x)+')';
  return {r,hi,lo,color,rgb,fraction,value:r[mode],name:measures[mode][0],unit:mode==='pressure_kpa'?unitName():measures[mode][1]}
}
function draw(){
  const ctx=canvas.getContext('2d'),d=Math.min(2,window.devicePixelRatio||1);
  const w=canvas.clientWidth,h=canvas.clientHeight;if(!w||!h)return;
  canvas.width=Math.round(w*d);canvas.height=Math.round(h*d);
  ctx.scale(d,d);ctx.fillStyle='#f8f8f8';ctx.fillRect(0,0,w,h);
  if(!inputs)return;
  const {r,hi,lo,value,unit,color,rgb}=selected(),a=inputs.inputs;
  const text=(s,x,y,align='center',size=12,bold=false,fill='#232323')=>{
    ctx.font=(bold?'600 ':'')+size+'px "Segoe UI", Arial, sans-serif';ctx.textAlign=align;ctx.textBaseline='middle';ctx.fillStyle=fill;ctx.fillText(s,x,y)
  };
  const path=(points,fill=null,stroke='#222',width=1)=>{
    ctx.beginPath();points.forEach(([x,y],i)=>i?ctx.lineTo(x,y):ctx.moveTo(x,y));
    if(fill){ctx.closePath();ctx.fillStyle=fill;ctx.fill()}
    ctx.strokeStyle=stroke;ctx.lineWidth=width;ctx.stroke()
  };
  const L=a.length_mm,B=a.width_mm,t=a.thickness_mm;
  const theta=planView?0:.45,cos=Math.cos(theta),sin=Math.sin(theta),drop=planView?1:.64;
  const size=Math.min((w-86)/(L*cos+B*sin),(h-145)/((L*sin+B*cos)*drop+(planView?0:t*.77)));
  const thick=planView?0:t*size*.77;
  const pt=(x,y)=>[w*.5+size*(x*cos+y*sin),h*.488+size*drop*(x*sin-y*cos)-thick/2];
  const A=pt(-L/2,-B/2),C=pt(L/2,B/2),D=pt(-L/2,B/2),E=pt(L/2,-B/2);
  const lower=([x,y])=>[x,y+thick],dark=k=>'rgb('+rgb(value).map(u=>Math.floor(u*k))+')';
  if(!planView){
    path([A,E,lower(E),lower(A)],dark(.69));
    path([E,C,lower(C),lower(E)],dark(.5))
  }
  path([A,E,C,D],color(value),'#272727',1.15);
  function dimension(p,q,label,sign){
    let angle=Math.atan2(q[1]-p[1],q[0]-p[0]),len=Math.hypot(q[0]-p[0],q[1]-p[1]);
    if(len<50)return;
    ctx.save();ctx.translate(...p);ctx.rotate(angle);
    const y=sign*15;
    for(const x of [0,len]){
      path([[x,0],[x,y+sign*5]],null,'#909090',.8);
      path([[x-3,y+3],[x+3,y-3]],null,'#4d4d4d',1)
    }
    path([[0,y],[len,y]],null,'#666',.8);
    text(label,len/2,y+sign*11,'center',11);
    ctx.restore()
  }
  dimension(lower(A),lower(E),notation(L)+' mm',1);
  dimension(E,C,notation(B)+' mm',1);
  const k=rgb(value),darkText=.299*k[0]+.587*k[1]+.114*k[2]>137;
  if(Math.min(L,B)*size*drop>50){
    text(r.name,w/2,h*.488-thick*.5-11,'center',12,true,darkText?'#161616':'white');
    text(figureValue(value)+' '+unit,w/2,h*.488-thick*.5+10,'center',w>385?19:15,true,darkText?'#161616':'white')
  }
  const left=34,right=w-34,gy=h-34;
  const gradient=ctx.createLinearGradient(left,0,right,0);
  for(let n=0;n<=40;n++)gradient.addColorStop(n/40,color(lo+(hi-lo)*n/40));
  ctx.fillStyle=gradient;ctx.fillRect(left,gy,right-left,8);
  text(notation(lo),left,gy+20,'left',11);
  text(notation(hi)+' '+unit,right,gy+20,'right',11);
  text(notation((lo+hi)/2),w/2,gy+20,'center',11);
  let u=left+(right-left)*(value-lo)/(hi-lo);
  path([[u,gy-2],[u-4,gy-8],[u+4,gy-8]],'#242424');
  text('t = '+thicknessText(t)+' mm',w-19,28,'right',12,true)
}
function plotRows(){
  if(mode==='pressure_kpa'){
    return inputs.loads.map(q=>({name:q.label,pressure_kpa:fromKpa(q.pressure_kpa),note:'Applied uniform reference pressure',governing:'pressure'}))
  }
  return inputs.rules
}
function updatePlot(){
  if(!inputs)return;
  const selection=mode==='pressure_kpa'?Math.max(0,inputs.loads.findIndex(x=>x.id===loadChoice)):ruleChoice;
  $('method').replaceChildren();
  for(let [i,row] of plotRows().entries()){
    const item=new Option(row.name,String(i),false,i===selection);
    item.disabled=row[mode]==null;$('method').add(item)
  }
  if(!$('method').selectedOptions.length)$('method').value='0';
  if($('method').selectedOptions[0].disabled)$('method').value='0';
  if(mode==='pressure_kpa')loadChoice=inputs.loads[+$('method').value].id;
  else ruleChoice=+$('method').value;
  const {name,unit,r,value,color,fraction}=selected(),t=inputs.inputs.thickness_mm;
  for(let b of document.querySelectorAll('[data-kind]')){
    b.classList.toggle('on',b.dataset.kind===mode);
    b.setAttribute('aria-pressed',String(b.dataset.kind===mode))
  }
  contents($('chartUnits'),name+' ('+unit+')');
  $('chart').replaceChildren();
  for(let [i,row] of plotRows().entries()){
    const n=row[mode],active=+$('method').value===i;
    const b=make($('chart'),'button','',active?'bar active':'bar');
    b.disabled=n==null;b.setAttribute('aria-pressed',String(active));b.title=row.note;
    let h=make(b,'div','');make(h,'span',row.name);make(h,'b',(n>0&&mode==='margin_mm'?'+':'')+figureValue(n));
    const track=make(b,'div','','bartrack');
    if(n!=null){
      let mark=make(track,'div','','baramount');mark.style.left=100*Math.min(fraction(0),fraction(n))+'%';
      mark.style.width=100*Math.abs(fraction(0)-fraction(n))+'%';mark.style.background=color(n);
      if(mode!=='pressure_kpa'){
        let x=make(track,'div','','threshold');x.style.left=100*fraction(mode==='margin_mm'?0:t)+'%'
      }
    }
    b.onclick=()=>{$('method').value=String(i);chooseMethod()}
  }
  contents($('annotation'),mode==='thickness_mm'?'Vertical mark = entered thickness ('+thicknessText(t)+' mm).':mode==='pressure_kpa'?'IRS uses a tabulated factor. It does not supply a pressure.':'Δt = entered − required. The centre mark represents zero.');
  contents($('caption'),r.name+'  ·  '+name+'  '+figureValue(value)+' '+unit+'  ·  '+(mode==='pressure_kpa'?'Uniform load':'One value over the panel'));
  draw()
}
function render(){
  const {inputs:a,rules,details:d}=inputs,R=rules[0];
  contents($('class_case'),[a.length_mm,a.width_mm,Number(a.thickness_mm.toFixed(5))].join(' × ')+' mm '+a.zone+' panel');
  contents($('class_mode'),'Class Rules · '+(inputs.loads.length>1?'Separate rule pressures':inputs.loads[0].label+' pressure'));
  const kpis=inputs.loads.map(x=>[x.label+' load',x.pressure_kpa,unitName()]);
  if(kpis.length===1)kpis.push(['Entered thickness',a.thickness_mm,'mm']);
  kpis.push(['RINA deflection',R.deflection_mm,'mm']);
  if(kpis.length<4)kpis.push(['Deflection limit',R.limit_mm,'mm']);
  $('class_metrics').replaceChildren();
  for(const [key,v,unit] of kpis){
    let it=make($('class_metrics'),'div','');make(it,'span',key);const text=unit===unitName()?pFmt(v):key==='Entered thickness'?thicknessText(v):key==='RINA deflection'?compared(v,[R.limit_mm]):fmt(v);
    make(it,'b',text);make(it,'small',unit)
  }
  $('factors').replaceChildren();
  const factors=[
    ['RINA','Strength thickness  '+fmt(d.RINA_t_strength_mm)+' mm','Thickness for deflection limit  '+fmt(d.RINA_t_deflection_mm)+' mm'],
    ['Bureau Veritas','Strength thickness  '+fmt(d.BV_t_strength_mm)+' mm','Minimum thickness  '+fmt(d.BV_t_min_mm)+' mm'],
    ['IRS',d.IRS_BKI_PF==null?'Outside the table':'Plate factor  '+d.IRS_BKI_PF,'Panel spacing  '+notation(a.width_mm)+' mm']
  ];
  for(const [title,one,two] of factors){
    const it=make($('factors'),'div','');make(it,'b',title);make(it,'p',one);make(it,'p',two)
  }


  updatePlot()
}
function chooseMethod(){
  if(!inputs)return;
  const index=Number($('method').value);
  if(mode==='pressure_kpa')loadChoice=inputs.loads[index]?.id||'';
  else ruleChoice=index;
  updatePlot()
}
$('method').onchange=chooseMethod;
for(let b of document.querySelectorAll('[data-kind]'))b.onclick=()=>{mode=b.dataset.kind;updatePlot()};
for(let b of document.querySelectorAll('[data-class-camera]'))b.onclick=()=>{
  planView=b.dataset.classCamera==='plan';
  for(let node of document.querySelectorAll('[data-class-camera]'))node.classList.toggle('on',node===b);
  draw()
};
$('class_capture').onclick=()=>{
  if(!inputs)return;
  const {r,name}=selected();
  saveImage(canvas,$('class_case').textContent,$('caption').textContent,
     'Uniform '+name.toLowerCase()+' · '+r.governing+' criterion · Local comparison only',
     'HDPE_Scantling_Rules_'+(mode==='pressure_kpa'?inputs.loads[+$('method').value].id.toUpperCase():['RINA','BV','IRS'][+$('method').value])+'_'+mode)
};

new ResizeObserver(draw).observe(canvas);
window.ruleVisual={
 render(c){
   $('classResult').classList.toggle('noData',!c);
   $('components').hidden=!c;
   if(c)render()
 },
 state(){return {method:$('method').value,measure:mode,loadChoice,ruleChoice,rulesCamera:planView?'plan':'iso'}},
 restore(v={}){
   mode=Object.hasOwn(measures,v.measure)?v.measure:'thickness_mm';
   if(inputs){
     const index=Number(v.method)||0;
     ruleChoice=Number.isInteger(v.ruleChoice)?v.ruleChoice:mode==='pressure_kpa'?0:index;
     loadChoice=v.loadChoice||(mode==='pressure_kpa'?inputs.loads[index]?.id:'')||'';
     updatePlot()
   }
   document.querySelector('[data-class-camera='+((v.rulesCamera||v.camera)==='plan'?'plan':'iso')+']').click()
 },
 draw
};
})();
