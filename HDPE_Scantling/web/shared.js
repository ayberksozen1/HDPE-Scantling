"use strict";
const $=id=>document.getElementById(id);
let isSizing=false;
const noticeText='Research use only. Results may contain errors. Do not use for production or construction.';
let initial,inputs=null,busy=false,carried=null;
const PI=Math.PI, clamp=(x,low,high)=>Math.max(low,Math.min(x,high));
function ramp(signed){
  const stops=signed?["#1b4084","#3572bc","#76b5e3","#cee6ed","#f8fbf8","#ffd395","#fb9856","#dd4936","#96263b"]:
    ["#172d85","#175cbb","#0a95d5","#04bfd2","#25d2ac","#83dc63","#e2e844","#ffbd32","#ff7928","#ef4029","#c71e36"];
  let c=stops.map(s=>s.slice(1).match(/../g).map(a=>parseInt(a,16)));
  return Array.from({length:512},(_,i)=>{
    let v=i/511*(c.length-1),k=Math.min(Math.floor(v),c.length-2);
    return c[k].map((x,j)=>Math.round(x+(v-k)*(c[k+1][j]-x)));
  });
}
const maps=[ramp(false),ramp(true)];
function notation(v){return (v===0?'0':(Math.abs(v)<.001||Math.abs(v)>=10000)?v.toExponential(2):Number(v.toPrecision(4)).toString())}
const fmt=(x,n=2)=>!Number.isFinite(x)?'—':
  (x!==0&&Math.abs(x)<.5*10**-n?x.toExponential(2):x.toFixed(n));
