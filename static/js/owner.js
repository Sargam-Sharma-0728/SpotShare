(()=>{
 const S=window.SpotShare;
 document.addEventListener('DOMContentLoaded',async()=>{
  const root=S.$('#owner-dashboard');if(!root)return;
  try{
   const [dash,data]=await Promise.all([S.api('/api/owner/dashboard/'),S.api('/api/listings/mine/')]);
   const listings=data.results||data;
   root.querySelector('.stat-grid').innerHTML=[
    ['Revenue',S.money(dash.revenue)],['Bookings',dash.bookings_count],['Occupancy',`${dash.occupancy_pct}%`],['Active spaces',listings.filter(x=>x.is_active).length]
   ].map(([label,value])=>`<div class="glass stat"><span>${label}</span><strong>${value}</strong></div>`).join('');
   const opts={responsive:true,maintainAspectRatio:false,plugins:{legend:{labels:{color:'#cbd5e1'}}},scales:{x:{ticks:{color:'#9ca3af'}},y:{ticks:{color:'#9ca3af'}}}};
   if(window.Chart){
    new Chart(S.$('#revenue-chart'),{type:'line',data:{labels:['30 days ago','Today'],datasets:[{label:'Revenue (\u20B9)',data:[0,Number(dash.revenue)],borderColor:'#818cf8',backgroundColor:'#6366f133',fill:true,tension:.35}]},options:opts});
    new Chart(S.$('#occupancy-chart'),{type:'bar',data:{labels:(dash.listings||[]).map(x=>x.title),datasets:[{label:'Occupancy %',data:(dash.listings||[]).map(x=>x.occupancy_pct),backgroundColor:'#2dd4bfaa',borderRadius:7}]},options:{...opts,scales:{...opts.scales,y:{...opts.scales.y,max:100}}}});
   }
   const host=S.$('#owner-listings');
   host.innerHTML=listings.length?`<div class="table-scroll"><table><thead><tr><th>Listing</th><th>Current</th><th>Base</th><th>Price lock</th><th>Actions</th></tr></thead><tbody>${listings.map(x=>`<tr data-id="${x.id}"><td><strong>${S.esc(x.title)}</strong><br><small>${S.esc(x.city)}</small></td><td>${S.money(x.current_price)}</td><td>${S.money(x.base_price)}</td><td><input type="checkbox" class="lock" ${x.price_locked?'checked':''} aria-label="Lock price"></td><td class="table-actions"><a class="small-btn" href="/owner/listings/${x.id}/edit/">Edit</a><button class="small-btn deactivate">Deactivate</button></td></tr>`).join('')}</tbody></table></div>`:'<div class="empty-state">You have not listed a space yet.</div>';
   host.querySelectorAll('tr').forEach(row=>{
    const id=Number(row.dataset.id);
    row.querySelector('.lock').onchange=async event=>{try{const listing=listings.find(item=>item.id===id);await S.api(`/api/listings/${id}/`,{method:'PATCH',body:JSON.stringify({price_locked:event.target.checked})});listing.price_locked=event.target.checked}catch(error){event.target.checked=!event.target.checked;alert(error.message)}};
    row.querySelector('.deactivate').onclick=async()=>{if(!confirm('Deactivate this listing?'))return;try{await S.api(`/api/listings/${id}/`,{method:'DELETE'});row.remove()}catch(error){alert(error.message)}};
   });
  }catch(error){root.innerHTML=`<div class="error-state">Dashboard could not load. ${S.esc(error.message)}</div>`}
 });
})();
