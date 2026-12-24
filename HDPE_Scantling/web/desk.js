"use strict";
// Shared desktop tools. Only input data and simple view options cross workspaces.
// A saved result is reopened by its own server identifier, never from imported paths.
(()=>{
  let workspace='fem';
  const schema='hdpe-scantling.project.v1';
  const localToday=()=>{const d=new Date();return [d.getFullYear(),String(d.getMonth()+1).padStart(2,'0'),String(d.getDate()).padStart(2,'0')].join('-')};
  let viewBaseline='';
  let meta={},baseline='',loading=true,leaving=false,saving=false,printing=false,imported=false;
  let pane='normal',previous='normal',askResolve=null,localList=[],timerToast,windowState={},pendingCopy=false;
  const dialog=$('projectDialog'),windows=$('windowDialog');
  const label=w=>w==='rules'?'Class Rules':'Panel FEM';
  const sameInputs=(a,b)=>a&&b&&Object.keys(initial.defaults).every(k=>a[k]===b[k]||(a[k]===''&&b[k]===null)||(a[k]===null&&b[k]==='')||(typeof a[k]==='string'&&a[k].trim()!==''&&typeof b[k]==='number'&&Number(a[k])===b[k]));
  const currentRun=()=>res?.id||'';
  const fingerprint=()=>JSON.stringify([values(),currentRun()]);
  const dirty=()=>!!initial&&!loading&&(imported||(!!baseline&&fingerprint()!==baseline));
  const shortName=s=>String(s).replace(/[\\:*?"<>|/\u0000-\u001f]/g,'_').trim().slice(0,72);
  window.currentName=()=>meta.name||'';
  window.currentDate=()=>meta.project_date||localToday();
  window.switchWorkspace=destination=>{
    workspace=destination==='rules'?'rules':'fem';
    isSizing=workspace==='rules';
    document.body.classList.toggle('classPage',isSizing);
    for(const node of document.querySelectorAll('[data-workspace]'))node.setAttribute('aria-pressed',String(node.dataset.workspace===workspace));
    show('femResult',!isSizing);show('classResult',isSizing);
    contents($('paneTitle'),label(workspace)+' results');
    contents($('toggleResults'),isSizing?'View panel FEM':'View class rules');
    if(isSizing)ruleVisual.render(inputs);
    else if(inputs)display();
    if(!loading)restoreResults();
    refreshDesk()
  };
  for(const node of document.querySelectorAll('[data-workspace]'))node.onclick=()=>window.switchWorkspace(node.dataset.workspace);
  $('toggleResults').onclick=()=>window.switchWorkspace(isSizing?'fem':'rules');

  function tell(message){
    clearTimeout(timerToast);notice('toast',message);
    timerToast=setTimeout(()=>show('toast',false),5000)
  }
  function guard(heading,explain,action){
    contents($('guardTitle'),heading);contents($('guardInfo'),explain);contents($('guardAccept'),action);
    $('guard').showModal();$('guardCancel').focus();
    return new Promise(resolve=>askResolve=resolve)
  }
  function answer(yes){$('guard').close();askResolve?.(yes);askResolve=null}
  $('guardCancel').onclick=()=>answer(false);$('guardAccept').onclick=()=>answer(true);
  $('guard').oncancel=e=>{e.preventDefault();answer(false)};
  const leaveEdits=()=>!dirty()||guard('Leave unsaved changes?','The current changes will be lost. Cancel and save the project first to keep them.','Discard changes');
  window.mayReplace=leaveEdits;
  window.addEventListener('beforeunload',event=>{
    if(!leaving&&(dirty()||(job))){event.preventDefault();event.returnValue=true}
  });
  window.addEventListener('pageshow',e=>{if(e.persisted){leaving=false;refreshDesk()}});
  function viewState(){
    return {...ruleVisual.state(),details:$('ruleDetails').open,pane:['tab','split'].includes(pane)?pane:'normal',
      family:group,field:lastField[group]||'',dataset:model?.id||'',amp:$('amp').value,overlay:$('overlay').checked,
      mesh:$('meshd').open,az:view.az,elv:view.elv,zoom:view.zoom,
      femCamera:document.querySelector('[data-camera].on')?.dataset.camera||'iso'}
  }
  const viewKey=()=>JSON.stringify([workspace,viewState()]);
  function applyView(v={}){
    $('ruleDetails').open=v.details===true;ruleVisual.restore(v);
      group=Object.hasOwn(families,v.family)?v.family:'disp';
      lastField.disp='w';lastField.stress='vm';lastField.strain='r';
      if(families[group].includes(v.field))lastField[group]=v.field;
      $('overlay').checked=v.overlay!==false;$('meshd').open=v.mesh===true;
      $('amp').value=[...$('amp').options].some(o=>o.value===v.amp)?v.amp:'auto';
      let which=v.femCamera||v.camera;
      if(which==='profile'&&data){group='disp';lastField.disp='w'}else if(which!=='plan')which='iso';
      camera(which);
      if(!view.plan&&!view.section){
        if(Number.isFinite(v.az))view.az=v.az;
        if(Number.isFinite(v.elv))view.elv=clamp(v.elv,.23,1.56)
      }
      if(Number.isFinite(v.zoom))view.zoom=clamp(v.zoom,.55,3.8);
      display()
    layout(['tab','split'].includes(v.pane)?v.pane:'normal',false)
  }
  window.refreshDesk=()=>{
    if(!initial)return;
    const unavailable=loading||busy||saving||printing||fieldPending;
    for(const id of ['newProject','openProject','saveProject','saveCopy','projectTitle'])$(id).disabled=unavailable;
    const solved=isSizing||!!(data&&res&&model);
    $('pdf').disabled=unavailable||!inputs||!solved;
    $('export').disabled=$('pdf').disabled;
    $('export').title=isSizing?'Export rule inputs, class checks and A4 PDF':'Export solved maps, fields, mesh and FEM settings';
    contents($('dateBadge'),currentDate());
    $('pdf').title=isSizing?'Download the A4 class report':solved?'Download the A4 report for this solution':'Solve a model to export an A4 FEM report';
    const title=meta.name||'Untitled project';
    contents($('projectLabel'),title);
    $('projectTitle').title=title+' · Project details and notes';
    const newView=meta.id&&!loading&&viewBaseline&&viewBaseline!==viewKey();
    contents($('saveState'),dirty()?'Modified':fieldPending?'Loading…':newView?'View changed':meta.id?'Saved · r'+meta.revision:res?.id==='demo'?'Example':'');
    if(newView)$('projectTitle').title=title+' · Save to keep the current result selection and view.';
    document.title=(dirty()?'* ':'')+'HDPE Scantling · '+title+' | '+label(workspace)
  };
  function capture(){
    return {a:values(),id:currentRun(),workspace,view:viewState(),meta,baseline,viewBaseline,imported}
  }
  async function getTransfer(){
    const token=location.hash.match(/^#handoff=([a-f0-9]{36})$/);
    if(token){
      history.replaceState(null,'',location.pathname);
      return await api('transfer',{token:token[1]})
    }
    return null
  }
  async function load(packet){
    loading=true;refreshDesk();clearTimeout(timer);++epoch;
    carried=packet;meta={project_date:localToday(),...packet?.meta};imported=!!packet?.imported;
    const a={...initial.defaults,...packet?.a};
    const target=packet?.id??(initial.has_demo?'demo':'');
    let warning=packet?.warning||'';
    try{
      error('');document.body.classList.remove('invalid','updating');
      {
        recent(target);disable(true);
        if(target){
          await reopen(target,packet?.view?.dataset);
          if(res&&data&&packet?.a&&a.pressure_unit!==activeUnit()){
            $('pressure_unit').value=a.pressure_unit;updateUnit()
          }
          if(!res||!data||packet?.a&&!sameInputs(a,values())){
            warning=$('error').textContent||'The linked solution is unavailable or has different inputs. Run FEM again.';
            clearSolution();recent('');fill(a);
            inputs=await api('preview',a);ruleTable(inputs);display()
          }
        }else{
          clearSolution();fill(a);inputs=await api('preview',a);ruleTable(inputs);display()
        }
      }
      window.switchWorkspace(packet?.workspace||workspace);
      applyView(packet?.view);
      baseline=packet?.baseline||fingerprint();viewBaseline=packet?.viewBaseline||viewKey();
      if(warning){error(warning);tell(warning)}
      window.scrollTo(0,0)
    }catch(e){
      inputs=null;baseline='';error(e.message);
      clearSolution();ruleTable(null);display()
    }finally{
      $('setup').disabled=false;loading=false;
      disable(false);
      refreshDesk()
    }
  }
  // Run history is independent of the current project. Do not silently attach
  // a different vessel to an existing project ID, notes or reporting date.
  window.openRun=id=>load({id,workspace});
  // A study case is a set of inputs without a result. It starts a fresh, unsaved project.
  window.openCase=async(a,name)=>{
    if(!await leaveEdits())return false;
    await load({a,id:'',workspace:'fem',meta:{name},imported:true});
    return true
  };
  window.tellUser=tell;
  async function loadRecord(rec,portable=false){
    if(!await leaveEdits())return;
    if(dialog.open)dialog.close();
    const p={a:rec.a,workspace:rec.workspace,id:rec.run||'',meta:{id:rec.id,revision:rec.revision,name:rec.name,notes:rec.notes,project_date:rec.project_date},
      imported:portable,view:rec.view,warning:rec.warning||''};

    await load(p);
    if(portable)tell('Inputs imported. Save this project locally and run FEM for new results.')
  }
  function download(blob,name){
    const link=document.createElement('a'),address=URL.createObjectURL(blob);
    link.href=address;link.download=name;link.click();setTimeout(()=>URL.revokeObjectURL(address),30000)
  }
  function list(){
    const query=$('projectSearch').value.toLocaleLowerCase().trim(),box=$('projectList');box.replaceChildren();
    for(const row of localList){
      if(![row.name,row.notes,label(row.workspace)].join(' ').toLocaleLowerCase().includes(query))continue;
      let btn=make(box,'button','');
      make(btn,'strong',row.name);make(btn,'em',row.project_date+' · '+label(row.workspace)+' · r'+row.revision);
      make(btn,'span',row.notes|| (row.run?'Linked FEM solution':'Input settings'));
      make(btn,'time',new Date(row.updated).toLocaleString(undefined,{dateStyle:'medium',timeStyle:'short'}));
      btn.onclick=async()=>{
        btn.disabled=true;notice('projectError','');
        try{const r=await api('project/open',{id:row.id});if(dialog.open)await loadRecord(r)}
        catch(e){notice('projectError',e.message)}finally{btn.disabled=false}
      }
    }
    contents($('openHint'),box.childElementCount+' local project'+(box.childElementCount===1?'':'s'));
    if(!box.childElementCount)make(box,'p',query?'No matches. Try another name.':'No saved projects yet. Use Save or import a HDPE Scantling input file.')
  }
  function openDialog(edit){
    if(busy||fieldPending||loading||printing||saving||document.querySelector('dialog[open]'))return false;
    notice('projectError','');
    show('library',!edit);for(const id of ['projectEdit','downloadInputs','commitProject'])show(id,edit);
    contents($('openHint'),'');
    dialog.showModal();return true
  }
  async function openList(){
    if(!openDialog(false))return;
    contents($('dialogTitle'),'Open project');
    contents($('projectIntro'),'Open a local project or import .hdpe.json inputs.');
    $('projectSearch').value='';$('projectSearch').focus();
    contents($('projectList'),'Loading projects…');
    try{localList=await api('projects');list()}catch(e){contents($('projectList'),'');notice('projectError',e.message)}
  }
  function editProject(copy=false){
    if(!inputs)return tell('Check the panel and pressure inputs before saving.');
    if(!openDialog(true))return;
    pendingCopy=copy||!meta.id;
    contents($('dialogTitle'),copy?'Save as a new project':meta.id?'Project details':'Save project');
    contents($('projectIntro'),pendingCopy?'Save a new local project in the HDPE Scantling projects folder.':'Save a new revision or download a portable copy of the inputs.');
    $('projectName').value=(meta.name||'')+(copy&&meta.name?' · Copy':'');
    $('projectNotes').value=meta.notes||'';$('projectDate').value=currentDate();
    const a=values(),s=$('caseSummary');s.replaceChildren();
    make(s,'strong',label(workspace)+' · '+[a.length_mm,a.width_mm,a.thickness_mm].join(' × ')+' mm · '+a.zone);
    make(s,'p',inputs.loads.map(l=>l.label+' '+pressureText(l.pressure_kpa)).join('   /   '));
    make(s,'p',currentRun()?'Local save links the solved case. Keep its result folder with this installation.':'Local save stores inputs and view settings.');
    make(s,'p','Download inputs creates a portable file without solved fields.');
    contents($('commitProject'),pendingCopy?'Save project':'Save changes');$('projectName').focus();$('projectName').select()
  }
  async function commit(portable){
    if(saving||!inputs)return;
    const name=$('projectName').value.trim(),notes=$('projectNotes').value.trim();
    if(!name){notice('projectError','Enter a project name.');$('projectName').focus();return}
    const project_date=$('projectDate').value;
    if(!project_date){notice('projectError','Choose the project date.');$('projectDate').focus();return}
    const record={schema,name,project_date,notes,workspace,a:values(),view:viewState()};
    if(!portable){record.run=currentRun();if(!pendingCopy){record.id=meta.id;record.revision=meta.revision}}
    saving=true;refreshDesk();
    for(const b of dialog.querySelectorAll('button,input,textarea'))b.disabled=true;
    try{
      if(portable){
        const checked=await api('project/import',record);
        download(new Blob([JSON.stringify(checked,null,2)+'\n'],{type:'application/json'}),shortName(name)+'.hdpe.json');
        contents($('openHint'),'Inputs downloaded');return
      }
      const q=await api('project/save',record);
      meta={id:q.id,revision:q.revision,name:q.name,notes:q.notes,project_date:q.project_date};imported=false;baseline=fingerprint();viewBaseline=viewKey();
      dialog.close();tell(q.warning||'Saved '+q.name+' · revision '+q.revision)
    }catch(e){notice('projectError',e.message)}
    finally{saving=false;for(const b of dialog.querySelectorAll('button,input,textarea'))b.disabled=false;refreshDesk()}
  }
  $('openProject').onclick=openList;$('projectSearch').oninput=list;
  $('saveProject').onclick=$('projectTitle').onclick=()=>editProject();
  $('saveCopy').onclick=()=>editProject(true);
  $('commitProject').onclick=()=>commit(false);
  $('downloadInputs').onclick=()=>commit(true);
  $('projectName').onkeydown=e=>{if(e.key==='Enter')commit(false)};
  $('dismissProject').onclick=$('cancelProject').onclick=()=>dialog.close();
  dialog.oncancel=e=>{if(saving)e.preventDefault()};
  $('newProject').onclick=async()=>{if(await leaveEdits())await load({a:{...initial.defaults,...(isSizing?{pressure_mode:'both'}:{})},id:''})};
  $('importButton').onclick=()=>$('importFile').click();
  $('importFile').onchange=async()=>{
    const file=$('importFile').files[0];$('importFile').value='';if(!file)return;
    try{
      if(file.size>65536)throw Error('Choose a HDPE Scantling inputs file under 64 KB.');
      const raw=JSON.parse((await file.text()).replace(/^\uFEFF/,''));
      const r=await api('project/import',raw);if(dialog.open)await loadRecord(r,true)
    }catch(e){notice('projectError',e instanceof SyntaxError?'The selected file is not valid HDPE Scantling JSON.':e.message)}
  };
  window.addEventListener('keydown',e=>{
    if(e.ctrlKey||e.metaKey||e.altKey||e.key!=='Escape')return;
    if(document.querySelector('dialog[open]'))return;
    if(['closed','tab'].includes(pane))layout('normal')
  });
  async function exportResult(zip){
    if(loading||busy||printing||!inputs||!isSizing&&(!model||!res||!data))return;
    const project=currentName(),project_date=currentDate();
    const request=isSizing?{a:values(),project,project_date}:{run:res.id,selection:model.id,project,project_date};
    if(!zip&&!isSizing)request.pressure_unit=activeUnit();
    const endpoint=zip?(isSizing?'report':'fem/zip'):(isSizing?'class/pdf':'fem/pdf');
    const filename=(shortName(project)||'HDPE_Scantling')+'_'+project_date+(isSizing?'_Class_Rules':'_FEM_'+request.selection)+(zip?'.zip':'.pdf');
    const btn=$(zip?'export':'pdf'),old=btn.innerHTML;
    printing=true;refreshDesk();contents(btn,'Preparing…');
    try{
      const reply=await fetch('api/'+endpoint,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(request)});
      if(!reply.ok)throw Error((await reply.json()).error||'Export failed.');
      const blob=await reply.blob();
      if(blob.type!==(zip?'application/zip':'application/pdf'))throw Error('Unexpected export format.');
      download(blob,filename);tell((zip?'ZIP archive ready':'A4 report ready')+' · '+filename)
    }catch(e){tell(e.message)}finally{printing=false;btn.innerHTML=old;refreshDesk()}
  };
  $('pdf').onclick=()=>exportResult(false);
  $('export').onclick=()=>exportResult(true);
  function layout(target,fullscreen=true){
    if(!['normal','split','full','tab','closed'].includes(target))return;
    if(target==='full'&&pane==='full')target=previous;
    if(target==='full')previous=['split','normal'].includes(pane)?pane:'normal';
    pane=target;document.body.dataset.display=pane;
    show('folded',pane==='tab'||pane==='closed');
    contents($('showPane').querySelector('span'),pane==='closed'?'Reopen results':'Results · '+label(workspace));
    contents($('foldNote'),pane==='closed'?'Results are hidden. Inputs and saved files are unchanged.':'Select the tab to restore the view.');
    for(const b of document.querySelectorAll('[data-pane],[data-layout]')){
      b.setAttribute('aria-pressed',String((b.dataset.pane||b.dataset.layout)===target))
    }
    const expand=document.querySelector('[data-pane=full]');
    expand.title=target==='full'?'Restore previous view (Esc)':'Full-screen results';
    expand.setAttribute('aria-label',expand.title);
    if(target==='full'&&fullscreen){
      document.documentElement.requestFullscreen?.().catch(()=>tell('Expanded in this window. Press Esc to return.'))
    }else if(target!=='full'&&document.fullscreenElement){
      document.exitFullscreen().catch(()=>{})
    }
    if(fullscreen&&target!=='full')window.scrollTo(0,0);
    if(!isSizing&&inputs&&!['closed','tab'].includes(target))display()
  }
  window.restoreResults=()=>{if(pane==='tab'||pane==='closed')layout('normal')};
  document.addEventListener('fullscreenchange',()=>{if(!document.fullscreenElement&&pane==='full')layout(previous,false)});
  for(const b of document.querySelectorAll('[data-pane],[data-layout]'))b.onclick=()=>{
    if(windows.open)windows.close();layout(b.dataset.pane||b.dataset.layout)
  };
  $('showPane').onclick=()=>layout('normal');
  async function openWindowMenu(){
    notice('windowError','');windows.showModal();
    show('nativeMenu',false);contents($('windowStatus'),'Checking the local window…');
    try{
      windowState=await api('window');
      if(!windows.open)return;
      if(windowState.mode==='starting'){
        await new Promise(resolve=>setTimeout(resolve,450));windowState=await api('window');
      }
      show('nativeMenu',windowState.native);
      contents($('windowStatus'),windowState.native?'Windows desktop · '+windowState.mode:'Browser workspace');
      contents($('toBrowser').lastChild,windowState.native?' Move to browser tab':' Open new tab');
      contents($('nativeInfo'),windowState.native?'Move to your browser to continue in a regular tab. The dedicated window will close.':'Use the browser or operating system to minimize, maximize or snap this window. A new tab keeps a copy of the current case.');
      for(const b of document.querySelectorAll('[data-window]'))b.setAttribute('aria-pressed',String(b.dataset.window===windowState.mode))
    }catch(e){notice('windowError',e.message)}
  }
  $('windowOpen').onclick=openWindowMenu;
  $('dismissWindow').onclick=()=>windows.close();
  async function quit(){
    if(windows.open)windows.close();
    if(busy||printing||saving||loading)return tell('Finish or cancel the current operation before quitting.');
    const warning=dirty()?'Current changes have not been saved. Cancel and save to keep them. ':'';
    if(!await guard('Quit HDPE Scantling?',warning+'This stops the local application for all tabs in this session. Saved projects and completed analyses are kept.','Quit HDPE Scantling'))return;
    try{
      leaving=true;await api('quit',{confirm:true});
      show('goodbye',true);
      if(window.opener)window.close()
    }catch(e){leaving=false;tell(e.message)}
  }
  $('quitApp').onclick=quit;
  for(const b of document.querySelectorAll('[data-window]'))b.onclick=async()=>{
    const command=b.dataset.window;
    if(command==='quit')return quit();
    let popup=null;
    try{
      if(command==='tab'){
        if(!inputs||busy||fieldPending||printing||loading||saving)throw Error('Wait for a valid case before moving to another tab.');
        if(windowState.native)leaving=true;
        else{
          popup=window.open('about:blank','_blank');
          if(!popup)throw Error('Allow popups for this local page to open a new tab.')
        }
        const reply=await api('window',{command,workspace,state:capture()});
        if(reply.target){
          if(!popup)throw Error('The desktop window has changed. Open the window menu again.');
          popup.location.replace(new URL(reply.target,location.href).href)
        }else if(popup)popup.close();
        // A native WM_CLOSE may arrive just after the response.
        if(windowState.native)setTimeout(()=>{leaving=false},2500);
        else leaving=false
      }else await api('window',{command});
      windows.close()
    }catch(e){leaving=false;if(popup)popup.close();notice('windowError',e.message)}
  };
  document.addEventListener('keydown',e=>{
    if(document.querySelector('dialog[open]'))return;
    if(e.key==='Escape'&&pane==='full'){e.preventDefault();layout(previous);return}
    if(!(e.ctrlKey||e.metaKey)||e.altKey)return;
    const k=e.key.toLowerCase();
    if(k==='s'){e.preventDefault();editProject(e.shiftKey)}
    else if(k==='o'){e.preventDefault();openList()}
  });
  async function boot(){
    $('setup').disabled=true;
    try{
      initial=await api('start');
      let packet=null,warning='';
      try{packet=await getTransfer()}catch(e){warning=e.message}
      if(initial.running&&!packet){
        const a=await api(initial.running+'/input');
        await load({a,id:''});await track(initial.running)
      }else await load(packet);
      if(warning)error(warning)
    }catch(e){loading=false;error(e.message)}
  }
  // A camera or chart change need not mark the engineering inputs dirty.
  // Show whether that view is in the saved revision without an exit prompt.
  const viewChanged=()=>{if(meta.id&&!loading&&!saving)refreshDesk()};
  for(const event of ['click','change','pointerup','wheel','toggle']){
    document.querySelector('article').addEventListener(event,()=>requestAnimationFrame(viewChanged),{capture:true,passive:true})
  }
  boot()
})();
