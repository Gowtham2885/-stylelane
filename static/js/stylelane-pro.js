'use strict';
document.addEventListener('DOMContentLoaded',()=>{
  const search=document.querySelector('[data-search]');
  const select=document.querySelector('[data-category]');
  const items=Array.from(document.querySelectorAll('[data-filter-item]'));
  const count=document.querySelector('[data-result-count]');
  const empty=document.querySelector('[data-no-results]');
  if(search||select){
    const filter=()=>{
      const query=(search?.value||'').trim().toLowerCase();
      const cat=select?.value||'';
      let visible=0;
      items.forEach(el=>{
        const match=(!cat||el.dataset.category===cat)&&(!query||(el.dataset.searchText||'').toLowerCase().includes(query));
        el.hidden=!match;
        if(match) visible++;
      });
      if(count) count.textContent=visible+' of '+items.length+' products';
      if(empty) empty.hidden=visible>0||items.length===0;
    };
    search?.addEventListener('input',filter);select?.addEventListener('change',filter);filter();
  }
  document.querySelectorAll('[data-password]').forEach(btn=>btn.addEventListener('click',()=>{
    const field=document.getElementById(btn.dataset.password);
    if(!field)return;
    const showing=field.type==='password';field.type=showing?'text':'password';btn.textContent=showing?'Hide':'Show';btn.setAttribute('aria-label',showing?'Hide password':'Show password');
  }));
  const menu=document.querySelector('.sl-menu-toggle');
  if(menu)menu.addEventListener('click',()=>{const opened=menu.closest('.sidebar').classList.toggle('sl-open');menu.setAttribute('aria-expanded',String(opened));});
});
