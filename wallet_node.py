import hashlib
import json
import os
import secrets
from time import time
from flask import Flask, request, render_template_string, redirect, url_for, flash

DATA_FILE = 'blockchain.json'
REWARD_MINING = 10

# ==================== KRIPTOGRAFI SECP256K1 (seperti Bitcoin) ====================
P = 0xfffffffffffffffffffffffffffffffffffffffffffffffffffffffefffffc2f
N = 0xfffffffffffffffffffffffebaaedce6af48a03bbfd25e8cd0364141
Gx = 0x79be667ef9dcbbac55a06295ce870b07029bfcdb2dce28d959f2815b16f81798
Gy = 0x483ada7726a3c4655da4fbfc0e1108a8fd17b448a68554199c47d08ffb10d4b8
G = (Gx, Gy)

def tambah_titik(p, q):
    if p is None:
        return q
    if q is None:
        return p
    x1, y1 = p
    x2, y2 = q
    if x1 == x2 and y1 != y2:
        return None
    if p == q:
        m = (3 * x1 * x1) * pow(2 * y1, -1, P) % P
    else:
        m = (y2 - y1) * pow(x2 - x1, -1, P) % P
    x3 = (m * m - x1 - x2) % P
    y3 = (m * (x1 - x3) - y1) % P
    return (x3, y3)

def kali_titik(k, titik):
    hasil = None
    tambah = titik
    while k:
        if k & 1:
            hasil = tambah_titik(hasil, tambah)
        tambah = tambah_titik(tambah, tambah)
        k >>= 1
    return hasil

def private_ke_public(private_hex):
    d = int(private_hex, 16)
    x, y = kali_titik(d, G)
    return f"{x:064x}{y:064x}"

def buat_wallet():
    while True:
        d = secrets.randbelow(N - 1) + 1
        private_hex = f"{d:064x}"
        public_hex = private_ke_public(private_hex)
        alamat = "GEO" + hashlib.sha256(bytes.fromhex(public_hex)).hexdigest()[:40]
        return private_hex, public_hex, alamat

def hash_data(data_string):
    return int(hashlib.sha256(data_string.encode()).hexdigest(), 16)

def tanda_tangani(private_hex, data_string):
    d = int(private_hex, 16)
    z = hash_data(data_string)
    while True:
        k = secrets.randbelow(N - 1) + 1
        x, _ = kali_titik(k, G)
        r = x % N
        if r == 0:
            continue
        s = (pow(k, -1, N) * (z + r * d)) % N
        if s == 0:
            continue
        return f"{r:064x}{s:064x}"

def verifikasi(public_hex, data_string, signature_hex):
    try:
        if len(public_hex) != 128 or len(signature_hex) != 128:
            return False
        x = int(public_hex[:64], 16)
        y = int(public_hex[64:], 16)
        if (y * y - x * x * x - 7) % P != 0:
            return False
        r = int(signature_hex[:64], 16)
        s = int(signature_hex[64:], 16)
        if not (1 <= r < N and 1 <= s < N):
            return False
        z = hash_data(data_string)
        w = pow(s, -1, N)
        u1 = (z * w) % N
        u2 = (r * w) % N
        titik = tambah_titik(kali_titik(u1, G), kali_titik(u2, (x, y)))
        return titik is not None and titik[0] % N == r
    except Exception:
        return False

