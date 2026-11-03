/* Telugu Inti Pachallu storefront: catalogue, pack picker, basket, WhatsApp checkout */
const WHATSAPP_NUMBER = "919459353555";
const categoryNames = {veg:"Veg Pickle", nonveg:"Non-Veg Pickle", podi:"Podi", sweet:"Sweet", snack:"Snack", vadi:"Vadiyalu"};
const BEST_FALLBACK = ["Avakaya","Gongura Pickle","Chicken Pickle","Prawns Pickle","Kandi Podi","Pootharekulu","Janthikalu","Gummadi Vadiyalu"];

let products = [];          // normalised catalogue (from MySQL, or data.js when no server)
let liveCatalogue = false;  // true once /api/products answered
let basket = loadBasket();

/* ---------- helpers ---------- */
function esc(v){return String(v==null?"":v).replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]))}
function money(n){return "₹"+Number(n).toLocaleString("en-IN")}
function imgSrc(v){
  v = v || "images/logo.png";
  return /^(https?:)?\/\//.test(v) || v.startsWith("/") ? v : "/" + v.replace(/^\.?\//,"");
}
function loadBasket(){
  try{
    const b = JSON.parse(localStorage.getItem("tip-basket")||"[]");
    return Array.isArray(b) ? b.filter(x=>x&&typeof x.name==="string"&&Number.isFinite(+x.price)&&+x.qty>0)
      .map(x=>({name:x.name,size:String(x.size||""),price:+x.price,qty:Math.min(50,Math.max(1,Math.floor(+x.qty)))})) : [];
  }catch(e){return []}
}
function persist(){try{localStorage.setItem("tip-basket",JSON.stringify(basket))}catch(e){}}

/* ---------- catalogue ---------- */
function staticCatalogue(){
  if(typeof P==="undefined") return [];
  return P.map(p=>({id:null,name:p[0],category:p[1],price:p[4],
    image:(p[5]>=0&&typeof IMG!=="undefined"&&IMG[p[5]])||"images/logo.png",
    in_stock:!!p[7],description:p[8]||"",featured:BEST_FALLBACK.includes(p[0]),
    sizes:(p[9]||[]).map(s=>({label:s[0],price:s[1],key:s[2]}))}));
}
function sizesOf(p){return p.sizes&&p.sizes.length?p.sizes:[{label:"250 g",price:p.price,key:"250-g"}]}

async function loadCatalogue(){
  const grid = document.getElementById("product-grid");
  if(grid) grid.innerHTML='<p class="empty">Loading our flavours…</p>';
  try{
    const ctl = new AbortController(); const t = setTimeout(()=>ctl.abort(), 6000);
    const r = await fetch("/api/products",{signal:ctl.signal}); clearTimeout(t);
    if(!r.ok) throw new Error("API unavailable");
    const rows = await r.json();
    if(Array.isArray(rows)&&rows.length){products = rows; liveCatalogue = true;}
  }catch(e){/* opened without the server: use the bundled catalogue */}
  if(!products.length) products = staticCatalogue();
  syncBasketWithCatalogue();
  renderProducts(); updateBasketUI();
}

/* keep saved baskets honest: refresh prices, drop items that are gone or sold out */
function syncBasketWithCatalogue(){
  if(!liveCatalogue) return;
  basket = basket.filter(item=>{
    const p = products.find(x=>x.name===item.name);
    if(!p||!p.in_stock) return false;
    const s = sizesOf(p).find(z=>z.label===item.size);
    if(!s) return false;
    item.price = Number(s.price); return true;
  });
  persist();
}