// Preserve a visible difference whenever adjacent numbers straddle a limit.
function compared(value,peers,n=2){
  if(!Number.isFinite(value))return fmt(value,n);
  const other=peers.filter(x=>Number.isFinite(x)&&x!==value);
  for(let digits=n;digits<=8;digits++){
    const display=fmt(value,digits);
    if(!other.some(x=>fmt(x,digits)===display))return display
  }
  return String(value)
}
function thicknessText(t,c=inputs){
  if(!c)return fmt(t);
  return compared(t,[c.inputs.thickness_mm,...c.rules.map(r=>r.thickness_mm)])
}
function incompleteNumber(container){
  return Array.from(container.querySelectorAll('input[type=number]')).find(el=>
    !el.disabled&&!el.closest('[hidden]')&&el.validity.badInput)
}
function numberHint(field){
  const name=field.labels?.[0]?.firstChild?.textContent?.trim()||'this field';
  return 'Finish entering a valid number for '+name+'. Clear the field completely to leave it blank.'
}
function show(id,visible){$(id).hidden=!visible}
function contents(el,s){el.textContent=s}
function notice(id,s){contents($(id),s);show(id,!!s)}
function error(s){notice('error',s)}
async function api(url,body){
  const r=await fetch('api/'+url,body?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}:{});
  let response=await r.json();
  if(!r.ok)throw Error(response.error||'Local request failed.');
  return response
}
// All stored pressures use kPa. Preserve full precision across unit round trips.
const toKpa={kPa:1,Pa:.001,MPa:1000,bar:100,mbar:.1,psi:6.894757293168361,'kgf/cm2':98.0665,'N/mm2':1000};
const activeUnit=()=>$('pressure_unit').value||'kPa';
const unitName=(u=activeUnit())=>u.replace('2','²');
const fromKpa=(p,u=activeUnit())=>Number.isFinite(p)?p/toKpa[u]:null;
const pressureDigits=u=>({kPa:2,Pa:1,bar:5,mbar:2,MPa:6,psi:4,'N/mm2':6,'kgf/cm2':5})[u];
const pFmt=(p,u=activeUnit())=>fmt(fromKpa(p,u),pressureDigits(u));
const pressureText=(p,u=activeUnit())=>pFmt(p,u)+' '+unitName(u);
function readPressure(el){
  if(el.value==='')return null;
  if(el.value===el.dataset.painted)return Number(el.dataset.original);
  return Number(el.value)*toKpa[el.dataset.unit||'kPa']
}
function paintPressure(el,p,u){
  el.dataset.unit=u;el.dataset.original=p??'';
  el.value=Number.isFinite(p)?String(Number(fromKpa(p,u).toPrecision(14))):'';
  el.dataset.painted=el.value;
  contents($(el.id==='editPressure'?'draftUnit':'manualUnit'),'Pressure ('+unitName(u)+')')
}
function values(){
  let obj={};
  for(let k of Object.keys(initial.defaults)){
    const el=$(k);
    if(!el){obj[k]=carried?.a?.[k]??initial.defaults[k];continue}
    if(k==='pressure_kpa'){obj[k]=readPressure(el);continue}
    obj[k]=el.type==='checkbox'?el.checked:el.type==='number'||k==='level'?el.value===''?null:Number(el.value):el.value
  }
  return obj
}
function make(parent,tag,s,cls){
  let node=document.createElement(tag);node.textContent=s;
  if(cls)node.className=cls;
  parent.appendChild(node);
  return node
}
function fill(a){
  const merged={...initial.defaults,...a};
  for(let [k,v] of Object.entries(merged)){
    if(!$(k))continue;
    if($(k).type==='checkbox')$(k).checked=!!v;
    else $(k).value=v??''
  }

  paintPressure($('pressure_kpa'),merged.pressure_kpa,activeUnit());
  configure()
}
function configure(){
  const el=$('pressure_kpa');
  if(el.dataset.unit!==activeUnit())paintPressure(el,readPressure(el),activeUnit());
  contents($('rulePressure'),'p ('+unitName()+')');
  const a=values(),manual=a.pressure_mode==='manual';
  show('pressureBox',manual);
  meshPicker(a);window.showMaterial?.(a);
  pressureLabel(a);
}
function ruleTable(c){
  window.refreshDesk?.();window.ruleVisual?.render(c);
  for(let id of ['rules','warnings','notes','ruleinfo','empirical','loadtag','count'].filter(k=>$(k)))$(id).replaceChildren();
  renderLoads(c);
  if(!c)return;
  const a=c.inputs,d=c.details;

  contents($('loadtag'),c.loads.length>1?'Separate rule pressures':'Common pressure · '+pressureText(c.loads[0].pressure_kpa));
  for(let s of c.rules){
    let tr=make($('rules'),'tr','');
    const title=make(tr,'td',s.name+' ');
    const guide=make(title,'button','?','ask tinyGuide');
    guide.title='Open '+s.name+' equations and assumptions';guide.setAttribute('aria-label',guide.title);
    guide.onclick=()=>window.openHelp(s.name==='RINA'?'rina':s.name==='Bureau Veritas'?'bv':'irs');
    make(tr,'td',pFmt(s.pressure_kpa));make(tr,'td',thicknessText(s.thickness_mm,c));
    make(tr,'td',(s.margin_mm>0?'+':'')+fmt(s.margin_mm),s.margin_mm==null?'':s.margin_mm>=0?'up':'down');
    make(tr,'td',s.governing[0].toUpperCase()+s.governing.slice(1));
    let cell=make(tr,'td','');
    if(s.thickness_mm!=null){
      let b=make(cell,'button','Use t','text');b.title='Set the input thickness to '+s.thickness_mm.toFixed(5)+' mm and preview the next case';
      b.disabled=busy;
      b.onclick=()=>{$('thickness_mm').value=s.thickness_mm;changed();$('thickness_mm').focus()}
    }
    make($('notes'),'p',s.name+' · '+s.note);
    if(s.thickness_mm==null)make($('warnings'),'p',s.note);
  }
  let rr=c.rules[0];
  contents($('ruleinfo'),'Δt = entered thickness − required thickness. Use t copies a value to the next FEM input.'+(rr.deflection_mm!=null?' RINA deflection at this thickness is '+compared(rr.deflection_mm,[rr.limit_mm])+' mm against a '+fmt(rr.limit_mm)+' mm limit.':''));

  {
  const loads=c.loads.length*(c.settings.model==='both'?2:1)*(c.settings.mesh_study?3:1);
  contents($('count'),loads+' FEM solution'+(loads>1?'s':'')+' at '+a.thickness_mm.toLocaleString('en-US',{maximumFractionDigits:5})+' mm');}
  for(let warning of c.warnings)make($('warnings'),'p',warning);
  make($('notes'),'p','Strength / deflection thickness, RINA · '+fmt(d.RINA_t_strength_mm)+' / '+fmt(d.RINA_t_deflection_mm)+' mm. Strength thickness, BV · '+fmt(d.BV_t_strength_mm)+' mm.');
  make($('notes'),'p','Rule inputs · E = '+d.E_MPa+' MPa and yield strength = '+d.Reh_MPa+' MPa. See RULES.md for assumptions and scope.');
  if(c.iso)make($('notes'),'p','ISO 12215-5 · Reference pressure only. See Pressure & vessel for the load factors.');
  const facts=[];
  if(c.loads.some(l=>l.id==='rina'))facts.push('RINA acceleration '+fmt(d.RINA_aCG_g)+' g');
  if(c.loads.some(l=>l.id==='bv'))facts.push('BV wave height term '+fmt(d.BV_h1_m,3)+' m');
  if(facts.length)make($('notes'),'p','Station estimates · '+facts.join(', ')+'.');
}

