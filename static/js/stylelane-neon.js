'use strict';
document.addEventListener('DOMContentLoaded',()=>{
 const reduce=window.matchMedia('(prefers-reduced-motion: reduce)').matches;
 const tabs=Array.from(document.querySelectorAll('[data-nl-tab]'));
 const panels=Array.from(document.querySelectorAll('[data-nl-panel]'));
 function choose(tab,focus=false){
   tabs.forEach(t=>{const selected=t===tab;t.setAttribute('aria-selected',String(selected));t.tabIndex=selected?0:-1;});
   panels.forEach(p=>{p.hidden=p.dataset.nlPanel!==tab.dataset.nlTab;});
   if(focus)tab.focus();
 }
 tabs.forEach((tab,i)=>{
   tab.addEventListener('click',()=>choose(tab));
   tab.addEventListener('keydown',event=>{
     let next;
     if(event.key==='ArrowRight')next=(i+1)%tabs.length;
     else if(event.key==='ArrowLeft')next=(i+tabs.length-1)%tabs.length;
     else if(event.key==='Home')next=0;
     else if(event.key==='End')next=tabs.length-1;
     else return;
     event.preventDefault();choose(tabs[next],true);
   });
 });
 if(reduce)return;
 if(matchMedia('(pointer:fine)').matches){
   document.querySelectorAll('[data-nl-spotlight],[data-nl-hover]').forEach(el=>{
     el.addEventListener('pointermove',event=>{
       const r=el.getBoundingClientRect(),prefix=el.hasAttribute('data-nl-spotlight')?'m':'h';
       el.style.setProperty('--'+prefix+'x',(event.clientX-r.left)+'px');el.style.setProperty('--'+prefix+'y',(event.clientY-r.top)+'px');
     },{passive:true});
   });
   const scene=document.querySelector('[data-nl-tilt]');
   if(scene){
     scene.addEventListener('pointermove',event=>{
       const r=scene.getBoundingClientRect();
       scene.style.setProperty('--rx',((.5-(event.clientY-r.top)/r.height)*15).toFixed(2)+'deg');
       scene.style.setProperty('--ry',(((event.clientX-r.left)/r.width-.5)*20).toFixed(2)+'deg');
     },{passive:true});
     scene.addEventListener('pointerleave',()=>{scene.style.setProperty('--rx','0deg');scene.style.setProperty('--ry','0deg')});
   }
 }
 const canvas=document.querySelector('.nl-stars');
 if(!canvas)return;
 const ctx=canvas.getContext('2d');if(!ctx)return;
 let w,h,dpr,points=[],frame=0,active=true, motionPaused=false;
 function resize(){
   const r=canvas.getBoundingClientRect();w=r.width;h=r.height;dpr=Math.min(2,window.devicePixelRatio||1);
   canvas.width=Math.ceil(w*dpr);canvas.height=Math.ceil(h*dpr);ctx.setTransform(dpr,0,0,dpr,0,0);
   const count=Math.min(75,Math.round(w*h/11500));
   points=Array.from({length:count},()=>({x:Math.random()*w,y:Math.random()*h,r:.4+Math.random()*1.3,phase:Math.random()*6.28,drift:.08+Math.random()*.12}));
 }
 function draw(time){
   frame=0;if(!active||motionPaused||document.hidden)return;
   ctx.clearRect(0,0,w,h);
   points.forEach(p=>{
     const alpha=.22+.36*(.5+.5*Math.sin(time/1200+p.phase));
     ctx.fillStyle='rgba(124,225,255,'+alpha+')';ctx.beginPath();ctx.arc(p.x,(p.y+time*p.drift*.025)%Math.max(h,1),p.r,0,Math.PI*2);ctx.fill();
   });
   frame=requestAnimationFrame(draw);
 }
 function resume(){if(active&&!motionPaused&&!document.hidden&&!frame)frame=requestAnimationFrame(draw)}
 function pause(){if(frame){cancelAnimationFrame(frame);frame=0}}
 resize();window.addEventListener('resize',resize,{passive:true});
 if('IntersectionObserver' in window)new IntersectionObserver(entries=>{active=entries[0].isIntersecting;if(active)resume();else pause()},{threshold:0}).observe(canvas);
 document.addEventListener('visibilitychange',()=>document.hidden?pause():resume());
 document.addEventListener('sg-motion-change',event=>{motionPaused=Boolean(event.detail.paused);motionPaused?pause():resume()});
 resume();
});
