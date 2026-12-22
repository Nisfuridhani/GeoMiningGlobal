<!DOCTYPE html>
<html lang="id">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Bonding Curve GMC</title>
<style>
  body{font-family:system-ui,sans-serif;background:#0f1115;color:#eee;margin:0;padding:16px;max-width:520px;margin:auto}
  .card{background:#1a1d24;border:1px solid #2a2e38;border-radius:14px;padding:16px;margin-bottom:14px}
  input,select,button{width:100%;padding:12px;border-radius:10px;border:1px solid #2a2e38;background:#12141a;color:#eee;font-size:16px;box-sizing:border-box;margin-top:8px}
  button{background:#f0b90b;color:#111;font-weight:700;border:none;cursor:pointer}
  button.alt{background:#2a2e38;color:#eee}
  .row{display:flex;justify-content:space-between;padding:4px 0;font-size:14px}
  .muted{color:#9aa0ae;font-size:13px}
  .token{cursor:pointer}
  .token:hover{border-color:#f0b90b}
  .sel{border-color:#f0b90b}
</style>
</head>
<body>
<h2>Bonding Curve GMC</h2>
<div class="card">
  <div class="row"><span>Saldo GMC kamu</span><b id="bal">-</b></div>
  <div class="muted">Simulasi off-chain. Saldo awal 1.000 GMC.</div>
  <button class="alt" onclick="resetAll()">Reset simulasi</button>
</div>

<div class="card">
  <h3>Deploy Token (10 GMC)</h3>
  <input id="tname" placeholder="Nama token, misal Kucing Coin">
  <input id="tsym" placeholder="Simbol, misal KUCING" maxlength="10">
  <select id="tsupply">
    <option value="100000000">100M</option>
    <option value="1000000000" selected>1B</option>
    <option value="10000000000">10B</option>
    <option value="100000000000">100B</option>
  </select>
  <button onclick="deployToken()">Deploy, bayar 10 GMC</button>
</div>

<div id="list"></div>

<div class="card" id="trade" style="display:none">
  <h3 id="tradeTitle">-</h3>
  <div class="row"><span>Harga per token</span><b id="tprice">-</b></div>
  <div class="row"><span>Nilai pasar</span><b id="tmcap">-</b></div>
  <div class="row"><span>Cadangan kurva</span><b id="treserve">-</b></div>
  <div class="row"><span>Token kamu</span><b id="thold">-</b></div>
  <input id="amt" type="number" step="any" placeholder="Jumlah GMC untuk beli / token untuk jual">
  <div class="muted" id="preview"></div>
  <button onclick="buy()">Beli pakai GMC</button>
  <button class="alt" onclick="sell()">Jual token ke kurva</button>
</div>

<script>
// ===== Aturan program (ini yang nanti pindah ke kontrak) =====
const DEPLOY_FEE = 10;          // GMC, utuh masuk cadangan kurva
const VIRTUAL_GMC = 100;        // cadangan virtual, menentukan nilai pasar awal
const SUPPLY_OPTIONS = [1e8, 1e9, 1e10, 1e11]; // 100M, 1B, 10B, 100B

// Harga token = cadangan virtual GMC / cadangan virtual token
function price(t){ return t.vGmc / t.vToken; }

// Beli: masuk dx GMC, keluar token (rumus produk konstan)
function quoteBuy(t, dx){
  const out = t.vToken * dx / (t.vGmc + dx);
  return out;
}
// Jual: masuk dy token, keluar GMC
function quoteSell(t, dy){
  const out = t.vGmc * dy / (t.vToken + dy);
  return out;
}

// ===== Penyimpanan off-chain (nanti diganti kontrak) =====
let S = JSON.parse(localStorage.getItem('bonding') || 'null')
  || { balance: 1000, tokens: [], selected: null };
function save(){ localStorage.setItem('bonding', JSON.stringify(S)); }

function deployToken(){
  const name = document.getElementById('tname').value.trim();
  const sym  = document.getElementById('tsym').value.trim().toUpperCase();
  const supply = Number(document.getElementById('tsupply').value);
  if(!name || !sym) return alert('Isi nama dan simbol dulu');
  if(!SUPPLY_OPTIONS.includes(supply)) return alert('Supply tidak valid');
  if(S.balance < DEPLOY_FEE) return alert('GMC tidak cukup, perlu 10 GMC');
  S.balance -= DEPLOY_FEE;
  S.tokens.push({
    name, sym, supply,
    vGmc: VIRTUAL_GMC,     // virtual, buat hitung harga
    vToken: supply,        // 100% supply di kurva, pembuat 0%
    reserve: DEPLOY_FEE,   // cadangan asli, mulai dari biaya deploy
    holding: 0,            // token milik kamu
    created: Date.now()
  });
  S.selected = S.tokens.length - 1;
  save(); render();
}

function buy(){
  const t = S.tokens[S.selected]; if(!t) return;
  const dx = Number(document.getElementById('amt').value);
  if(!(dx > 0)) return alert('Isi jumlah GMC');
  if(S.balance < dx) return alert('Saldo GMC tidak cukup');
  const out = quoteBuy(t, dx);
  t.vGmc += dx; t.vToken -= out;
  t.reserve += dx; t.holding += out;
  S.balance -= dx;
  save(); render();
}

function sell(){
  const t = S.tokens[S.selected]; if(!t) return;
  const dy = Number(document.getElementById('amt').value);
  if(!(dy > 0)) return alert('Isi jumlah token');
  if(t.holding < dy) return alert('Token kamu tidak cukup');
  const out = quoteSell(t, dy);
  if(out > t.reserve - DEPLOY_FEE) return alert('Cadangan kurva tidak cukup');
  t.vGmc -= out; t.vToken += dy;
  t.reserve -= out; t.holding -= dy;
  S.balance += out;
  save(); render();
}

function resetAll(){
  if(confirm('Reset semua simulasi?')){
    S = { balance: 1000, tokens: [], selected: null };
    save(); render();
  }
}

function fmt(n, d=6){
  return Number(n).toLocaleString('id-ID', {maximumFractionDigits:d});
}

function render(){
  document.getElementById('bal').textContent = fmt(S.balance) + ' GMC';
  const list = document.getElementById('list');
  list.innerHTML = S.tokens.map((t,i)=>`
    <div class="card token ${i===S.selected?'sel':''}" onclick="S.selected=${i};save();render()">
      <div class="row"><b>${t.name} (${t.sym})</b><span>${fmt(price(t),10)} GMC</span></div>
      <div class="row muted"><span>Supply ${fmt(t.supply,0)}</span>
      <span>Cadangan ${fmt(t.reserve,2)} GMC</span></div>
    </div>`).join('') || '<div class="card muted">Belum ada token. Deploy yang pertama di atas.</div>';

  const t = S.tokens[S.selected];
  document.getElementById('trade').style.display = t ? 'block' : 'none';
  if(t){
    document.getElementById('tradeTitle').textContent = t.name + ' (' + t.sym + ')';
    document.getElementById('tprice').textContent = fmt(price(t),10) + ' GMC';
    document.getElementById('tmcap').textContent = fmt(price(t)*t.supply,2) + ' GMC';
    document.getElementById('treserve').textContent = fmt(t.reserve,4) + ' GMC';
    document.getElementById('thold').textContent = fmt(t.holding,2) + ' ' + t.sym;
  }
}

document.getElementById('amt').addEventListener('input', e=>{
  const t = S.tokens[S.selected]; if(!t) return;
  const v = Number(e.target.value);
  document.getElementById('preview').textContent = v > 0
    ? 'Beli: dapat ±' + fmt(quoteBuy(t,v),2) + ' ' + t.sym +
      ' | Jual: dapat ±' + fmt(quoteSell(t,v),6) + ' GMC'
    : '';
});

render();
</script>
</body>
</html>