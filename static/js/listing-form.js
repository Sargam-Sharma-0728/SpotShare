(()=>{
 const S=window.SpotShare;
 document.addEventListener('DOMContentLoaded',async()=>{
  const form=S.$('#listing-form'); if(!form)return;
  const id=form.dataset.listingId;
  const fields=['title','category','description','address','city','latitude','longitude','capacity','amenities','image_url','base_price','min_price','max_price','price_unit','property_type','bedrooms','bathrooms','area_sqft','furnishing'];
  const roomFields=S.$('#room-fields'),suggestion=S.$('#suggested-price strong'),lines=S.$('#suggestion-lines'),use=S.$('#use-suggestion'); let latest=null,timer;
  const isRooms=()=>form.elements.category.value==='rooms';
  function toggle(){roomFields.hidden=!isRooms();if(isRooms())form.elements.price_unit.value='month';}
  function fill(x){for(const k of fields){const el=form.elements[k];if(!el)continue;el.value=k==='amenities'?(x[k]||[]).join(', '):(x[k]??'')}toggle();preview()}
  if(id){try{fill(await S.api(`/api/listings/${id}/`))}catch(e){S.$('#form-error').hidden=false;S.$('#form-error').textContent=e.message}}
  async function preview(){if(!isRooms()){suggestion.textContent=S.money(form.elements.base_price.value);lines.innerHTML='';use.hidden=true;return}const p=new URLSearchParams();for(const k of ['city','property_type','bedrooms','bathrooms','area_sqft','furnishing'])if(form.elements[k].value)p.set(k,form.elements[k].value);for(const a of form.elements.amenities.value.split(',').map(x=>x.trim()).filter(Boolean))p.append('amenities',a);if(!p.get('property_type'))return;try{latest=await S.api('/api/listings/suggest-price/?'+p);suggestion.textContent=S.money(latest.base_price);lines.innerHTML=latest.explanations.map(x=>`<li>${S.esc(x)}</li>`).join('');use.hidden=false}catch(e){lines.textContent=e.message}}
  const schedule=()=>{clearTimeout(timer);timer=setTimeout(preview,250)};
  form.elements.category.addEventListener('change',()=>{toggle();schedule()});
  ['city','property_type','bedrooms','bathrooms','area_sqft','furnishing','amenities'].forEach(k=>form.elements[k].addEventListener('input',schedule));
  use.addEventListener('click',()=>{if(!latest)return;form.elements.base_price.value=latest.base_price;form.elements.min_price.value=latest.min_price;form.elements.max_price.value=latest.max_price});
  form.addEventListener('submit',async e=>{e.preventDefault();const data={};for(const k of fields){const el=form.elements[k];if(!el)continue;let v=el.value;if(['latitude','longitude'].includes(k))v=v?Number(v):null;else if(['capacity','base_price','min_price','max_price','bedrooms','bathrooms','area_sqft'].includes(k))v=v===''?null:Number(v);else if(k==='amenities')v=v.split(',').map(a=>a.trim()).filter(Boolean);data[k]=v}data.current_price=data.base_price;if(isRooms())data.price_unit='month';try{const x=await S.api(id?`/api/listings/${id}/`:'/api/listings/',{method:id?'PATCH':'POST',body:JSON.stringify(data)});location.href='/listings/'+x.id+'/'}catch(err){S.$('#form-error').hidden=false;S.$('#form-error').textContent=err.message}});
  toggle();if(isRooms())preview();
 });
})();
