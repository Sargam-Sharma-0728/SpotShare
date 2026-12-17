(()=>{'use strict';
 const $=(selector,root=document)=>root.querySelector(selector);
 const csrf=()=>{const m=document.cookie.match(/csrftoken=([^;]+)/);return m?decodeURIComponent(m[1]):''};
 window.handleImageError=function handleImageError(img){
  try{
   if(!img||img.dataset.fallbackApplied==='true')return;
   img.dataset.fallbackApplied='true';
   const requested=String(img.dataset.fallback||img.dataset.category||'parking').toLowerCase();
   const safe=['parking','storage','equipment','room','flat'].includes(requested)?requested:'parking';
   img.src='/static/img/placeholders/'+safe+'.svg';
  }catch(_error){}
 };
 document.addEventListener('error',event=>{
  try{const img=event.target;if(img&&String(img.tagName).toLowerCase()==='img')window.handleImageError(img)}catch(_error){}
 },true);
 const S=window.SpotShare={
  $,csrf,
  async api(url,opts={}){const headers={'Accept':'application/json',...(opts.headers||{})};if(opts.method&&opts.method!=='GET'){headers['Content-Type']='application/json';headers['X-CSRFToken']=csrf()}const res=await fetch(url,{credentials:'same-origin',...opts,headers});if(!res.ok){let msg=`Request failed (${res.status})`;try{const d=await res.json();msg=d.detail||JSON.stringify(d)}catch(_error){}throw Error(msg)}return res.status===204?null:res.json()},
  esc(v){return String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))},
  money(v){const amount=Number(v||0);const whole=Number.isFinite(amount)&&Number.isInteger(amount);return '\u20B9'+(Number.isFinite(amount)?amount:0).toLocaleString('en-IN',{minimumFractionDigits:whole?0:2,maximumFractionDigits:whole?0:2})},
  address(x){const address=String(x.address||'').trim().replace(/,+$/,'').trim(),city=String(x.city||'').trim();return city&&address.toLowerCase().endsWith(city.toLowerCase())?address.slice(0,-city.length).replace(/,+$/,'').trim():address},
  card(x){
   const app=window.SpotShare;
   const high=Number(x.current_price)>Number(x.base_price)*1.05,deal=Number(x.current_price)<Number(x.base_price)*.95;
   const badge=high?'<span class="badge high">High demand</span>':deal?'<span class="badge">Great deal</span>':'';
   const fallback=x.category==='rooms'?(x.property_type==='flat'?'flat':'room'):(['parking','storage','equipment'].includes(x.category)?x.category:'parking');
   const image=app.esc(x.image_url||('/static/img/placeholders/'+fallback+'.svg'));
   const roomFacts=x.category==='rooms'?`<div class="listing-area">${x.bedrooms||'Studio'} BHK \u00B7 ${x.bathrooms||0} bath \u00B7 ${x.area_sqft||'\u2014'} sq ft \u00B7 ${app.esc(x.furnishing||'')}</div><div class="listing-area">${(x.amenities||[]).map(a=>app.esc(a)).join(' \u00B7 ')}</div>`:'';
   return `<article class="glass listing-card"><a href="/listings/${app.esc(x.id)}/"><div class="listing-image"><img loading="lazy" decoding="async" src="${image}" data-fallback="${fallback}" alt="${app.esc(x.title)}"><span class="category-tag">${app.esc(x.category)}</span></div><div class="listing-body"><h3>${app.esc(x.title)}</h3><div class="listing-area">${app.esc(app.address(x)||x.city)}${app.address(x)?', ':''}${app.esc(x.city)}</div>${roomFacts}<div class="price-row"><strong>${app.money(x.current_price)}</strong><small>/ ${app.esc(x.price_unit)}</small></div><div>${badge}</div><div class="was-price">was ${app.money(x.base_price)}</div><span class="card-link">View space \u2192</span></div></a></article>`;
  },
  renderCards(rows){const app=window.SpotShare;return (rows||[]).map(item=>{try{return app.card(item)}catch(_error){return '<article class="glass error-state">This listing could not be displayed.</article>'}}).join('')}
 };
 async function home(){const root=$('#featured-listings');if(!root)return;try{const d=await S.api('/api/listings/?page_size=4'),rows=d.results||d;root.innerHTML=S.renderCards(rows)||'<div class="empty-state">No featured spaces yet.</div>';const first=rows[0];if(first){$('#hero-price').textContent=S.money(first.current_price);$('#hero-title').textContent=first.title}}catch(e){root.innerHTML=`<div class="error-state">Unable to load spaces. ${S.esc(e.message)}</div>`}}
 function explore(){const root=$('#explore-listings');if(!root)return;const params=new URLSearchParams(location.search);for(const key of ['q','city','min_price','max_price']){const el=$('#filter-'+({min_price:'min',max_price:'max'}[key]||key));if(el)el.value=params.get(key)||''}let category=params.get('category')||'';if($('#room-filters'))$('#room-filters').hidden=category!=='rooms';if($('#filter-property_type'))$('#filter-property_type').value=params.get('property_type')||'';if($('#filter-bedrooms'))$('#filter-bedrooms').value=params.get('bedrooms')||'';document.querySelectorAll('.chip').forEach(x=>x.classList.toggle('active',x.dataset.category===category));$('#filter-sort').value=params.get('ordering')||'-created_at';
  function updateUrl(page=1){const p=new URLSearchParams();for(const [key,id] of [['q','q'],['city','city'],['min_price','min'],['max_price','max']])if($('#filter-'+id).value)p.set(key,$('#filter-'+id).value);if(category)p.set('category',category);if(category==='rooms'){if($('#filter-property_type').value)p.set('property_type',$('#filter-property_type').value);if($('#filter-bedrooms').value)p.set('bedrooms',$('#filter-bedrooms').value)}p.set('ordering',$('#filter-sort').value);if(page>1)p.set('page',page);history.replaceState(null,'','?'+p);load(page)}
  async function load(page=1){root.innerHTML='<div class="skeleton"></div><div class="skeleton"></div>';const p=new URLSearchParams(location.search);p.set('page',page);try{const d=await S.api('/api/listings/?'+p),rows=d.results||d;$('#result-count').textContent=`${d.count??rows.length} spaces found`;root.innerHTML=S.renderCards(rows)||'<div class="empty-state">No spaces match these filters. Try changing your search.</div>';const pg=$('#pagination');pg.innerHTML='';if(d.previous){const b=document.createElement('button');b.textContent='\u2190 Previous';b.onclick=()=>updateUrl(Math.max(1,page-1));pg.append(b)}if(d.next){const b=document.createElement('button');b.textContent='Next \u2192';b.onclick=()=>updateUrl(page+1);pg.append(b)}}catch(e){root.innerHTML=`<div class="error-state">Could not load spaces. ${S.esc(e.message)}</div>`}}
  document.querySelectorAll('.chip').forEach(b=>b.onclick=()=>{category=b.dataset.category;if($('#room-filters'))$('#room-filters').hidden=category!=='rooms';document.querySelectorAll('.chip').forEach(x=>x.classList.toggle('active',x===b));updateUrl()});$('#filter-sort').onchange=()=>updateUrl();if($('#filter-property_type'))$('#filter-property_type').onchange=()=>updateUrl();if($('#filter-bedrooms'))$('#filter-bedrooms').oninput=()=>updateUrl();$('#filter-reset').onclick=()=>{category='';document.querySelectorAll('.chip').forEach((x,i)=>x.classList.toggle('active',i===0));['q','city','min','max'].forEach(x=>$('#filter-'+x).value='');if($('#filter-property_type'))$('#filter-property_type').value='';if($('#filter-bedrooms'))$('#filter-bedrooms').value='';if($('#room-filters'))$('#room-filters').hidden=true;$('#filter-sort').value='-created_at';history.replaceState(null,'','/explore/');load()};let timer;['q','city','min','max'].forEach(k=>$('#filter-'+k).addEventListener('input',()=>{clearTimeout(timer);timer=setTimeout(()=>updateUrl(),300)}));load(Number(params.get('page')||1))}
 document.addEventListener('DOMContentLoaded',()=>{home();explore();document.querySelectorAll('[data-copy]').forEach(b=>b.onclick=async()=>{try{await navigator.clipboard.writeText($(b.dataset.copy).textContent);b.textContent='Copied!'}catch(_error){}})});
})();
