import hashlib
import json
from time import time
from flask import Flask, jsonify, request, render_template_string

class Blockchain:
    def __init__(self):
        self.chain = []
        self.transaksi_tertunda = []
        # Membuat Genesis Block
        self.buat_blok(proof=100, hash_sebelumnya='0')

    def buat_blok(self, proof, hash_sebelumnya=None):
        blok = {
            'index': len(self.chain) + 1,
            'timestamp': time(),
            'transaksi': self.transaksi_tertunda,
            'proof': proof,
            'hash_sebelumnya': hash_sebelumnya or self.hash(self.chain[-1]),
        }
        self.transaksi_tertunda = []
        self.chain.append(blok)
        return blok

    def hitung_saldo(self, nama_pengguna):
        saldo = 0
        # 1. Hitung dari semua blok yang sudah disahkan
        for blok in self.chain:
            for tx in blok['transaksi']:
                if tx['penerima'] == nama_pengguna:
                    saldo += tx['jumlah']
                if tx['pengirim'] == nama_pengguna:
                    saldo -= tx['jumlah']
        # 2. Hitung juga transaksi yang masih mengantre (mempool) agar tidak double-spending
        for tx in self.transaksi_tertunda:
            if tx['pengirim'] == nama_pengguna:
                saldo -= tx['jumlah']
        return saldo

    def tambah_transaksi(self, pengirim, penerima, jumlah):
        if jumlah <= 0:
            return False, "Jumlah koin harus lebih dari 0!"

        # Cek saldo jika bukan hadiah dari sistem
        if pengirim != "SISTEM_REWARD":
            saldo_saat_ini = self.hitung_saldo(pengirim)
            if saldo_saat_ini < jumlah:
                return False, f"Transaksi DITOLAK! Saldo {pengirim} hanya {saldo_saat_ini} koin (butuh {jumlah} koin)."

        self.transaksi_tertunda.append({
            'pengirim': pengirim,
            'penerima': penerima,
            'jumlah': jumlah,
        })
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

# --- SERVER WEB & DASHBOARD INTERAKTIF ---
app = Flask(__name__)
geo_chain = Blockchain()

HTML_DASHBOARD = """
<!DOCTYPE html>
<html>
<head>
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>GeoMiningGlobal Node</title>
    <style>
        body { font-family: sans-serif; background: #121212; color: #eee; padding: 15px; }
        .card { background: #1e1e1e; padding: 15px; border-radius: 10px; margin-bottom: 15px; border: 1px solid #333; }
        input, button { width: 100%; padding: 10px; margin-top: 8px; border-radius: 6px; border: none; box-sizing: border-box; }
        input { background: #2c2c2c; color: #fff; }
        button { background: #00c853; color: #000; font-weight: bold; cursor: pointer; }
        .btn-mine { background: #ffab00; }
        .alert { padding: 10px; background: #263238; border-left: 4px solid #00c853; margin-bottom: 15px; }
        pre { background: #000; padding: 10px; border-radius: 6px; overflow-x: auto; font-size: 12px; }
    </style>
</head>
<body>
    <h2>GeoMiningGlobal Explorer</h2>
    {% if pesan %}<div class="alert">{{ pesan }}</div>{% endif %}

    <div class="card">
        <h3>1. Tambang Blok (Dapat 10 Koin)</h3>
        <form action="/mine-web" method="post">
            <input type="text" name="miner" placeholder="Nama Penambang (cth: Nisfuridhani)" required>
            <button type="submit" class="btn-mine">Mining Blok Baru</button>
        </form>
    </div>

    <div class="card">
        <h3>2. Kirim Koin</h3>
        <form action="/kirim-web" method="post">
            <input type="text" name="pengirim" placeholder="Pengirim (cth: Nisfuridhani)" required>
            <input type="text" name="penerima" placeholder="Penerima (cth: Budi)" required>
            <input type="number" name="jumlah" placeholder="Jumlah Koin" required>
            <button type="submit">Kirim Transaksi</button>
        </form>
    </div>

    <div class="card">
        <h3>3. Cek Saldo Dompet</h3>
        <form action="/saldo-web" method="post">
            <input type="text" name="nama" placeholder="Masukkan Nama Pengguna" required>
            <button type="submit" style="background:#29b6f6;">Cek Saldo</button>
        </form>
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
    return render_template_string(HTML_DASHBOARD, chain=geo_chain.chain, chain_json=json.dumps(geo_chain.chain, indent=2))

@app.route('/mine-web', methods=['POST'])
def mine_web():
    miner = request.form.get('miner')
    proof_baru = geo_chain.proof_of_work(geo_chain.chain[-1]['proof'])
    geo_chain.tambah_transaksi("SISTEM_REWARD", miner, 10)
    blok = geo_chain.buat_blok(proof_baru)
    pesan = f"Sukses! Blok #{blok['index']} ditambang oleh {miner} (+10 koin)."
    return render_template_string(HTML_DASHBOARD, pesan=pesan, chain=geo_chain.chain, chain_json=json.dumps(geo_chain.chain, indent=2))

@app.route('/kirim-web', methods=['POST'])
def kirim_web():
    pengirim = request.form.get('pengirim')
    penerima = request.form.get('penerima')
    jumlah = int(request.form.get('jumlah'))
    sukses, pesan = geo_chain.tambah_transaksi(pengirim, penerima, jumlah)
    return render_template_string(HTML_DASHBOARD, pesan=pesan, chain=geo_chain.chain, chain_json=json.dumps(geo_chain.chain, indent=2))

@app.route('/saldo-web', methods=['POST'])
def saldo_web():
    nama = request.form.get('nama')
    saldo = geo_chain.hitung_saldo(nama)
    pesan = f"Saldo dompet {nama} saat ini: {saldo} koin."
    return render_template_string(HTML_DASHBOARD, pesan=pesan, chain=geo_chain.chain, chain_json=json.dumps(geo_chain.chain, indent=2))

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000)
