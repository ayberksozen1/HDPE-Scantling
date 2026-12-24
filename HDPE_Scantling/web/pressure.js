"use strict";
(()=>{
  const box=$('vessel'), groups=box.querySelectorAll('[data-domain]');
  let saved=null,source,zone,serial=0,delay=0,ready=null;
  const explanations={
    manual:'Use one uniform pressure in both sizing formulas and FEM.',
    rina:'Use the RINA sea pressure for both formulas and FEM.',
    bv:'Use the BV sea pressure for both formulas and FEM.',
    iso:'Use one ISO reference pressure for both formulas and FEM.',
    tl:'Midships only. Türk Loydu p1 excludes planing pressure and impact.',
    lr:'Midships only. LR shell pressure excludes impact and forebody loads.',
    both:'Compare the two class pressures as separate loads.',
    all:'Use each class pressure and add an ISO reference case.'
  };
  window.pressureLabel=a=>{
    contents($('vtext'),[a.vessel_m!=null?a.vessel_m+' m':'',a.speed_kn!=null?a.speed_kn+' kn':'',a.station_ratio!=null?'x/LWL '+a.station_ratio:''].filter(Boolean).join('  ·  ')||'Configure pressure inputs');
  };
  window.renderLoads=c=>{
    const hint=$('isoComparison');
    hint.replaceChildren();$('empirical').replaceChildren();hint.hidden=true;show('smallScope',false);
    if(!c)return;
    for(const load of c.loads){
      const row=make($('empirical'),'div','');
      make(row,'span',load.label);make(row,'strong',pressureText(load.pressure_kpa))
    }
    if(!c.iso)return;
    notice('smallScope',c.inputs.vessel_m>=6?'Reference only. Unreinforced PE100 hulls of 6 m or more are outside ISO material scope.':'Reference pressure only. No ISO scantling or approval check.');
    const d=c.iso.details;hint.hidden=false;
    const h=make(hint,'div','','isoHeadline');
    const isoTitle=make(h,'strong','ISO 12215-5  ·  '+pressureText(c.iso.pressure_kpa)+' ');
    const why=make(isoTitle,'button','?','ask tinyGuide');why.title='How this ISO pressure is calculated';
    why.setAttribute('aria-label',why.title);why.onclick=()=>window.openHelp('isoMath');
    make(h,'span','Category '+d.ISO_category+'  ·  '+d.ISO_craft+' craft  ·  '+(d.ISO_equal_candidates?'Equal pressures':d.ISO_governing+' pressure'));
    const cross=c.iso_cross||[];
    if(cross.length){
      make(hint,'p','At the same ISO pressure, required thickness is '+cross.map(r=>fmt(r.thickness_mm)+' mm by '+r.name).join(' and ')+'.');
      const use=make(hint,'button','Use ISO as common load','text');
      use.disabled=busy;
      use.onclick=()=>{if(!busy){$('pressure_mode').value='iso';changed()}}
    }else{
      make(hint,'p','Both thickness formulas use this common reference load. ISO material sizing is outside this calculation.')
    }
  };
  const draftUnit=()=>$('editUnit').value;
  const draft=()=>({...values(),pressure_mode:source,zone,pressure_kpa:readPressure($('editPressure')),pressure_unit:draftUnit()});
  function refreshFields(){
    for(const b of box.querySelectorAll('[data-source],[data-zone]')){
      const on=b.dataset.source===source||b.dataset.zone===zone;
      b.classList.toggle('on',on);b.setAttribute('aria-pressed',String(on))
    }
    const iso=['iso','all'].includes(source);
    for(const el of groups)el.hidden=el.dataset.domain==='classes'?['iso','manual'].includes(source):!iso||(el.dataset.domain==='isoSide'&&zone!=='side');
    const combined=['both','all'].includes(source),rina=combined||source==='rina',bv=combined||source==='bv';
    const tl=source==='tl',lr=source==='lr';
    const fields={
      z0_m:bv||lr,z_bottom_m:lr||combined||(rina||tl)&&zone==='bottom',
      z_side_m:combined||(rina||bv||lr||tl)&&zone==='side',bwl_m:combined||bv&&zone==='side',
      rina_acg_g:rina,rina_navigation:rina,rina_service:rina,rina_notation:rina,rina_category:rina,
      bv_navigation:bv,bv_service:bv
    };
    for(const [id,visible] of Object.entries(fields))$(id).closest('label').hidden=!visible;
    $('block_coefficient').closest('label').hidden=tl||['iso','manual'].includes(source);
    show('tlFields',tl);show('lrFields',lr);
    $('classHelp').dataset.info=tl||lr?source:'vessel';
    contents($('classHeading'),({rina:'RINA · RES27',bv:'Bureau Veritas · NR600',tl:'Türk Loydu · 2019 · p1',lr:'Lloyd’s Register · SSC 2026 · shell'})[source]||'RINA & Bureau Veritas');
    const messages=[];
    if(tl)messages.push('Use one datum for draft, panel lower edge and deck height. Leave H blank for a synthetic estimate. Service and navigation are recorded without a multiplier. LN-B and LN-C require length below 24 m.');
    if(lr)messages.push('Use the bottom load point for both zones. Side z is diagnostic only (z ≤ T). Plating assumes δf = 1. Navigation is recorded only.');
    if(rina)messages.push('Use a common baseline. RINA pilot factors apply to non-rescue HDPE vessels. Enter a justified acceleration for smooth sea, open sea or rescue. Restricted open sea is a sensitivity case. NAV 150 or unrestricted requires A, NAV 60 allows A–B, NAV 30 A–C and NAV 3 A–D.');
    if(bv)messages.push('BV uses local draft and section elevation. Launch and seagoing launch have specific navigation factors. For side plating enter local waterline breadth and panel elevation.');
    contents($('classNote'),messages.join(' '));
    show('manualDraft',source==='manual');
    contents($('pressureMeaning'),explanations[source]);
    contents($('sourceMeaning'),source==='all'?'Three separate FEM loads. RINA and BV use their own pressure first. Both are also evaluated at the ISO pressure.':source==='both'?'Two independent cases. Each class formula uses its own sea pressure.':'One common load. The IRS plate factor is independent of pressure.');
  }
  function diagram(a){
    let st=a.station_ratio,valid=st!=null&&st>=0&&st<=1;
    const L=a.lwl_m??a.vessel_m;
    $('stationSlider').value=valid?st:0;
    $('stationMark').setAttribute('visibility',valid?'visible':'hidden');
    $('stationMark').setAttribute('transform','translate('+(42+314*clamp(st,0,1))+',0)');
    $('stationDot').setAttribute('cy',zone==='side'?65:90-14*Math.max((st-.82)/.18,0)**2);
    contents($('stationValue'),valid?st+' LWL'+(L>0?'  ·  '+fmt(L*st)+' m from aft':''):'Enter 0 to 1');
  }
  function factors(c){
    const u=draftUnit(),pressure=x=>pFmt(x,u);
    const target=$('coeffs');target.replaceChildren();
    function list(title,lines){
      make(target,'h4',title);
      for(const [key,val] of lines){
        if(val==null)continue;
        const row=make(target,'div','');make(row,'span',key.replace('(kPa)','('+unitName(u)+')'));
        make(row,'strong',typeof val==='number'?(key.includes('(kPa)')?pressure(val):fmt(val,3)):val)
      }
    }
    const d=c.details;
    if(source==='tl')list('Türk Loydu · p1 only',[
      ['Navigation',d.TL_navigation?.toUpperCase().replace('_','-')],['Service',d.TL_service?.replaceAll('_',' ')],
      ['Deck height H (m)',d.TL_H_m],['Panel z (m)',d.TL_z_m],['Coefficient a',d.TL_a],
      ['Raw p1 (kPa)',d.TL_raw_kPa],['Minimum (kPa)',d.TL_floor_kPa],['Governing term',d.TL_governing]]);
    if(source==='lr')list('Lloyd’s Register · shell only',[
      ['Group · reference',d.LR_navigation?.toUpperCase()],['Group factor Gf · unused',d.LR_Gf],
      ['Hull factor Hf',d.LR_Hf],['Service factor ω',d.LR_omega],
      ['Plating δf · assumed',d.LR_delta_f],['Group Hs minimum (m)',d.LR_Hs_min_m],
      ['Group Hs limit (m)',d.LR_Hs_limit_m],['Bottom z (m)',d.LR_z_m],['Hydrostatic (kPa)',d.LR_Ph_kPa],
      ['Motion (kPa)',d.LR_Pm_kPa],['Pitching Pp (kPa)',d.LR_Pp_kPa],
      ['Wave Pw (kPa)',d.LR_Pw_kPa],['Bottom Ps (kPa)',d.LR_Ps_kPa],
      ['Bottom PBP (kPa)',d.LR_PBP_kPa],
      ...(zone==='side'?[['Side PSP = PBP (kPa)',d.LR_PSP_kPa],['Local only (kPa)',d.LR_local_factored_kPa]]:[]),
      ['Governing wave term',d.LR_wave_governing]]);
    if(c.loads.some(l=>l.id==='rina'))list('RINA · RES27',[
      ['Service',d.RINA_service],['Effective service',d.RINA_service_effective],['Service factor',d.RINA_service_S],
      ['Design aCG (g)',d.RINA_aCG_g],['Minimum aCG (g)',d.RINA_aCG_min_g],
      ['Sea parameter S (m)',d.RINA_S_m],['Forward weight',d.RINA_fore_weight],
      ['Midship (kPa)',d.RINA_p_mid_kPa],['Forward (kPa)',d.RINA_p_fore_kPa]]);
    if(c.loads.some(l=>l.id==='bv'))list('Bureau Veritas · NR600',[
      ['Vessel type',d.BV_service?.replaceAll('_',' ')],['Station band',d.BV_band],['Navigation factor n',d.BV_navigation_n],
      ['Wave height h₁ (m)',d.BV_h1_m],['Bottom (kPa)',d.BV_bottom_kPa],
      ...(zone==='side'?[['Side wave (kPa)',d.BV_side_wave_kPa],['Side roll (kPa)',d.BV_side_roll_kPa],
      ['Deck minimum (kPa)',d.BV_Pdmin_kPa],['Governing term',d.BV_side_governing.replaceAll('_',' ')]]:[])]);
    if(c.iso){
      const i=c.iso.details;
      list('ISO 12215-5 · Reference',[
        ['Loaded area (m²)',i.ISO_area_m2],['Category factor kDC',i.ISO_kDC],
        ['Dynamic factor kDYN',compared(i.ISO_kDYN,[3,6,8],3)],
        ['Maximum speed (kn)',compared(i.ISO_speed_kn,[i.ISO_threshold_kn],3)],
        ['Speed threshold (kn)',compared(i.ISO_threshold_kn,[i.ISO_speed_kn],3)],
        ['Craft mode',i.ISO_craft],
        ['Location kL · D / P',fmt(i.ISO_kL_D,3)+' / '+fmt(i.ISO_kL_P,3)],
        ['Area kAR · D / P',fmt(i.ISO_kAR_D,3)+' / '+fmt(i.ISO_kAR_P,3)],
        ['Bottom D / P (kPa)',pressure(i.ISO_PBMD_kPa)+' / '+pressure(i.ISO_PBMP_kPa)],
        ...(zone==='side'?[['Side D / P (kPa)',pressure(i.ISO_PSMD_kPa)+' / '+pressure(i.ISO_PSMP_kPa)]]:[]),
        ['Governing branch',i.ISO_equal_candidates?'Equal pressures':i.ISO_governing],['Selection',i.ISO_selection]]);
      make(target,'p','D = displacement. P = planing.','micro')
    }
    show('coeffDetails',target.childElementCount>0)
  }
  function preview(){
    const a=draft(),request=++serial;
    clearTimeout(delay);ready=null;$('applyPressure').disabled=true;
    diagram(a);
    show('useMidship',['tl','lr'].includes(source)&&a.station_ratio!==.5);
    contents($('loadsUnit'),unitName(a.pressure_unit));
    $('liveLoads').replaceChildren();$('draftWarnings').replaceChildren();
    show('coeffDetails',false);notice('draftError','');
    // Number inputs report unfinished exponents as an empty string too.
    // Only a genuinely blank input may select an automatic value.
    const bad=incompleteNumber(box);
    if(bad){notice('draftError',numberHint(bad));return}
    make($('liveLoads'),'span','Updating…','micro');
    delay=setTimeout(async()=>{
      try{
        const c=await api('class',a);
        if(serial!==request||!box.open)return;
        $('liveLoads').replaceChildren();
        const peak=Math.max(...c.loads.map(l=>l.pressure_kpa));
        for(const load of c.loads){
          const row=make($('liveLoads'),'div','','liveLoad');
          make(row,'span',load.label);
          const track=make(row,'div','','loadTrack');
          const bar=make(track,'div','','loadFill');
          bar.style.width=100*load.pressure_kpa/peak+'%';
          make(row,'strong',pFmt(load.pressure_kpa,a.pressure_unit));
        }
        factors(c);
        if(c.warnings.length){
          make($('draftWarnings'),'h3','Scope & assumptions');
          const list=make($('draftWarnings'),'ul','');
          for(const s of c.warnings)make(list,'li',s);
        }
        ready=a;$('applyPressure').disabled=false
      }catch(err){
        if(serial!==request||!box.open)return;
        $('liveLoads').replaceChildren();notice('draftError',err.message)
      }
    },100)
  }
  const stationNote='Blank LWL follows LH. Changing LH keeps the other dimensions and mass. Enter measured values or use Scale 9 m example for the illustrative series. Measured from aft, x/LWL = 0.5 is midships.';
  $('editVessel').onclick=()=>{
    if(!initial||busy||box.open)return;
    saved=values();source=saved.pressure_mode;zone=saved.zone;
    $('editUnit').value=saved.pressure_unit;
    paintPressure($('editPressure'),saved.pressure_kpa,draftUnit());
    contents($('panelCaption'),[saved.length_mm,saved.width_mm,saved.thickness_mm].map(v=>v??'—').join(' × ')+' mm  ·  '+(isSizing?'Class Rules':'Panel FEM'));
    contents($('scaleNote'),stationNote);
    $('coeffDetails').open=false;
    refreshFields();box.showModal();
    for(const el of box.querySelectorAll('.pressContent,.editorInputs,.pressReview'))el.scrollTop=0;
    preview()
  };
  for(const b of box.querySelectorAll('[data-source],[data-zone]'))b.onclick=()=>{
    source=b.dataset.source||source;zone=b.dataset.zone||zone;refreshFields();preview()
  };
  for(const b of document.querySelectorAll('[data-info]'))b.onclick=()=>window.openHelp(b.dataset.info);
  box.addEventListener('input',e=>{
    if(e.target.id==='editUnit')paintPressure($('editPressure'),readPressure($('editPressure')),draftUnit());
    if(e.target.id==='stationSlider')$('station_ratio').value=e.target.value;
    if(e.target.id==='vessel_m')contents($('scaleNote'),stationNote);
    preview()
  });
  $('useMidship').onclick=()=>{$('station_ratio').value='0.5';preview()};
  $('scaleHull').onclick=()=>{
    const s=Number($('vessel_m').value)/9;
    if(s<6/9||s>24/9){contents($('scaleNote'),'Enter a hull length from 6 to 24 m to scale the example.');$('vessel_m').focus();return}
    for(const k of ['draft_m','bwl_m','z_bottom_m','z0_m','z_side_m','iso_chine_m','iso_tc_m','iso_zq_m','iso_zc_m'])$(k).value=Number((s*initial.defaults[k]).toFixed(4));
    $('tl_depth_m').value='';$('lwl_m').value='';$('iso_mass_kg').value=Number((initial.defaults.iso_mass_kg*s**3).toFixed(1));
    contents($('scaleNote'),'Illustrative dimensions scaled from 9 m. LWL follows LH and loaded mass scales with length cubed. Replace with actual dimensions.');preview()
  };
  function finish(apply){
    if(apply&&!ready)return;
    ++serial;clearTimeout(delay);
    const next=apply?ready:saved,modified=Object.keys(saved).some(k=>next[k]!==saved[k]);
    box.close();fill(next);
    if(apply&&modified){
      if(Object.keys(saved).every(k=>k==='pressure_unit'||next[k]===saved[k]))updateUnit();
      else changed()
    }
    ready=null;saved=null
  }
  $('applyPressure').onclick=()=>finish(true);
  $('cancelPressure').onclick=$('closePressure').onclick=()=>finish(false);
  box.addEventListener('cancel',e=>{e.preventDefault();finish(false)})
})();
