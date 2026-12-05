"use strict";
const $ = id => document.getElementById(id);
const put = (id, value) => { $(id).textContent = value; };
const fmt = (x, digits = 4) => Number(x).toLocaleString("en-US", {
  minimumFractionDigits: digits, maximumFractionDigits: digits
});
const signed = n => (n > 0 ? "+" : "") + n;
let book, request, result, demand = false, revision = 0, rateKey;

// Preserve decimal tokens before the browser's binary number parser sees them.
function parse(text) {
  JSON.parse(text);
  return JSON.parse(text.replace(/"(?:\\.|[^"\\])*"|-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?/g,
    token => token.startsWith('"') || (/^-?\d+$/.test(token) && Number.isSafeInteger(+token))
      ? token : JSON.stringify(token)));
}
function invalidate() {
  revision++;
  $("results").hidden = true;
  $("export").disabled = true;
}
function load(r) {
  if (!r?.bond || !r.market) throw Error("Include bond and market objects.");
  request = structuredClone(r);
  const b = request.bond, m = request.market;
  rateKey = "solve_clean" in m ? "solve_clean" : m.nodes ? "spread_bps" : "yield";
  put("rateLabel", {solve_clean:"Target clean price", spread_bps:"Z-spread (bp)", yield:"Annual yield (decimal)"}[rateKey]);
  for (const [id,v] of Object.entries({settle:r.settlement, coupon:b.coupon, freq:b.frequency,
    basis:b.basis, face:r.face ?? 100, rate:m[rateKey] ?? 0})) $(id).value = v;
  demand = false;
  reprice();
}
function sync() {
  request.settlement = $("settle").value;
  request.face = $("face").value;
  Object.assign(request.bond, {coupon:$("coupon").value, frequency:+$("freq").value, basis:$("basis").value});
  request.market[rateKey] = $("rate").value;
  request.detail = true;
  request.shocks_bps = Array.from({length:41}, (_,i) => (i-20)*5);
}
async function reprice() {
  invalidate();
  const current = revision;
  put("error", "");
  sync();
  try {
    const response = await fetch("/price", {method:"POST", headers:{"Content-Type":"application/json"},
      body:JSON.stringify(request)});
    const q = await response.json();
    if (current !== revision) return;
    if (!response.ok) throw Error(q.error || "Request failed");
    result = q;
    const curve = q.risk_basis === "continuous_zero";
    put("mode", curve ? "ZERO CURVE  /  " + fmt(q.spread_bps, 3) + " BP SPREAD" :
      "YIELD  /  " + fmt(q.yield*100, 5) + "%");
    put("asof", "Settles " + q.settlement);
    for (const k of ["clean","dirty","accrued","duration","convexity"]) put(k,fmt(q[k], k === "clean" || k === "dirty" ? 6 : 4));
    put("dv",fmt(q.position_dv01, 2));
    put("amount",fmt(q.settlement_amount, 2));
    put("count",q.payments + " payments");
    put("audit","Input SHA-256 · " + q.input_sha256);
    $("rows").replaceChildren(...q.flows.map(f => {
      const tr = document.createElement("tr");
      for (const v of [f.pay, f.entitled ? fmt(f.coupon) : "Detached", fmt(f.principal),fmt(f.discount,6),fmt(f.pv,6)]) {
        const td = document.createElement("td"); td.textContent = v; tr.append(td);
      }
      return tr;
    }));
    $("risk").hidden = !curve;
    $("nodes").replaceChildren(...(q.key_rates || []).map(k => {
      const tr = document.createElement("tr");
      tr.insertCell().textContent = k.date;
      tr.insertCell().textContent = fmt(k.dv01,8);
      return tr;
    }));
    $("demandTab").disabled = !q.demand;
    $("slider").value = 20;
    chart();
    $("results").hidden = false;
    $("export").disabled = false;
  } catch (e) { if (current === revision) put("error",e.message); }
}
function chart() {
  const q = result, rows = q.scenarios, i = +$("slider").value, row = rows[i];
  const axis = q.risk_basis === "continuous_zero" ? "Parallel curve shift" : "Yield shift";
  $("priceTab").setAttribute("aria-pressed",!demand);
  $("demandTab").setAttribute("aria-pressed",demand);
  put("caption", demand ? axis + " (bp) · Estimated quantity · Elasticity " + fmt(q.demand.elasticity,3)
    + (q.demand.r_squared != null ? " · R² " + fmt(q.demand.r_squared,3) : " · Supplied model") +
    (q.demand.target_price ? " · Target quantity price " + fmt(q.demand.target_price,4) : "") :
    axis + " (bp) · Clean price per 100 original face");
  const values = rows.map(r => Number(demand ? r.quantity : r.clean));
  const low = Math.min(...values), high = Math.max(...values), span = high-low || 1;
  const x = j => 88+602*j/40, y = v => 181-157*(v-low)/span;
  const path = values.map((v,j) => (j ? "L":"M")+x(j)+" "+y(v)).join(" ");
  let svg = '<defs><linearGradient id="fill" x2="0" y2="1"><stop stop-color="#ef763e" stop-opacity=".23"/><stop offset="1" stop-color="#ef763e" stop-opacity=".015"/></linearGradient></defs>';
  for (let j=0;j<=4;j++) {
    const v = low+span*j/4, h = y(v);
    svg += `<path d="M88 ${h}H690" stroke="#e6ebf0"/><text x="77" y="${h+4}" text-anchor="end">${fmt(v,demand?0:2)}</text>
      <text x="${x(j*10)}" y="207" text-anchor="middle">${signed(+rows[j*10].bps)}</text>`;
  }
  $("plot").innerHTML = svg + `<path d="${path} L690 181 H88 Z" fill="url(#fill)"/>
    <path d="${path}" fill="none" stroke="#db5725" stroke-width="3"/>
    <path d="M${x(i)} 12V181" stroke="#6d7785" stroke-dasharray="4 4"/>
    <circle cx="${x(i)}" cy="${y(values[i])}" r="6" fill="#d84b18" stroke="white" stroke-width="2"/>`;
  put("move",signed(+row.bps)+" bp  ·  "+(demand ? fmt(row.quantity,2)+" units" : fmt(row.clean,6)+" clean"));
  put("point","Position P&L  "+fmt(row.pnl,2));
}
$("slider").oninput = chart;
$("plot").onpointermove = e => {
  const rect = $("plot").getBoundingClientRect();
  $("slider").value = Math.round(((e.clientX-rect.left)*720/rect.width-88)*40/602);
  chart();
};
$("priceTab").onclick = () => { demand=false; chart(); };
$("demandTab").onclick = () => { demand=true; chart(); };
$("terms").oninput = () => { invalidate(); put("error","Reprice to update the valuation."); };
$("terms").onsubmit = e => { e.preventDefault(); reprice(); };
$("example").onchange = e => load(book[e.target.value]);
$("edit").onclick = () => {
  sync(); $("json").value = JSON.stringify(request,null,2); put("syntax",""); $("editor").showModal();
};
$("cancel").onclick = () => $("editor").close();
$("apply").onclick = () => {
  try { load(parse($("json").value)); $("editor").close(); }
  catch(e) { put("syntax",e.message); }
};
$("export").onclick = () => {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([JSON.stringify({request,result},null,2)],{type:"application/json"}));
  a.download = "parline-valuation.json"; a.click(); setTimeout(()=>URL.revokeObjectURL(a.href),1000);
};
fetch("/examples").then(r=>r.text()).then(text=>{
  book = text.trim().split("\n").map(parse);
  book.forEach((r,i)=>$("example").add(new Option(r.id,i)));
  load(book[0]);
}).catch(e=>put("error",e.message));
