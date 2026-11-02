
let productsCache=[];
const categoryLabels={veg:"Veg Pickles",nonveg:"Non-Veg Pickles",podi:"Podis",sweet:"Sweets",snack:"Snacks",vadi:"Vadiyalu"};
const $=id=>document.getElementById(id);
function toast(msg){const t=$("toast");t.textContent=msg;t.classList.add("show");setTimeout(()=>t.classList.remove("show"),2600)}
async function api(url,opts={}){const r=await fetch(url,{headers:{"Content-Type":"application/json",...(opts.headers||{})},...opts});if(r.status===401){location.href="/admin/login";throw new Error("Session expired")}const d=await r.json();if(!r.ok)throw new Error(d.error||"Request failed");return d}
function switchView(name){document.querySelectorAll(".view").forEach(v=>v.classList.add("hidden"));$("view-"+name).classList.remove("hidden");document.querySelectorAll(".side-link[data-view]").forEach(b=>b.classList.toggle("active",b.dataset.view===name));$("page-title").textContent=({overview:"Overview",products:"Products",posters:"Home Posters"})[name]||"Overview";if(name==="products")loadProducts();if(name==="posters")loadPosters()}
async function loadOverview(){try{const d=await api("/api/admin/summary");$("stat-total").textContent=d.total;$("stat-active").textContent=d.active;$("stat-unavailable").textContent=d.unavailable;$("category-summary").innerHTML=d.categories.map(c=>`<div class="category-chip"><span>${categoryLabels[c.category]||c.category}</span><b>${c.count}</b></div>`).join("")||"No products yet";const p=await api("/api/admin/products");productsCache=p.slice(0,6);$("recent-products").innerHTML=productsCache.map(x=>`<div class="recent-row"><img src="${esc(imgSrc(x.image))}" onerror="this.src='/site/images/logo.png'"><div><b>${esc(x.name)}</b><small>${categoryLabels[x.category]||x.category} · ₹${x.price}</small></div></div>`).join("")||"No products yet"}catch(e){toast(e.message)}}
async function loadProducts(){try{productsCache=await api("/api/admin/products");renderProducts()}catch(e){toast(e.message)}}
function renderProducts(){const q=($("search-products")?.value||"").toLowerCase(),cat=$("filter-category")?.value||"",stock=$("filter-stock")?.value??"";const rows=productsCache.filter(p=>(!q||p.name.toLowerCase().includes(q))&&(!cat||p.category===cat)&&(stock===""||String(Number(p.in_stock))===stock));$("product-rows").innerHTML=rows.map(p=>`<tr><td class="product-name"><img class="product-thumb" src="${esc(imgSrc(p.image))}" onerror="this.style.visibility='hidden'"><span>${esc(p.name)}</span></td><td>${categoryLabels[p.category]||p.category}</td><td>₹${Number(p.price).toLocaleString("en-IN")}</td><td><span class="status ${p.in_stock?"yes":"no"}">${p.in_stock?"Available":"Unavailable"}</span></td><td><div class="row-actions"><button class="mini-btn" onclick="editProduct(${p.id})">Edit</button><button class="mini-btn delete" onclick="deleteProduct(${p.id})">Delete</button></div></td></tr>`).join("")||'<tr><td colspan="5">No matching products found.</td></tr>';$("product-count").textContent=`Showing ${rows.length} of ${productsCache.length} products`}
function imgSrc(v){if(!v)return "/images/logo.png";return v.startsWith("/")||v.startsWith("http://")||v.startsWith("https://")?v:"/"+v;}
function esc(v){return String(v??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]))}
function openProductModal(p=null){$("product-form").reset();$("product-id").value=p?.id||"";$("modal-title").textContent=p?"Edit product":"Add product";$("name").value=p?.name||"";$("category").value=p?.category||"veg";$("price").value=p?.price??"";$("image").value=p?.image||"";$("description").value=p?.description||"";$("sizes-json").value=JSON.stringify(p?.sizes||[{label:"250 g",price:p?.price||0,key:"250-g"}],null,2);$("in-stock").checked=p?p.in_stock:true;$("image-file").value="";$("product-modal").classList.remove("hidden")}
function closeProductModal(){$("product-modal").classList.add("hidden")}
function editProduct(id){const p=productsCache.find(x=>x.id===id);if(p)openProductModal(p)}
$("product-form").addEventListener("submit",async e=>{e.preventDefault();const btn=$("save-product");btn.disabled=true;btn.textContent="Saving…";try{let image=$("image").value.trim();const file=$("image-file").files[0];if(file){const fd=new FormData();fd.append("image",file);const up=await fetch("/api/admin/upload",{method:"POST",body:fd});const result=await up.json();if(!up.ok)throw new Error(result.error||"Image upload failed");image=result.url}let sizes;try{sizes=JSON.parse($("sizes-json").value||"[]");if(!Array.isArray(sizes))throw new Error();}catch{throw new Error("Pack sizes must be valid JSON array.");}const body={name:$("name").value,category:$("category").value,price:$("price").value,image:image||"images/logo.png",description:$("description").value,sizes,in_stock:$("in-stock").checked};const id=$("product-id").value;await api(id?`/api/admin/products/${id}`:"/api/admin/products",{method:id?"PUT":"POST",body:JSON.stringify(body)});closeProductModal();toast("Product saved successfully");await loadProducts();await loadOverview()}catch(err){toast(err.message)}finally{btn.disabled=false;btn.textContent="Save product"}});
async function deleteProduct(id){const p=productsCache.find(x=>x.id===id);if(!p||!confirm(`Delete "${p.name}" permanently?`))return;try{await api(`/api/admin/products/${id}`,{method:"DELETE"});toast("Product deleted");await loadProducts();await loadOverview()}catch(e){toast(e.message)}}
document.querySelectorAll(".side-link[data-view]").forEach(b=>b.addEventListener("click",()=>switchView(b.dataset.view)));
document.addEventListener("DOMContentLoaded",loadOverview);