# ==================== BLOCKCHAIN ====================
class Blockchain:
    def __init__(self):
        self.chain = []
        self.transaksi_tertunda = []
        self.muat_data()

    def muat_data(self):
        if os.path.exists(DATA_FILE):
            try:
                with open(DATA_FILE, 'r') as f:
                    data = json.load(f)
                    self.chain = data.get('chain', [])
                    self.transaksi_tertunda = data.get('transaksi_tertunda', [])
            except (json.JSONDecodeError, IOError):
                self.chain = []
                self.transaksi_tertunda = []
        if not self.chain:
            self.buat_blok(proof=100, hash_sebelumnya='0')

    def simpan_data(self):
        file_sementara = DATA_FILE + '.tmp'
        with open(file_sementara, 'w') as f:
            json.dump({
                'chain': self.chain,
                'transaksi_tertunda': self.transaksi_tertunda
            }, f, indent=2)
        os.replace(file_sementara, DATA_FILE)

    def buat_blok(self, proof, hash_sebelumnya=None):
        blok = {
            'index': len(self.chain) + 1,
            'timestamp': time(),
            'transaksi': list(self.transaksi_tertunda),
            'proof': proof,
            'hash_sebelumnya': hash_sebelumnya or self.hash(self.chain[-1]),
        }
        self.transaksi_tertunda = []
        self.chain.append(blok)
        self.simpan_data()
        return blok

    def hitung_saldo(self, public_key):
        public_key = public_key.strip()
        saldo = 0.0
        for blok in self.chain:
            for tx in blok['transaksi']:
                if tx['penerima'] == public_key:
                    saldo += tx['jumlah']
                if tx['pengirim'] == public_key:
                    saldo -= tx['jumlah']
        for tx in self.transaksi_tertunda:
            if tx['pengirim'] == public_key:
                saldo -= tx['jumlah']
        return round(saldo, 8)

    def nonce_berikutnya(self, public_key):
        nonce = 0
        for blok in self.chain:
            for tx in blok['transaksi']:
                if tx['pengirim'] == public_key:
                    nonce += 1
        for tx in self.transaksi_tertunda:
            if tx['pengirim'] == public_key:
                nonce += 1
        return nonce

    def tambah_transaksi(self, pengirim, penerima, jumlah, nonce=None, signature=None, is_reward=False):
        pengirim = pengirim.strip()
        penerima = penerima.strip()
        jumlah = round(float(jumlah), 8)

        if not pengirim or not penerima:
            return False, "Pengirim dan penerima tidak boleh kosong!"
        if pengirim == penerima:
            return False, "Tidak dapat mengirim koin ke diri sendiri!"
        if jumlah <= 0:
            return False, "Jumlah koin harus lebih dari 0!"

        if pengirim == "SISTEM_REWARD":
            if not is_reward:
                return False, "Transaksi DITOLAK! Pengirim tidak valid."
            if jumlah != REWARD_MINING:
                return False, "Transaksi DITOLAK! Reward tidak valid."
        else:
            # Wajib tanda tangan private key yang valid
            data = f"{pengirim}{penerima}{jumlah}{nonce}"
            if nonce is None or not signature or not verifikasi(pengirim, data, signature):
                return False, "Transaksi DITOLAK! Tanda tangan private key tidak valid!"
            # Anti replay: nonce harus urut
            if nonce != self.nonce_berikutnya(pengirim):
                return False, "Transaksi DITOLAK! Nonce tidak valid / transaksi duplikat!"
            saldo_saat_ini = self.hitung_saldo(pengirim)
            if saldo_saat_ini < jumlah:
                return False, f"Transaksi DITOLAK! Saldo hanya {saldo_saat_ini} koin (butuh {jumlah} koin)."

        self.transaksi_tertunda.append({
            'pengirim': pengirim,
            'penerima': penerima,
            'jumlah': jumlah,
            'nonce': nonce,
            'signature': signature,
        })
        self.simpan_data()
        blok_tujuan = self.chain[-1]['index'] + 1
        return True, f"Transaksi BERHASIL masuk antrean Blok #{blok_tujuan}!"

    def proof_of_work(self, proof_terakhir):
        proof = 0
        while not self.validasi_proof(proof_terakhir, proof):
            proof += 1
        return proof

    @staticmethod
    def validasi_proof(proof_terakhir, proof):
        tebakan = f'{proof_terakhir}{proof}'.encode()
        hasil_hash = hashlib.sha256(tebakan).hexdigest()
        return hasil_hash[:4] == "0000"

    @staticmethod
    def hash(blok):
        blok_string = json.dumps(blok, sort_keys=True).encode()
        return hashlib.sha256(blok_string).hexdigest()

    def validasi_rantai(self):
        saldo = {}
        for i in range(1, len(self.chain)):
            blok_sekarang = self.chain[i]
            blok_sebelumnya = self.chain[i - 1]
            if blok_sekarang['hash_sebelumnya'] != self.hash(blok_sebelumnya):
                return False
            if not self.validasi_proof(blok_sebelumnya['proof'], blok_sekarang['proof']):
                return False
            jumlah_reward = 0
            for tx in blok_sekarang['transaksi']:
                if tx['pengirim'] == "SISTEM_REWARD":
                    jumlah_reward += 1
                    if tx['jumlah'] != REWARD_MINING or jumlah_reward > 1:
                        return False
                else:
                    data = f"{tx['pengirim']}{tx['penerima']}{tx['jumlah']}{tx.get('nonce')}"
                    if not verifikasi(tx['pengirim'], data, tx.get('signature') or ''):
                        return False
                    if saldo.get(tx['pengirim'], 0) < tx['jumlah']:
                        return False
                    saldo[tx['pengirim']] = saldo.get(tx['pengirim'], 0) - tx['jumlah']
                saldo[tx['penerima']] = saldo.get(tx['penerima'], 0) + tx['jumlah']
        return True

# ==================== WEB ====================
app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY', secrets.token_hex(32))
geo_chain = Blockchain()

