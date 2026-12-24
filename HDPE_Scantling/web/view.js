"use strict";
// Orthographic inspection of a mirrored panel. Raw samples are preserved for probes.
// Linear triangle interpolation is used for display only. Through-thickness envelopes
// are plotted on the displaced midplane, not at a fictitious stress depth.
class PanelView{
  // Fields taken at the Gauss points nearest one face. They are not constant through the thickness.
  static FACE_ONLY=new Set(['sxx','syy','sxx_bottom','syy_bottom','txy']);
  constructor(el){
    this.canvas=el;this.el=id=>document.getElementById(id);
    this.ctx=el.getContext('2d',{alpha:false});
    this.scale='auto';this.mult=0;this.overlay=true;this.reset();
    new ResizeObserver(()=>this.draw()).observe(el);
    el.addEventListener('pointerdown',e=>{
      if(e.button!==0)return;
      this.drag=[e.clientX,e.clientY,this.az,this.elv];el.setPointerCapture(e.pointerId);this.hide();
    });
    el.addEventListener('pointermove',e=>{
      if(!this.drag){this.probe(e);return}
      if(this.plan||this.section)return;
      this.az=this.drag[2]+(e.clientX-this.drag[0])*.009;
      this.elv=clamp(this.drag[3]+(e.clientY-this.drag[1])*.007,.23,1.56);
      this.schedule();
    });
    ['pointerup','pointercancel','lostpointercapture'].forEach(ev=>el.addEventListener(ev,()=>this.drag=null));
    el.addEventListener('pointerleave',()=>this.hide());
    el.addEventListener('wheel',e=>{
      if(this.section)return;e.preventDefault();this.zoom=clamp(this.zoom*Math.exp(-e.deltaY*.0012),.55,3.8);this.schedule();
    },{passive:false});
  }
  hide(){this.el('probe').hidden=true}
  reset(plan=false){this.zoom=1;this.plan=plan;this.az=plan?0:-.47;this.elv=plan?PI/2:.73;this.draw()}
  update(a,r,m,k){this.a=a;this.result=r;this.data=m;this.key=k;this.draw()}
  schedule(){if(!this.frame)this.frame=requestAnimationFrame(()=>{this.frame=null;this.draw()})}
  probe(e){
    if(!this.samples||!this.field)return;
    const rect=this.canvas.getBoundingClientRect(),x=e.clientX-rect.left,y=e.clientY-rect.top;
    let nearest=null,dist=32**2;
    for(const s of this.samples){
      let d=(s[0]-x)**2+(s[1]-y)**2;
      if(d<dist){dist=d;nearest=s}
    }
    if(!nearest)return this.hide();
    const tip=this.el('probe');
    tip.textContent=this.field.label+'  '+notation(nearest[4])+' '+this.field.unit+'\nX '+notation(nearest[2])+'   Y '+notation(nearest[3])+' mm';
    tip.hidden=false;
    tip.style.left=clamp(x+12,2,rect.width-tip.offsetWidth-5)+'px';
    tip.style.top=clamp(y-57,4,rect.height-tip.offsetHeight-3)+'px';
  }
  // Render the current view off screen at a print size. 400 CSS px correspond to 89 mm, so the
  // 11 px labels print at about 7 pt. Returns a canvas of widthMm at dpi; the screen is redrawn after.
  figure(widthMm,dpi=600,aspect=.62){
    const w=Math.round(400*widthMm/89),h=Math.round(w*aspect),pixels=Math.round(widthMm/25.4*dpi);
    const sheet=document.createElement('canvas'),screen=[this.canvas,this.ctx];
    this.canvas=sheet;this.ctx=sheet.getContext('2d',{alpha:false});this.frame={w,h,d:pixels/w};
    try{this.draw()}
    finally{[this.canvas,this.ctx]=screen;this.frame=null;this.draw()}
    return PanelView.trimmed(sheet,Math.round(7*pixels/w))
  }
  // Remove blank rows above and below the drawing, keeping a small margin. The width stays exact.
  static trimmed(sheet,margin){
    const W=sheet.width,H=sheet.height,px=new Uint32Array(sheet.getContext('2d').getImageData(0,0,W,H).data.buffer);
    const blank=y=>{for(let i=y*W,end=i+W;i<end;i++)if(px[i]!==0xFFFFFFFF)return false;return true};
    let top=0,bottom=H-1;
    while(top<bottom&&blank(top))top++;
    while(bottom>top&&blank(bottom))bottom--;
    top=Math.max(0,top-margin);bottom=Math.min(H-1,bottom+margin);
    const out=document.createElement('canvas');out.width=W;out.height=bottom-top+1;
    out.getContext('2d').drawImage(sheet,0,-top);
    return out
  }
  draw(){
    this.hide();this.samples=[];this.field=null;
    // A figure export supplies its own size and pixel density (see figure()).
    const c=this.canvas,ctx=this.ctx,frame=this.frame,w=frame?frame.w:c.clientWidth,h=frame?frame.h:c.clientHeight;
    if(!w||!h)return;
    const d=frame?frame.d:Math.min(2,Math.max(1,window.devicePixelRatio)),W=c.width=Math.round(w*d),H=c.height=Math.round(h*d);
    // White paper for a printed figure, the workspace tint on screen.
    const paper=frame?'#ffffff':'#f8f8f8';
    ctx.scale(d,d);ctx.fillStyle=paper;ctx.fillRect(0,0,w+1,h+1);   // +1 covers a rounded-up last pixel row
    const line=(points,col,width=1,fill=null)=>{
      ctx.beginPath();points.forEach(([x,y],i)=>i?ctx.lineTo(x,y):ctx.moveTo(x,y));
      if(fill){ctx.closePath();ctx.fillStyle=fill;ctx.fill()}
      if(width){ctx.lineWidth=width;ctx.strokeStyle=col;ctx.stroke()}
    };
    const text=(s,x,y,align='left',size=11,color='#444444',bold=false)=>{
      ctx.fillStyle=color;ctx.font=(bold?'600 ':'')+size+'px "Segoe UI", Arial, sans-serif';ctx.textAlign=align;ctx.textBaseline='middle';ctx.fillText(s,x,y)
    };
    const a=this.a,m=this.data,r=this.result,small=w<520;
    if(!a){text('Enter valid panel dimensions to preview the mesh.',w/2,h/2,'center',small?11:14);return}
    const L=a.length_mm,B=a.width_mm,t=a.thickness_mm;
    const f=this.field=m?.fields[this.key],isGP=f?.grid==='gauss',g=m?.grids.nodes||{
      x:Array.from({length:2*r.nx+1},(_,i)=>L*(i/r.nx-1)/2),
      y:Array.from({length:2*r.ny+1},(_,i)=>B*(i/r.ny-1)/2)
    };
    const def=m?.fields.w,peak=Math.max(Math.abs(def?.max||0),Math.abs(def?.min||0));
    const auto=peak?clamp(.142*B/peak,.01,500):1;
    const mult=(!f||this.plan)?0:this.scale==='auto'?auto:Number(this.scale);
    this.mult=mult;
    if(f&&this.section){
      const samples=def.values[(g.y.length-1)/2],left=small?23:62,mid=w/2;
      const zero=Math.max(0,def.max*mult),neg=Math.min(0,def.min*mult);
      const px=Math.min((w-2*left)/L,(h-175)/(zero-neg+t));
      const base=h*.52-px*(zero+neg)*.5;
      const x0=mid-L*px/2,x1=mid+L*px/2;
      const lookup=u=>'rgb('+maps[0][Math.round(511*clamp((u-def.min)/(def.max-def.min||1),0,1))]+')';
      const pts=g.x.map((x,i)=>[mid+px*x,base+mult*px*samples[i]]);
      const half=t*px/2;
      for(let j=1;j<pts.length;j++){
        const [x,y]=pts[j-1],[u,v]=pts[j];
        const gradient=ctx.createLinearGradient(x,0,u,0);
        gradient.addColorStop(0,lookup(samples[j-1]));gradient.addColorStop(1,lookup(samples[j]));
        line([[x,y-half],[u,v-half],[u,v+half],[x,y+half]],gradient,.9,gradient);
      }
      line(pts.map(([x,y])=>[x,y-half]),'#2a2a2a',.9);
      line(pts.map(([x,y])=>[x,y+half]),'#2a2a2a',.9);
      for(let i=0;i<pts.length;i++){
        const [x,y]=pts[i];
        if(this.overlay)line([[x,y-half],[x,y+half]],'#161616aa',.7);
        this.samples.push([x,y,g.x[i],0,samples[i]]);
      }
      if(this.overlay)for(let k=1;k<r.nz;k++)line(pts.map(([x,y])=>[x,y-half+2*k*half/r.nz]),'#20202080',.55);
      ctx.setLineDash([5,4]);line([[x0-6,base],[x1+6,base]],'#242424',1.25);ctx.setLineDash([]);
      const centre=samples[(samples.length-1)/2],height=pts[(pts.length-1)/2][1]+half;
      line([[mid,height],[mid,height+19]],'#252525',1);
      text('w = '+notation(centre)+' mm',mid,height+33,'center',13,'#161616',true);
      text('X = '+notation(-L/2),x0,base-half-16,'left',11,'#484848');
      text('X = '+notation(L/2)+' mm',x1,base-half-16,'right',11,'#484848');
      const ly=h-48;
      const grad=ctx.createLinearGradient(x0,0,x1,0);
      for(let i=0;i<=10;i++)grad.addColorStop(i/10,lookup(def.min+(def.max-def.min)*i/10));
      ctx.fillStyle=grad;ctx.fillRect(x0,ly,x1-x0,7);
      text(notation(def.min)+' mm',x0,ly-12,'left',11,'#555');
      text(notation(def.max)+' mm',x1,ly-12,'right',11,'#555');
      return
    }

    const co=Math.cos(this.az),si=Math.sin(this.az),se=Math.sin(this.elv),ce=Math.cos(this.elv);
    const right=f?(small?66:109):0,space=w-right;
    const dx=Math.abs(co)*L+Math.abs(si)*B,dy=(Math.abs(si)*L+Math.abs(co)*B)*se;
    let zmin=0,zmax=0;
    function projection(x,y,z){
      const q=si*x+co*y;
      return [co*x-si*y,-se*q-ce*z,-ce*q+se*z]
    }
    let raw=g.y.map((y,j)=>g.x.map((x,i)=>{
      let z=-(def?.values[j][i]||0)*mult;
      const p=projection(x,y,z);zmin=Math.min(zmin,p[1]);zmax=Math.max(zmax,p[1]+ce*t);
      return p;
    }));
    const ratio=this.zoom*Math.min((space-(small?14:65))/dx,(h-(small?88:59))/(zmax-zmin||dy));
    const cx=space/2+(small?1:13),cy=h/2+(small?8:4)-(zmin+zmax)*ratio/2;
    const xy=p=>[cx+p[0]*ratio,cy+p[1]*ratio,p[2]];
    const mesh=raw.map(row=>row.map(xy)),nx=g.x.length-1,ny=g.y.length-1;
    const sides=[mesh[0],mesh[ny],mesh.map(row=>row[0]),mesh.map(row=>row[nx])];
    if(!this.plan){
      // Edge faces take the colour of the map at the plate edge when the field has one value per
      // plan position (midplane displacement, through-thickness maxima, bending resultants).
      // Fields sampled at one face only keep neutral edges: their value changes through the thickness.
      const tinted=f&&!PanelView.FACE_ONLY.has(this.key);
      let edgeColour=null;
      if(tinted){
        let lo=f.min,hi=f.max;
        const bipolar=!!(f.signed&&lo<0&&hi>0),col=maps[+bipolar];
        if(bipolar){hi=Math.max(-lo,hi);lo=-hi}
        const span=hi-lo||1,grid=m.grids[f.grid],V=f.values,last=V.length-1,end=V[0].length-1;
        const at=(axis,samples,u)=>{          // linear interpolation along one edge, held at the ends
          let i=1;while(i<axis.length-1&&axis[i]<u)i++;
          const w=clamp((u-axis[i-1])/(axis[i]-axis[i-1]||1),0,1);
          return (1-w)*samples[i-1]+w*samples[i]
        };
        const column=n=>V.map(row=>row[n]);
        const edges=[g.x.map(x=>at(grid.x,V[0],x)),g.x.map(x=>at(grid.x,V[last],x)),
                     g.y.map(y=>at(grid.y,column(0),y)),g.y.map(y=>at(grid.y,column(end),y))];
        edgeColour=(k,i)=>'rgb('+col[clamp(Math.round(511*(edges[k][i]-lo)/span),0,511)]+')';
      }
      sides.forEach((s,k)=>{
        if((k===0&&co<0)||(k===1&&co>=0)||(k===2&&si<0)||(k===3&&si>=0))return;
        const z=ce*t*ratio,down=p=>[p[0],p[1]+z];
        const outline=[...s,...s.slice().reverse().map(down)];
        if(tinted){
          for(let i=1;i<s.length;i++){
            const p=s[i-1],q=s[i],blend=ctx.createLinearGradient(p[0],p[1],q[0],q[1]);
            blend.addColorStop(0,edgeColour(k,i-1));blend.addColorStop(1,edgeColour(k,i));
            line([p,q,down(q),down(p)],blend,.6,blend)
          }
          // The two end faces are a little darker, as with the neutral edges, so the solid still reads as a solid.
          if(k>=2)line(outline,null,0,'#00000024');
          line([...outline,outline[0]],'#252a31',.8)
        }
        else line(outline,'#252a31',.8,k>=2?'#525961':'#949aa0');
        if(!f||this.overlay){
          for(const p of s)line([p,down(p)],'#21252aa3',.65);
          for(let l=1;l<r.nz;l++)line(s.map(p=>[p[0],p[1]+z*l/r.nz]),'#21252a99',.5)
        }
      });
    }
    line([mesh[0][0],mesh[0][nx],mesh[ny][nx],mesh[ny][0]],'#555555',.8,f?'#e6e6e6':'#e4e6ea');
    if(f){
      let lo=f.min,hi=f.max;
      const bipolar=!!(f.signed&&lo<0&&hi>0),col=maps[+bipolar];
      if(bipolar){hi=Math.max(-lo,hi);lo=-hi}
      const span=hi-lo||1;
      const image=ctx.getImageData(0,0,W,H),buf=image.data,depth=new Float32Array(W*H).fill(-Infinity);
      function tri(a,b,c){
        const x0=Math.max(0,Math.floor(Math.min(a.x,b.x,c.x))),x1=Math.min(W-1,Math.ceil(Math.max(a.x,b.x,c.x)));
        const y0=Math.max(0,Math.floor(Math.min(a.y,b.y,c.y))),y1=Math.min(H-1,Math.ceil(Math.max(a.y,b.y,c.y)));
        const ax=a.x-c.x,ay=a.y-c.y,bx=b.x-c.x,by=b.y-c.y,det=ax*by-bx*ay;
        if(Math.abs(det)<1e-10)return;
        for(let y=y0;y<=y1;y++)for(let x=x0;x<=x1;x++){
          const ex=x+.5-c.x,ey=y+.5-c.y,u=(by*ex-bx*ey)/det,v=(ax*ey-ay*ex)/det,l=1-u-v;
          if(u< -1e-6||v< -1e-6||l< -1e-6)continue;
          const k=y*W+x,z=u*a.z+v*b.z+l*c.z;
          if(depth[k]>z)continue;
          depth[k]=z;
          const rgb=col[clamp(Math.round(511*(u*a.v+v*b.v+l*c.v-lo)/span),0,511)];
          const idx=4*k;buf[idx]=rgb[0];buf[idx+1]=rgb[1];buf[idx+2]=rgb[2];buf[idx+3]=255;
        }
      }
      const grid=m.grids[f.grid];
      const samples=grid.y.map((y,j)=>grid.x.map((x,i)=>{
        let p;
        if(!isGP)p=mesh[j][i];
        else{
          const xx=clamp(nx*(x/L+.5),0,nx),yy=clamp(ny*(y/B+.5),0,ny);
          let u=Math.min(nx-1,Math.floor(xx)),v=Math.min(ny-1,Math.floor(yy)),tx=xx-u,ty=yy-v;
          const z=def.values;
          const zz=(1-ty)*((1-tx)*z[v][u]+tx*z[v][u+1])+ty*((1-tx)*z[v+1][u]+tx*z[v+1][u+1]);
          p=xy(projection(x,y,-zz*mult));
        }
        let value=f.values[j][i];
        this.samples.push([p[0],p[1],x,y,value]);
        return {x:p[0]*d,y:p[1]*d,z:p[2],v:value};
      }));
      for(let j=1;j<samples.length;j++)for(let i=1;i<samples[j].length;i++){
        const a=samples[j-1][i-1],b=samples[j-1][i],c=samples[j][i],e=samples[j][i-1];
        tri(a,b,c);tri(a,c,e)
      }
      ctx.putImageData(image,0,0);
      this.samples=this.samples.filter(s=>{
        let i=Math.floor(s[0]*d),j=Math.floor(s[1]*d);
        return i>=0&&i<W&&j>=0&&j<H&&depth[j*W+i]>-Infinity||(!isGP&&i>=0&&i<W&&j>=0&&j<H);
      });
    }
    if(this.overlay||!f){
      let color=f?'#0825428a':'#50565e';
      for(const row of mesh)line(row,color,.74);
      for(let i=0;i<=nx;i++)line(mesh.map(row=>row[i]),color,.74)
    }
    sides.forEach(s=>line(s,'#1c425d',1));
    if(f){
      let lo=f.min,hi=f.max;
      const bipolar=!!(f.signed&&lo<0&&hi>0),col=maps[+bipolar];
      if(bipolar){hi=Math.max(-lo,hi);lo=-hi}
      const left=w-right+(small?0:18),barH=Math.min(260,h-110),top=(h-barH)/2+4,bw=small?10:14;
      ctx.fillStyle=paper+'ee';ctx.fillRect(left-7,top-33,w-left+7,barH+57);
      text(f.unit,left,top-19,'left',12,'#242424',true);
      for(let j=0;j<barH;j++){
        ctx.fillStyle='rgb('+col[Math.round(511*(1-j/(barH-1)))].join(',')+')';
        ctx.fillRect(left,top+j,bw,1.1);
      }
      for(let i=0;i<=6;i++){
        const y=top+barH*i/6;
        line([[left+bw+1,y],[left+bw+4,y]],'#777777',.8);
        let v=hi-(hi-lo)*i/6;
        text(Math.abs(v)<=Math.max(Math.abs(lo),Math.abs(hi))*1e-12?'0':notation(v),left+bw+7,y,'left',small?9:11);
      }
    }
    const s=small?21:27,X=small?32:49,Y=h-(small?32:44);
    if(frame&&this.plan){
      // In a printed plan view the corner triad would sit on the plate. Label the two edges instead.
      const xs=mesh.flat().map(p=>p[0]),ys=mesh.flat().map(p=>p[1]);
      const x0=Math.min(...xs),x1=Math.max(...xs),y0=Math.min(...ys),y1=Math.max(...ys);
      text(co>=0?'X →':'← X',(x0+x1)/2,y1+15,'center',11,'#bc4b39',true);
      text(co*se>=0?'Y ↑':'Y ↓',x0-19,(y0+y1)/2,'center',11,'#007d71',true);
      return
    }
    [[co,-si*se,'X','#bc4b39'],[-si,-co*se,'Y','#007d71'],[0,-ce,'Z','#2365a5']].forEach(([u,v,label,color],i)=>{
      if(i===2&&this.plan)return;
      line([[X,Y],[X+s*u,Y+s*v]],color,1.8);
      text(label,X+(s+9)*u,Y+(s+9)*v,'center',11,color,true)
    });
  }
}