// PNG bytes with the print resolution recorded (pHYs), so image editors report the physical size.
const crcTable=(()=>{const t=new Uint32Array(256);for(let n=0;n<256;n++){let c=n;for(let k=0;k<8;k++)c=c&1?0xEDB88320^(c>>>1):c>>>1;t[n]=c>>>0}return t})();
function crc32(bytes){let c=0xFFFFFFFF;for(const b of bytes)c=crcTable[(c^b)&255]^(c>>>8);return (c^0xFFFFFFFF)>>>0}
function withResolution(png,dpi){
  const perMetre=Math.round(dpi/.0254),chunk=new Uint8Array(21),view=new DataView(chunk.buffer);
  view.setUint32(0,9);chunk.set([112,72,89,115],4);            // length 9, type "pHYs"
  view.setUint32(8,perMetre);view.setUint32(12,perMetre);chunk[16]=1;   // unit: metre
  view.setUint32(17,crc32(chunk.subarray(4,17)));
  // The IHDR chunk always follows the 8-byte signature and is 25 bytes long.
  const out=new Uint8Array(png.length+21);
  out.set(png.subarray(0,33));out.set(chunk,33);out.set(png.subarray(33),54);
  return out
}
async function saveFigure(canvas,name,dpi){
  const blob=await new Promise(done=>canvas.toBlob(done,'image/png'));
  const bytes=withResolution(new Uint8Array(await blob.arrayBuffer()),dpi);
  const link=document.createElement('a');link.download=name+'.png';
  link.href=URL.createObjectURL(new Blob([bytes],{type:'image/png'}));link.click();
  setTimeout(()=>URL.revokeObjectURL(link.href),10000)
}
function saveImage(canvas,title,subtitle,foot,name){
  const pic=document.createElement('canvas'),d=canvas.width/canvas.clientWidth;
  const w=Math.max(670,canvas.clientWidth),h=canvas.clientHeight;
  pic.width=Math.round(w*d);pic.height=Math.round((h+113)*d);
  const ctx=pic.getContext('2d');ctx.scale(d,d);ctx.fillStyle='#f8f8f8';ctx.fillRect(0,0,w,h+113);
  ctx.drawImage(canvas,(w-canvas.clientWidth)*.5,53,canvas.clientWidth,h);ctx.fillStyle='#161616';
  ctx.font='bold 15px Arial';ctx.fillText(title,16,22,w-32);
  ctx.font='12px Arial';ctx.fillText(subtitle,16,42,w-32);
  ctx.fillText(foot,16,h+69,w-32);ctx.fillStyle='#fff5f5';ctx.fillRect(0,h+82,w,31);
  ctx.fillStyle='#b21220';let x=16;
  for(const [weight,part] of [['bold','Research use only. '],['normal','Results may contain errors. '],['bold','Do not use for production or construction.']]){
    ctx.font=weight+' 12px Arial';ctx.fillText(part,x,h+102);x+=ctx.measureText(part).width
  }
  const link=document.createElement('a');link.download=name+'.png';link.href=pic.toDataURL();link.click()
}
