'use strict';
document.addEventListener('DOMContentLoaded',()=>{
 const reduced=window.matchMedia('(prefers-reduced-motion: reduce)');
 if(reduced.matches)return;
 const scene=document.querySelector('[data-cm-tilt]');
 if(scene && matchMedia('(pointer:fine)').matches){
   scene.addEventListener('pointermove',e=>{
     const r=scene.getBoundingClientRect();
     scene.style.setProperty('--rx',((.5-(e.clientY-r.top)/r.height)*10).toFixed(2)+'deg');
     scene.style.setProperty('--ry',(((e.clientX-r.left)/r.width-.5)*14).toFixed(2)+'deg');
   },{passive:true});
   scene.addEventListener('pointerleave',()=>{scene.style.setProperty('--rx','0deg');scene.style.setProperty('--ry','0deg')});
 }
 if('IntersectionObserver' in window){
   document.documentElement.classList.add('cm-reveal-ready');
   const io=new IntersectionObserver(entries=>entries.forEach(entry=>{
     if(entry.isIntersecting){entry.target.classList.add('cm-visible');io.unobserve(entry.target)}
   }),{threshold:.12});
   document.querySelectorAll('[data-cm-reveal]').forEach(el=>io.observe(el));
 }
 // Animate actual dashboard totals only; never create or change stock data.
 document.querySelectorAll('[data-cm-count]').forEach(el=>{
   const original=el.textContent.trim();if(!/^\d+$/.test(original))return;
   const total=Number(original);if(!Number.isSafeInteger(total)||total===0)return;
   const start=performance.now(), duration=850;
   el.setAttribute('aria-label',original);
   const tick=now=>{const t=Math.min(1,(now-start)/duration);el.textContent=t===1?original:String(Math.round(total*(1-Math.pow(1-t,3))));if(t<1)requestAnimationFrame(tick)};
   requestAnimationFrame(tick);
 });
});
