import hashlib
import json
import os
from time import time
from flask import Flask, request, render_template_string

NAMA_FILE_DB = "data_blockchain.json"

class Blockchain:
    def __init__(self):
        self.chain = []
        self.transaksi_tertunda = []
        
        # Cek apakah sudah ada file penyimpanan dari sesi sebelumnya
        if os.path.exists(NAMA_FILE_DB):
            self.muat_dari_file()
        else:
            # Jika belum ada, buat Genesis Block dan simpan
            self.buat_blok(proof=100, hash_sebelumnya='0')

    def simpan_ke_file(self):
        with open(NAMA_FILE_DB, 'w') as file:
            json.dump(self.chain, file, indent=4)

    def muat_dari_file(self):
        with open(NAMA_FILE_DB, 'r') as file:
            self.chain = json.load(file)

    def validasi_rantai(self):
        # Mengecek apakah isi file JSON pernah diubah/dimanipulasi secara ilegal
        for i in range(1, len(self.chain)):
            blok_sekarang = self.chain[i]
            blok_sebelumnya = self.chain[i - 1]

            # 1. Cek apakah hash blok sebelumnya cocok dengan catatan di blok sekarang
            if blok_sekarang['hash_sebelumnya'] != self.hash(blok_sebelumnya):
                return False, f"BAHAYA! Data pada Blok #{blok_sebelumnya['index']} telah dimanipulasi!"

            # 2. Cek apakah bukti mining (Proof of Work) sah
            if not self.validasi_proof(blok_sebelumnya['proof'], blok_sekarang['proof']):
                return False, f"BAHAYA! Proof of Work pada Blok #{blok_sekarang['index']} tidak valid!"

        return True, "AMAN! Seluruh rantai blok asli dan tidak pernah dimanipulasi."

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
        # Otomatis simpan ke penyimpanan HP setiap kali blok baru tercipta
        self.simpan_ke_file()
        return blok

    def hitung_saldo(self, nama_pengguna):
        saldo = 0
        for blok in self.chain:
            for tx in blok['transaksi']:
                if tx['penerima'] == nama_pengguna:
                    saldo += tx['jumlah']
                if tx['pengirim'] == nama_pengguna:
                    saldo -= tx['jumlah']
        for tx in self.transaksi_tertunda:
            if tx['pengirim'] == nama_pengguna:
                saldo -= tx['jumlah']
        return saldo

    def tambah_transaksi(self, pengirim, penerima, jumlah):
        if jumlah <= 0:
            return False, "Jumlah koin harus lebih dari 0!"

        if pengirim != "SISTEM_REWARD":
            saldo_saat_ini = self.hitung_saldo(pengirim)
            if saldo_saat_ini < jumlah:
                return False, f"DITOLAK! Saldo {pengirim} hanya {saldo_saat_ini} koin (butuh {jumlah} koin)."

        self.transaksi_tertunda.append({
            'pengirim': pengirim,
            'penerima': penerima,
            'jumlah': jumlah,
        })
        blok_tujuan = self.chain[-1]['index'] + 1
        return True, f"Transaksi masuk antrean Blok #{blok_tujuan}!"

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
    <title>GeoMiningGlobal Persistent Node</title>
    <style>
        body { font-family: sans-serif; background: #121212; color: #eee; padding: 15px; }
        .card { background: #1e1e1e; padding: 15px; border-radius: 10px; margin-bottom: 15px; border: 1px solid #333; }
        input, button { width: 100%; padding: 10px; margin-top: 8px; border-radius: 6px; border: none; box-sizing: border-box; }
        input { background: #2c2c2c; color: #fff; }
        button { background: #00c853; color: #000; font-weight: bold; cursor: pointer; }
        .btn-mine { background: #ffab00; }
        .btn-audit { background: #ab47bc; color: #fff; }
        .alert { padding: 12px; background: #263238; border-left: 4px solid #00c853; margin-bottom: 15px; }
        pre { background: #000; padding: 10px; border-radius: 6px; overflow-x: auto; font-size: 12px; }
    </style>
</head>
<body>
    <h2>GeoMiningGlobal Explorer</h2>
    {% if pesan %}<div class="alert">{{ pesan }}</div>{% endif %}

    <div class="card">
        <h3>1. Tambang Blok (Tersimpan Permanen)</h3>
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
        <h3>3. Cek Saldo & Audit Keamanan</h3>
        <form action="/saldo-web" method="post">
            <input type="text" name="nama" placeholder="Masukkan Nama Pengguna" required>
            <button type="submit" style="background:#29b6f6;">Cek Saldo</button>
        </form>
        <form action="/audit-web" method="post" style="margin-top:10px;">
            <button type="submit" class="btn-audit">Audit Integritas Rantai Blok</button>
        </form>
    </div>

    <div class="card">
        <h3>Database Rantai Blok ({{ chain|length }} Blok)</h3>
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
    pesan = f"Blok #{blok['index']} ditambang oleh {miner} dan tersimpan permanen ke {NAMA_FILE_DB}!"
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

@app.route('/audit-web', methods=['POST'])
def audit_web():
    valid, pesan = geo_chain.validasi_rantai()
    return render_template_string(HTML_DASHBOARD, pesan=pesan, chain=geo_chain.chain, chain_json=json.dumps(geo_chain.chain, indent=2))

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000)
