/* Telugu Inti Pachallu admin */
let productsCache = [], postersCache = [];
const categoryLabels = {veg:"Veg Pickles", nonveg:"Non-Veg Pickles", podi:"Podis", sweet:"Sweets", snack:"Snacks", vadi:"Vadiyalu"};
const $ = id => document.getElementById(id);
const CSRF = document.querySelector('meta[name="csrf-token"]').content;
const esc = v => String(v ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const inr = n => "₹" + Number(n).toLocaleString("en-IN");
function imgSrc(v){ if(!v) return "/images/logo.png"; return /^(https?:\/\/|\/)/.test(v) ? v : "/" + v; }
function toast(msg){ const t=$("toast"); t.textContent=msg; t.classList.add("show"); clearTimeout(toast.t); toast.t=setTimeout(()=>t.classList.remove("show"),2800); }

async function api(url, opts = {}){
  const headers = {"X-CSRF-Token": CSRF, ...(opts.headers||{})};
  if(opts.body && !(opts.body instanceof FormData)) headers["Content-Type"] = "application/json";
  const r = await fetch(url, {...opts, headers});
  if(r.status === 401){ location.href = "/admin/login"; throw new Error("Session expired"); }
  let d = {}; try{ d = await r.json(); }catch(e){}
  if(!r.ok) throw new Error(d.error || "Request failed");
  return d;
}
async function uploadImage(file){
  if(file.size > 5*1024*1024) throw new Error("Image must be 5 MB or smaller.");
  const fd = new FormData(); fd.append("image", file);
  return (await api("/api/admin/upload", {method:"POST", body:fd})).url;
}
function busy(btn, on, label){ btn.disabled = on; if(on){btn.dataset.l = btn.textContent; btn.textContent = label;} else btn.textContent = btn.dataset.l || btn.textContent; }

/* ---------- views ---------- */
function switchView(name){
  document.querySelectorAll(".view").forEach(v => v.classList.add("hidden"));
  $("view-"+name).classList.remove("hidden");
  document.querySelectorAll(".side-link[data-view]").forEach(b => b.classList.toggle("active", b.dataset.view === name));
  $("page-title").textContent = ({overview:"Overview", products:"Products", posters:"Home Posters", settings:"Settings"})[name] || "Overview";
  if(name==="overview") loadOverview();
  if(name==="products") loadProducts();
  if(name==="posters") loadPosters();
  history.replaceState(null, "", "#"+name);
}
async function checkHealth(){
  try{ const r = await fetch("/api/health"); const ok = r.ok;
    $("db-dot").classList.toggle("bad", !ok); $("db-status").textContent = ok ? "Database connected" : "Database not connected";
  }catch(e){ $("db-dot").classList.add("bad"); $("db-status").textContent = "Server unreachable"; }
}

/* ---------- overview ---------- */
async function loadOverview(){
  try{
    const d = await api("/api/admin/summary");
    $("stat-total").textContent = d.total; $("stat-active").textContent = d.active;
    $("stat-unavailable").textContent = d.unavailable; $("stat-featured").textContent = d.featured;
    $("stat-posters").textContent = d.posters + (d.posters===1 ? " active poster" : " active posters");
    $("category-summary").innerHTML = d.categories.map(c => `<div class="category-chip"><span>${esc(categoryLabels[c.category]||c.category)}</span><b>${c.count}</b></div>`).join("") || "No products yet";
    const p = await api("/api/admin/products");
    $("recent-products").innerHTML = p.slice(0,6).map(x => `<div class="recent-row"><img src="${esc(imgSrc(x.image))}" alt="" onerror="this.src='/images/logo.png'"><div><b>${esc(x.name)}</b><small>${esc(categoryLabels[x.category]||x.category)} · from ${inr(x.price)}</small></div></div>`).join("") || "No products yet";
  }catch(e){ toast(e.message); }
}

/* ---------- products ---------- */
async function loadProducts(){ try{ productsCache = await api("/api/admin/products"); renderProducts(); }catch(e){ toast(e.message); } }
function renderProducts(){
  const q = ($("search-products")?.value||"").toLowerCase(), cat = $("filter-category")?.value||"", stock = $("filter-stock")?.value ?? "";
  const rows = productsCache.filter(p => (!q || p.name.toLowerCase().includes(q)) && (!cat || p.category===cat) && (stock==="" || String(Number(p.in_stock))===stock));
  $("product-rows").innerHTML = rows.map(p => `<tr>
    <td class="product-name"><img class="product-thumb" src="${esc(imgSrc(p.image))}" alt="" onerror="this.style.visibility='hidden'"><span>${esc(p.name)}</span></td>
    <td>${esc(categoryLabels[p.category]||p.category)}</td>
    <td>${esc((p.sizes||[]).map(s=>s.label).join(", ")||"—")}</td>
    <td>${inr(p.price)}</td>
    <td><label class="switch" title="Show on homepage"><input type="checkbox" ${p.featured?"checked":""} onchange="quickToggle(${p.id},'featured',this.checked)"><i></i></label></td>
    <td><label class="switch" title="Available to customers"><input type="checkbox" ${p.in_stock?"checked":""} onchange="quickToggle(${p.id},'in_stock',this.checked)"><i></i></label></td>
    <td><div class="row-actions"><button class="mini-btn" onclick="editProduct(${p.id})">Edit</button><button class="mini-btn delete" onclick="deleteProduct(${p.id})">Delete</button></div></td></tr>`).join("")
    || '<tr><td colspan="7">No matching products found.</td></tr>';
  $("product-count").textContent = `Showing ${rows.length} of ${productsCache.length} products`;
}
async function quickToggle(id, field, value){
  try{ await api(`/api/admin/products/${id}`, {method:"PATCH", body:JSON.stringify({[field]:value})});
    const p = productsCache.find(x=>x.id===id); if(p) p[field]=value; toast("Updated");
  }catch(e){ toast(e.message); loadProducts(); }
}

/* pack size rows */
function addSizeRow(label="", price=""){
  const row = document.createElement("div"); row.className = "size-row";
  row.innerHTML = `<input class="sz-label" placeholder="e.g. 250 g" maxlength="40" value="${esc(label)}" aria-label="Pack label"><input class="sz-price" type="number" min="0" step="0.01" placeholder="Price ₹" value="${esc(price)}" aria-label="Pack price"><button type="button" class="icon-btn sm" aria-label="Remove pack" onclick="this.parentElement.remove()">×</button>`;
  $("sizes-rows").appendChild(row);
}
function readSizes(){
  const sizes = [...document.querySelectorAll("#sizes-rows .size-row")].map(r => ({label:r.querySelector(".sz-label").value.trim(), price:r.querySelector(".sz-price").value})).filter(s => s.label || s.price!=="");
  if(!sizes.length) throw new Error("Add at least one pack size with a price.");
  sizes.forEach(s => { if(!s.label || s.price==="" || Number(s.price)<0) throw new Error("Every pack needs a label and a valid price."); s.price = Number(s.price); });
  return sizes;
}
function openProductModal(p=null){
  $("product-form").reset(); $("product-id").value = p?.id || "";
  $("modal-title").textContent = p ? "Edit product" : "Add product";
  $("name").value = p?.name || ""; $("category").value = p?.category || "veg";
  $("image").value = p?.image || ""; $("description").value = p?.description || "";
  $("in-stock").checked = p ? p.in_stock : true; $("featured").checked = p ? p.featured : false;
  $("sizes-rows").innerHTML = "";
  (p?.sizes?.length ? p.sizes : [{label:"250 g", price:""},{label:"500 g", price:""},{label:"1 kg", price:""}]).forEach(s => addSizeRow(s.label, s.price));
  $("image-preview").src = imgSrc(p?.image);
  $("product-modal").classList.remove("hidden"); $("name").focus();
}
function closeProductModal(){ $("product-modal").classList.add("hidden"); }
function editProduct(id){ const p = productsCache.find(x=>x.id===id); if(p) openProductModal(p); }
$("image-file").addEventListener("change", () => { const f=$("image-file").files[0]; if(f) $("image-preview").src = URL.createObjectURL(f); });
$("image").addEventListener("input", () => { $("image-preview").src = imgSrc($("image").value.trim()); });
$("product-form").addEventListener("submit", async e => {
  e.preventDefault(); const btn = $("save-product"); busy(btn, true, "Saving…");
  try{
    let image = $("image").value.trim(); const file = $("image-file").files[0];
    if(file) image = await uploadImage(file);
    const body = {name:$("name").value, category:$("category").value, image:image||"images/logo.png", description:$("description").value, sizes:readSizes(), in_stock:$("in-stock").checked, featured:$("featured").checked};
    const id = $("product-id").value;
    await api(id ? `/api/admin/products/${id}` : "/api/admin/products", {method:id?"PUT":"POST", body:JSON.stringify(body)});
    closeProductModal(); toast("Product saved successfully"); await loadProducts(); loadOverview();
  }catch(err){ toast(err.message); } finally{ busy(btn, false); }
});
async function deleteProduct(id){
  const p = productsCache.find(x=>x.id===id); if(!p || !confirm(`Delete "${p.name}" permanently?`)) return;
  try{ await api(`/api/admin/products/${id}`, {method:"DELETE"}); toast("Product deleted"); await loadProducts(); loadOverview(); }catch(e){ toast(e.message); }
}

/* ---------- posters ---------- */
async function loadPosters(){
  try{
    postersCache = await api("/api/admin/posters");
    $("poster-list").innerHTML = postersCache.map(p => `<article class="poster-card"><img src="${esc(imgSrc(p.image))}" alt="${esc(p.title||"Homepage poster")}"><div class="poster-card-body"><b>${esc(p.title||"Untitled poster")}</b><span class="status ${p.is_active?"yes":"no"}">${p.is_active?"Active":"Inactive"}</span><div class="poster-card-actions"><button class="mini-btn" onclick="togglePoster(${p.id},${!p.is_active})">${p.is_active?"Deactivate":"Activate"}</button><button class="mini-btn" onclick="renamePoster(${p.id})">Rename</button><button class="mini-btn delete" onclick="deletePoster(${p.id})">Delete</button></div></div></article>`).join("")
      || '<div class="panel">No posters yet. Add your first homepage poster.</div>';
  }catch(e){ toast(e.message); }
}
function openPosterModal(){ $("poster-form").reset(); $("poster-active").checked = true; $("poster-preview-wrap").hidden = true; $("poster-preview").removeAttribute("src"); $("poster-modal").classList.remove("hidden"); }
function closePosterModal(){ $("poster-modal").classList.add("hidden"); }
$("poster-file").addEventListener("change", () => {
  const f = $("poster-file").files[0]; if(!f){ $("poster-preview-wrap").hidden = true; return; }
  if(f.size > 5*1024*1024){ toast("Poster must be 5 MB or smaller."); $("poster-file").value = ""; $("poster-preview-wrap").hidden = true; return; }
  $("poster-preview").src = URL.createObjectURL(f); $("poster-preview-wrap").hidden = false;
});
$("poster-form").addEventListener("submit", async e => {
  e.preventDefault(); const file = $("poster-file").files[0]; if(!file){ toast("Please choose a poster image."); return; }
  const btn = $("save-poster"); busy(btn, true, "Uploading…");
  try{
    const url = await uploadImage(file);
    await api("/api/admin/posters", {method:"POST", body:JSON.stringify({title:$("poster-title").value, image:url, is_active:$("poster-active").checked})});
    closePosterModal(); toast("Poster added successfully"); await loadPosters();
  }catch(err){ toast(err.message); } finally{ busy(btn, false); }
});
async function togglePoster(id, is_active){ try{ await api(`/api/admin/posters/${id}`, {method:"PATCH", body:JSON.stringify({is_active})}); toast(is_active?"Poster activated":"Poster deactivated"); loadPosters(); }catch(e){ toast(e.message); } }
async function renamePoster(id){
  const p = postersCache.find(x=>x.id===id); if(!p) return;
  const t = prompt("Poster title:", p.title || ""); if(t===null) return;
  try{ await api(`/api/admin/posters/${id}`, {method:"PATCH", body:JSON.stringify({title:t})}); toast("Poster renamed"); loadPosters(); }catch(e){ toast(e.message); }
}
async function deletePoster(id){
  const p = postersCache.find(x=>x.id===id); if(!p || !confirm(`Delete "${p.title||"this poster"}" permanently?`)) return;
  try{ await api(`/api/admin/posters/${id}`, {method:"DELETE"}); toast("Poster deleted"); loadPosters(); }catch(e){ toast(e.message); }
}

/* ---------- settings ---------- */
$("password-form").addEventListener("submit", async e => {
  e.preventDefault();
  if($("pw-new").value !== $("pw-confirm").value){ toast("New passwords do not match."); return; }
  const btn = $("save-password"); busy(btn, true, "Updating…");
  try{ await api("/api/admin/password", {method:"POST", body:JSON.stringify({current:$("pw-current").value, new:$("pw-new").value})}); $("password-form").reset(); toast("Password updated"); }
  catch(err){ toast(err.message); } finally{ busy(btn, false); }
});

/* ---------- wiring ---------- */
document.querySelectorAll(".side-link[data-view]").forEach(b => b.addEventListener("click", () => switchView(b.dataset.view)));
document.addEventListener("keydown", e => { if(e.key==="Escape"){ closeProductModal(); closePosterModal(); } });
document.querySelectorAll(".modal-backdrop").forEach(m => m.addEventListener("mousedown", e => { if(e.target===m) m.classList.add("hidden"); }));
document.addEventListener("DOMContentLoaded", () => {
  checkHealth();
  const v = location.hash.slice(1); switchView(["overview","products","posters","settings"].includes(v) ? v : "overview");
});
