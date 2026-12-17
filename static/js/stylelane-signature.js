'use strict';
document.addEventListener('DOMContentLoaded',()=>{
 const root=document.documentElement,button=document.querySelector('[data-sg-motion]'),play=document.querySelector('[data-sg-play]');
 const prefers=matchMedia('(prefers-reduced-motion: reduce)');
 const tabs=Array.from(document.querySelectorAll('[data-nl-tab]'));
 let paused=prefers.matches,tour=0,requested=false,frame=0;
 function setTour(on){
   requested=on;
   if(tour){clearInterval(tour);tour=0;}
   if(play){play.setAttribute('aria-pressed',String(on));play.innerHTML=on?'<span aria-hidden="true">Ⅱ</span> Pause tour':'<span aria-hidden="true">▷</span> Play tour';}
   if(on&&!paused&&!document.hidden){
     tour=setInterval(()=>{
       const selected=tabs.findIndex(t=>t.getAttribute('aria-selected')==='true');
       if(tabs.length)tabs[(selected+1)%tabs.length].click();
     },2900);
   }
 }
 function setPause(value){
   paused=value;root.classList.toggle('sg-motion-paused',paused);
   if(button){
     button.setAttribute('aria-pressed',String(paused));
     button.setAttribute('aria-label',paused?'Resume animations':'Pause animations');
     button.querySelector('span:first-child').textContent=paused?'▷':'Ⅱ';
     button.querySelector('.sg-motion-label').textContent=paused?'Resume motion':'Pause motion';
   }
   if(paused){setTour(false);}else if(requested){setTour(true);}
   // Tell the star renderer to stop or resume its requestAnimationFrame loop.
   document.dispatchEvent(new CustomEvent('sg-motion-change',{detail:{paused}}));
 }
 if(button){button.addEventListener('click',()=>setPause(!paused));}
 if(play)play.addEventListener('click',()=>{if(paused)setPause(false);setTour(!requested);});
 document.addEventListener('visibilitychange',()=>{if(requested)setTour(true);});
 prefers.addEventListener?.('change',event=>setPause(event.matches));
 const progress=document.querySelector('.sg-progress i');
 if(progress){
   const update=()=>{frame=0;const max=root.scrollHeight-innerHeight;progress.style.transform='scaleX('+(max>0?Math.min(1,Math.max(0,scrollY/max)):0)+')';};
   addEventListener('scroll',()=>{if(!frame)frame=requestAnimationFrame(update);},{passive:true});update();
 }
 setPause(paused);
});