HTML_DASHBOARD = """
<!DOCTYPE html>
<html lang="id">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>GeoMiningGlobal Node</title>
<style>
body { font-family: sans-serif; background: #121212; color: #eee; padding: 15px; max-width: 800px; margin: auto; }
.card { background: #1e1e1e; padding: 15px; border-radius: 10px; margin-bottom: 15px; border: 1px solid #333; }
input, button { width: 100%; padding: 10px; margin-top: 8px; border-radius: 6px; border: none; box-sizing: border-box; }
input { background: #2c2c2c; color: #fff; }
button { background: #00c853; color: #000; font-weight: bold; cursor: pointer; }
.btn-mine { background: #ffab00; }
.btn-check { background: #29b6f6; }
.btn-wallet { background: #ab47bc; color: #fff; }
.alert { padding: 12px; background: #263238; border-left: 4px solid #00c853; margin-bottom: 15px; border-radius: 4px; word-break: break-all; }
.status-badge { display: inline-block; padding: 4px 8px; border-radius: 4px; font-size: 12px; background: #1b5e20; color: #a5d6a7; }
.status-invalid { background: #b71c1c; color: #ffcdd2; }
pre { background: #000; padding: 10px; border-radius: 6px; overflow-x: auto; font-size: 12px; max-height: 400px; }
small { color: #aaa; }
</style>
</head>
<body>
<h2>GeoMiningGlobal Explorer
{% if is_valid %}<span class="status-badge">Rantai Valid</span>
{% else %}<span class="status-badge status-invalid">Rantai Tidak Valid!</span>{% endif %}
</h2>

{% with messages = get_flashed_messages() %}
{% if messages %}{% for message in messages %}
<div class="alert">{{ message }}</div>
{% endfor %}{% endif %}
{% endwith %}

<div class="card">
<h3>0. Buat Wallet Baru</h3>
<small>Simpan Private Key baik-baik. Hilang = koin hilang selamanya.</small>
<form action="/buat-wallet" method="post">
<button type="submit" class="btn-wallet">Buat Wallet Baru</button>
</form>
</div>

<div class="card">
<h3>1. Tambang Blok (Reward 10 Koin)</h3>
<form action="/mine-web" method="post">
<input type="text" name="miner" placeholder="Public Key Penambang" required>
<button type="submit" class="btn-mine">Mining Blok Baru</button>
</form>
</div>

<div class="card">
<h3>2. Kirim Koin (Wajib Private Key)</h3>
<form action="/kirim-web" method="post">
<input type="password" name="private_key" placeholder="Private Key Pengirim" required>
<input type="text" name="penerima" placeholder="Public Key Penerima" required>
<input type="number" step="any" min="0.00000001" name="jumlah" placeholder="Jumlah Koin (cth: 2.5)" required>
<button type="submit">Tanda Tangani &amp; Kirim</button>
</form>
</div>

<div class="card">
<h3>3. Cek Saldo Dompet</h3>
<form action="/saldo-web" method="post">
<input type="text" name="nama" placeholder="Masukkan Public Key" required>
<button type="submit" class="btn-check">Cek Saldo</button>
</form>
</div>

<div class="card">
<h3>Transaksi Tertunda / Mempool ({{ pending|length }})</h3>
<pre>{{ pending_json }}</pre>
</div>

<div class="card">
<h3>Rantai Blok Saat Ini ({{ chain|length }} Blok)</h3>
<pre>{{ chain_json }}</pre>
</div>
</body>
</html>
"""

@app.route('/', methods=['GET'])
def home():
    return render_template_string(
        HTML_DASHBOARD,
        chain=geo_chain.chain,
        chain_json=json.dumps(geo_chain.chain, indent=2),
        pending=geo_chain.transaksi_tertunda,
        pending_json=json.dumps(geo_chain.transaksi_tertunda, indent=2),
        is_valid=geo_chain.validasi_rantai()
    )

@app.route('/buat-wallet', methods=['POST'])
def buat_wallet_web():
    private_key, public_key, alamat = buat_wallet()
    flash(f"WALLET BARU DIBUAT! Alamat: {alamat} | Public Key: {public_key} | Private Key (RAHASIA): {private_key}")
    return redirect(url_for('home'))

@app.route('/mine-web', methods=['POST'])
def mine_web():
    miner = request.form.get('miner', '').strip()
    if len(miner) != 128:
        flash("Mining DITOLAK! Masukkan Public Key yang valid (buat wallet dulu).")
        return redirect(url_for('home'))
    proof_baru = geo_chain.proof_of_work(geo_chain.chain[-1]['proof'])
    geo_chain.tambah_transaksi("SISTEM_REWARD", miner, REWARD_MINING, is_reward=True)
    blok = geo_chain.buat_blok(proof_baru)
    flash(f"Sukses! Blok #{blok['index']} ditambang (+10 koin).")
    return redirect(url_for('home'))

@app.route('/kirim-web', methods=['POST'])
def kirim_web():
    private_key = request.form.get('private_key', '').strip()
    penerima = request.form.get('penerima', '').strip()
    try:
        jumlah = round(float(request.form.get('jumlah', 0)), 8)
        pengirim = private_ke_public(private_key)
    except Exception:
        flash("Private Key atau jumlah koin tidak valid!")
        return redirect(url_for('home'))

    nonce = geo_chain.nonce_berikutnya(pengirim)
    data = f"{pengirim}{penerima}{jumlah}{nonce}"
    signature = tanda_tangani(private_key, data)

    _, pesan = geo_chain.tambah_transaksi(pengirim, penerima, jumlah, nonce=nonce, signature=signature)
    flash(pesan)
    return redirect(url_for('home'))

@app.route('/saldo-web', methods=['POST'])
def saldo_web():
    nama = request.form.get('nama', '').strip()
    if not nama:
        flash("Masukkan Public Key untuk mengecek saldo!")
        return redirect(url_for('home'))
    saldo = geo_chain.hitung_saldo(nama)
    flash(f"Saldo dompet saat ini: {saldo} koin.")
    return redirect(url_for('home'))

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=False)