function renderProducts(){
  const grid = document.getElementById("product-grid"); if(!grid) return;
  const cat = window.PAGE_CATEGORY || "all";
  let list;
  if(cat==="all"){
    list = products.filter(p=>p.featured);
    if(!list.length) list = products.filter(p=>BEST_FALLBACK.includes(p.name));
    list = list.slice(0,8);
  } else list = products.filter(p=>p.category===cat);
  const count = document.getElementById("product-count");
  if(count) count.textContent = list.length+(list.length===1?" product":" products");
  grid.innerHTML = list.map(p=>{
    const i = products.indexOf(p);
    return `<article class="product-card${p.in_stock?"":" sold-out"}">
      <div class="product-photo"><img src="${esc(imgSrc(p.image))}" alt="${esc(p.name)}" width="400" height="400" loading="lazy" onerror="this.onerror=null;this.src='/images/logo.png'">${p.in_stock?"":'<span class="sold-badge">Sold out</span>'}</div>
      <div class="product-info"><small>${esc(categoryNames[p.category]||"Homemade")}</small><h3>${esc(p.name)}</h3>
      <div class="product-meta"><b>From ${money(p.price)}</b>
      ${p.in_stock?`<button type="button" data-pick="${i}">Add to basket +</button>`:'<button type="button" disabled>Sold out</button>'}</div></div></article>`;
  }).join("") || '<p class="empty">Products will be added soon.</p>';
}

/* ---------- pack picker (replaces the old browser prompt boxes) ---------- */
let pick = null;
function ensurePickModal(){
  if(document.getElementById("pick-overlay")) return;
  const d = document.createElement("div");
  d.id="pick-overlay"; d.className="pick-overlay";
  d.setAttribute("role","dialog"); d.setAttribute("aria-modal","true"); d.setAttribute("aria-labelledby","pick-name");
  d.innerHTML=`<div class="pick-card"><button type="button" class="close-btn pick-close" aria-label="Close" data-pick-close>×</button>
    <img id="pick-img" alt="" width="96" height="96"><small id="pick-cat"></small><h3 id="pick-name"></h3>
    <p class="pick-label">Choose pack size</p><div id="pick-sizes" class="pick-sizes"></div>
    <div class="pick-row"><div class="qty"><button type="button" data-qty="-1" aria-label="Decrease quantity">−</button><span id="pick-qty">1</span><button type="button" data-qty="1" aria-label="Increase quantity">+</button></div>
    <b id="pick-total"></b></div>
    <button type="button" class="primary-btn full" id="pick-add">Add to basket</button></div>`;
  document.body.appendChild(d);
  d.addEventListener("click",e=>{
    if(e.target===d||e.target.hasAttribute("data-pick-close")) closePick();
    const q=e.target.closest("[data-qty]"); if(q&&pick){pick.qty=Math.min(50,Math.max(1,pick.qty+Number(q.dataset.qty)));paintPick()}
    const s=e.target.closest("[data-size]"); if(s&&pick){pick.size=Number(s.dataset.size);paintPick()}
    if(e.target.id==="pick-add") confirmPick();
  });
}
function openPick(i){
  const p = products[i]; if(!p||!p.in_stock) return;
  ensurePickModal(); pick = {p, size:0, qty:1};
  document.getElementById("pick-img").src = imgSrc(p.image);
  document.getElementById("pick-cat").textContent = categoryNames[p.category]||"Homemade";
  document.getElementById("pick-name").textContent = p.name;
  paintPick();
  document.getElementById("pick-overlay").classList.add("open"); document.body.style.overflow="hidden";
  document.getElementById("pick-add").focus();
}
function paintPick(){
  const sizes = sizesOf(pick.p);
  document.getElementById("pick-sizes").innerHTML = sizes.map((s,j)=>
    `<button type="button" data-size="${j}" class="${j===pick.size?"on":""}" aria-pressed="${j===pick.size}"><span>${esc(s.label)}</span><b>${money(s.price)}</b></button>`).join("");
  document.getElementById("pick-qty").textContent = pick.qty;
  document.getElementById("pick-total").textContent = money(sizes[pick.size].price*pick.qty);
}
function closePick(){
  const o=document.getElementById("pick-overlay"); if(o) o.classList.remove("open");
  pick=null; if(!document.getElementById("cart-overlay").classList.contains("open")) document.body.style.overflow="";
}
function confirmPick(){
  if(!pick) return;
  const s = sizesOf(pick.p)[pick.size];
  const ex = basket.find(x=>x.name===pick.p.name&&x.size===s.label);
  if(ex) ex.qty=Math.min(50,ex.qty+pick.qty); else basket.push({name:pick.p.name,size:s.label,price:Number(s.price),qty:pick.qty});
  closePick(); updateBasketUI(); openCart();
}