// Homepage popup poster management
let postersCache=[];
async function loadPosters(){
 try{
  postersCache=await api("/api/admin/posters");
  $("poster-list").innerHTML=postersCache.map(p=>`<article class="poster-card"><img src="${esc(imgSrc(p.image))}" alt="${esc(p.title||"Homepage poster")}"><div class="poster-card-body"><b>${esc(p.title||"Untitled poster")}</b><span class="status ${p.is_active?"yes":"no"}">${p.is_active?"Active":"Inactive"}</span><div class="poster-card-actions"><button class="mini-btn" onclick="togglePoster(${p.id},${!p.is_active})">${p.is_active?"Deactivate":"Activate"}</button><button class="mini-btn delete" onclick="deletePoster(${p.id})">Delete</button></div></div></article>`).join("")||'<div class="panel">No posters yet. Add your first homepage poster.</div>';
 }catch(e){toast(e.message)}
}
function openPosterModal(){
 $("poster-form").reset();$("poster-active").checked=true;$("poster-preview-wrap").hidden=true;$("poster-preview").removeAttribute("src");$("poster-modal").classList.remove("hidden");
}
function closePosterModal(){$("poster-modal").classList.add("hidden")}
$("poster-file").addEventListener("change",()=>{
 const f=$("poster-file").files[0];if(!f){$("poster-preview-wrap").hidden=true;return}
 if(f.size>5*1024*1024){toast("Poster must be 5 MB or smaller.");$("poster-file").value="";$("poster-preview-wrap").hidden=true;return}
 $("poster-preview").src=URL.createObjectURL(f);$("poster-preview-wrap").hidden=false;
});
$("poster-form").addEventListener("submit",async e=>{
 e.preventDefault();const file=$("poster-file").files[0];if(!file){toast("Please choose a poster image.");return}
 const btn=$("save-poster");btn.disabled=true;btn.textContent="Uploading…";
 try{
  const fd=new FormData();fd.append("image",file);
  const up=await fetch("/api/admin/upload",{method:"POST",body:fd});const result=await up.json();if(!up.ok)throw new Error(result.error||"Poster upload failed");
  await api("/api/admin/posters",{method:"POST",body:JSON.stringify({title:$("poster-title").value,image:result.url,is_active:$("poster-active").checked})});
  closePosterModal();toast("Poster added successfully");await loadPosters();
 }catch(err){toast(err.message)}finally{btn.disabled=false;btn.textContent="Save poster"}
});
async function togglePoster(id,is_active){try{await api(`/api/admin/posters/${id}`,{method:"PATCH",body:JSON.stringify({is_active})});toast(is_active?"Poster activated":"Poster deactivated");await loadPosters()}catch(e){toast(e.message)}}
async function deletePoster(id){const p=postersCache.find(x=>x.id===id);if(!p||!confirm(`Delete "${p.title||"this poster"}" permanently?`))return;try{await api(`/api/admin/posters/${id}`,{method:"DELETE"});toast("Poster deleted");await loadPosters()}catch(e){toast(e.message)}}
