const WHATSAPP_NUMBER="919459353555";
let basket=JSON.parse(localStorage.getItem("tip-basket")||"[]");
const categoryNames={veg:"Veg Pickle",nonveg:"Non-Veg Pickle",podi:"Podi",sweet:"Sweet",snack:"Snack",vadi:"Vadiyalu"};
function money(n){return "₹"+Number(n).toLocaleString("en-IN")}
function imageFor(p){return p[5]>=0?IMG[p[5]]:"images/logo.png"}
function renderProducts(){
 const cat=window.PAGE_CATEGORY||"all";
 let list=P.map((p,i)=>({p,i})).filter(x=>cat==="all"?["veg","nonveg","podi","sweet","snack","vadi"].includes(x.p[1]):x.p[1]===cat);
 if(cat==="all"){const best=["Avakaya","Gongura Pickle","Chicken Pickle","Prawns Pickle","Kandi Podi","Pootharekulu","Janthikalu","Gummadi Vadiyalu"];list=list.filter(x=>best.includes(x.p[0]));}
 const grid=document.getElementById("product-grid");if(!grid)return;
 const count=document.getElementById("product-count");if(count)count.textContent=list.length+" products";
 grid.innerHTML=list.map(({p,i})=>`<article class="product-card"><div class="product-photo"><img src="${imageFor(p)}" alt="${p[0]}" loading="lazy"></div><div class="product-info"><small>${categoryNames[p[1]]||"Homemade"}</small><h3>${p[0]}</h3><div class="product-meta"><b>From ${money(p[4])}</b><button onclick="addProduct(${i})">Add to basket +</button></div></div></article>`).join("")||'<p class="empty">Products will be added soon.</p>';
}
function addProduct(i){
 const p=P[i];if(!p[7])return;
 const options=p[9]||[["250 g",p[4],"250-g"]];
 const size=prompt("Choose pack size:\n"+options.map((o,j)=>`${j+1}. ${o[0]} — ${money(o[1])}`).join("\n"),"1");
 if(size===null)return;const ix=Number(size)-1;if(!Number.isInteger(ix)||ix<0||ix>=options.length){alert("Please enter a valid pack number.");return;}
 const qtyRaw=prompt("Quantity?","1");if(qtyRaw===null)return;const qty=Math.max(1,Math.min(50,parseInt(qtyRaw,10)||1));
 basket.push({name:p[0],size:options[ix][0],price:Number(options[ix][1]),qty});saveBasket();openCart();
}
function saveBasket(){localStorage.setItem("tip-basket",JSON.stringify(basket));const c=document.getElementById("cart-count");if(c)c.textContent=basket.reduce((s,x)=>s+x.qty,0);renderBasket()}
function renderBasket(){
 const el=document.getElementById("cart-items"),total=document.getElementById("cart-total");if(!el)return;
 if(!basket.length)el.innerHTML='<p class="empty">Your basket is waiting for something delicious.</p>';
 else el.innerHTML=basket.map((x,i)=>`<div class="cart-line"><div><b>${x.name}</b><small>${x.size} · Qty ${x.qty}</small></div><div><b>${money(x.price*x.qty)}</b><br><button onclick="removeItem(${i})">Remove</button></div></div>`).join("");
 if(total)total.textContent=money(basket.reduce((s,x)=>s+x.price*x.qty,0));
}
function removeItem(i){basket.splice(i,1);saveBasket()}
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

async function loadDatabaseProducts(){
 try{
  const response=await fetch("/api/products");
  if(!response.ok)throw new Error("API unavailable");
  const rows=await response.json();
  if(Array.isArray(rows)&&rows.length){
   P=rows.map(p=>[p.name,p.category,"","#f6d28b",p.price,-1,p.id,p.in_stock?1:0,p.description,(p.sizes||[]).map(s=>[s.label,s.price,s.key])]);
   IMG=[]; window.DB_PRODUCT_IMAGES=rows.map(p=>p.image);
   // Preserve each DB image by storing it on the product tuple.
   P.forEach((p,i)=>p[10]=rows[i].image);
  }
 }catch(e){/* Static catalogue remains available when developing without MySQL. */}
 renderProducts();saveBasket();
}
function imageFor(p){return p[10]||((p[5]>=0&&IMG[p[5]])?IMG[p[5]]:"images/logo.png")}
document.addEventListener("DOMContentLoaded",loadDatabaseProducts);