/* ---------- basket ---------- */
function updateBasketUI(){
  persist();
  const c=document.getElementById("cart-count"); if(c) c.textContent=basket.reduce((s,x)=>s+x.qty,0);
  renderBasket();
}
function renderBasket(){
  const el=document.getElementById("cart-items"), total=document.getElementById("cart-total"); if(!el) return;
  el.innerHTML = basket.length ? basket.map((x,i)=>`<div class="cart-line"><div><b>${esc(x.name)}</b><small>${esc(x.size)} · ${money(x.price)} each</small>
    <div class="qty qty-sm"><button type="button" data-line="${i}" data-d="-1" aria-label="Decrease">−</button><span>${x.qty}</span><button type="button" data-line="${i}" data-d="1" aria-label="Increase">+</button></div></div>
    <div><b>${money(x.price*x.qty)}</b><br><button type="button" data-remove="${i}">Remove</button></div></div>`).join("")
    : '<p class="empty">Your basket is waiting for something delicious.</p>';
  if(total) total.textContent = money(basket.reduce((s,x)=>s+x.price*x.qty,0));
}
function removeItem(i){basket.splice(i,1);updateBasketUI()}
function openCart(){document.getElementById("cart-overlay").classList.add("open");document.body.style.overflow="hidden";renderBasket()}
function closeCart(){document.getElementById("cart-overlay").classList.remove("open");document.body.style.overflow=""}
function sendWhatsApp(){
  if(!basket.length){alert("Please add a product to your basket first.");return}
  const total=basket.reduce((s,x)=>s+x.price*x.qty,0);
  let msg="Namaste Telugu Inti Pachallu! I would like to place an order:\n\n";
  basket.forEach(x=>{msg+=`• ${x.name} (${x.size}) × ${x.qty} — ${money(x.price*x.qty)}\n`});
  msg+=`\nEstimated total: ${money(total)}\n\nPlease confirm availability, delivery charges and payment details.`;
  window.open("https://wa.me/"+WHATSAPP_NUMBER+"?text="+encodeURIComponent(msg),"_blank","noopener");
}

/* ---------- wiring ---------- */
document.addEventListener("click",e=>{
  const pickBtn=e.target.closest("[data-pick]"); if(pickBtn) openPick(Number(pickBtn.dataset.pick));
  const rm=e.target.closest("[data-remove]"); if(rm) removeItem(Number(rm.dataset.remove));
  const ln=e.target.closest("[data-line]");
  if(ln){const it=basket[Number(ln.dataset.line)]; if(it){it.qty+=Number(ln.dataset.d); if(it.qty<1) basket.splice(Number(ln.dataset.line),1); it.qty&&(it.qty=Math.min(50,it.qty)); updateBasketUI();}}
});
document.addEventListener("keydown",e=>{
  if(e.key!=="Escape") return;
  closePick(); closeCart();
  if(typeof closePosterPopup==="function") closePosterPopup();
  document.querySelector(".main-nav")?.classList.remove("open");
});
document.addEventListener("DOMContentLoaded",()=>{
  const here=(location.pathname.split("/").pop()||"index.html");
  document.querySelectorAll(".main-nav a").forEach(a=>{if(a.getAttribute("href")===here)a.setAttribute("aria-current","page")});
  loadCatalogue();
});
