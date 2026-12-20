import hashlib
import json
from time import time
from flask import Flask, request, render_template_string

# --- JARINGAN LAYER 1 (KEAMANAN UTAMA & MINING) ---
class Layer1Chain:
    def __init__(self):
        self.chain = []
        self.data_tertunda = []
        # Genesis Block Layer 1
        self.buat_blok_l1(proof=100, hash_sebelumnya='0')

    def buat_blok_l1(self, proof, hash_sebelumnya=None):
        blok = {
            'index_l1': len(self.chain) + 1,
            'timestamp': time(),
            'data_rollup_l2': self.data_tertunda,
            'proof': proof,
            'hash_sebelumnya': hash_sebelumnya or self.hash(self.chain[-1]),
        }
        self.data_tertunda = []
        self.chain.append(blok)
        return blok

    def terima_batch_l2(self, batch_ringkasan):
        self.data_tertunda.append(batch_ringkasan)
        return self.chain[-1]['index_l1'] + 1

    def proof_of_work(self, proof_terakhir):
        proof = 0
        while not self.validasi_proof(proof_terakhir, proof):
            proof += 1
        return proof

    @staticmethod
    def validasi_proof(proof_terakhir, proof):
        tebakan = f'{proof_terakhir}{proof}'.encode()
        return hashlib.sha256(tebakan).hexdigest()[:4] == "0000"

    @staticmethod
    def hash(blok):
        blok_string = json.dumps(blok, sort_keys=True).encode()
        return hashlib.sha256(blok_string).hexdigest()

# --- JARINGAN LAYER 2 (TRANSAKSI CEPAT & ROLLUP) ---
class Layer2Rollup:
    def __init__(self, jaringan_l1):
        self.l1 = jaringan_l1
        self.transaksi_l2_aktif = [] # Transaksi cepat yang belum dikirim ke L1
        self.riwayat_batch = []

    def transaksi_instan(self, pengirim, penerima, jumlah):
        tx = {
            'id_tx': len(self.transaksi_l2_aktif) + 1,
            'pengirim': pengirim,
            'penerima': penerima,
            'jumlah': jumlah,
            'status': 'Terverifikasi Instan di L2'
        }
        self.transaksi_l2_aktif.append(tx)
        return tx

    def gulung_dan_kirim_ke_l1(self):
        if not self.transaksi_l2_aktif:
            return False, "Tidak ada transaksi baru di Layer 2 untuk digulung (Rollup)!"

        # 1. Buat State Root (1 kode hash yang mewakili SEMUA transaksi di L2)
        semua_tx_string = json.dumps(self.transaksi_l2_aktif, sort_keys=True).encode()
        state_root_hash = hashlib.sha256(semua_tx_string).hexdigest()

        # 2. Bungkus menjadi 1 paket ringkas (Batch)
        paket_batch = {
            'nomor_batch': len(self.riwayat_batch) + 1,
            'jumlah_transaksi_l2': len(self.transaksi_l2_aktif),
            'state_root_hash': state_root_hash,
            'ringkasan_transaksi': self.transaksi_l2_aktif
        }

        # 3. Kirim paket ke antrean L1 dan langsung lakukan Mining L1 untuk menguncinya
        self.l1.terima_batch_l2(paket_batch)
        proof_baru = self.l1.proof_of_work(self.l1.chain[-1]['proof'])
        blok_l1_baru = self.l1.buat_blok_l1(proof_baru)

        # 4. Bersihkan antrean aktif L2 karena sudah aman di L1
        self.riwayat_batch.append(paket_batch)
        jumlah_digulung = len(self.transaksi_l2_aktif)
        self.transaksi_l2_aktif = []

        return True, f"ROLLUP SUKSES! {jumlah_digulung} transaksi L2 digabung menjadi 1 hash dan dikunci di Blok Layer 1 #{blok_l1_baru['index_l1']}!"

# --- SERVER DASHBOARD LAYER 1 + LAYER 2 ---
app = Flask(__name__)
l1_chain = Layer1Chain()
l2_network = Layer2Rollup(l1_chain)

HTML_L2 = """
<!DOCTYPE html>
<html>
<head>
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>GeoMiningGlobal L1 + L2 Rollup</title>
    <style>
        body { font-family: sans-serif; background: #0f172a; color: #f8fafc; padding: 15px; }
        .card { background: #1e293b; padding: 15px; border-radius: 10px; margin-bottom: 15px; border: 1px solid #334155; }
        .badge-l2 { background: #38bdf8; color: #000; padding: 3px 8px; border-radius: 4px; font-size: 12px; font-weight: bold; }
        .badge-l1 { background: #f59e0b; color: #000; padding: 3px 8px; border-radius: 4px; font-size: 12px; font-weight: bold; }
        input, button { width: 100%; padding: 10px; margin-top: 8px; border-radius: 6px; border: none; box-sizing: border-box; }
        input { background: #0f172a; color: #fff; border: 1px solid #475569; }
        button { font-weight: bold; cursor: pointer; }
        .btn-l2 { background: #38bdf8; color: #000; }
        .btn-rollup { background: #f59e0b; color: #000; }
        .alert { padding: 12px; background: #064e3b; border-left: 4px solid #10b981; margin-bottom: 15px; }
        pre { background: #020617; padding: 10px; border-radius: 6px; overflow-x: auto; font-size: 11px; }
    </style>
</head>
<body>
    <h2>GeoMiningGlobal <span class="badge-l2">L2 Rollup</span></h2>
    {% if pesan %}<div class="alert">{{ pesan }}</div>{% endif %}

    <div class="card">
        <h3><span class="badge-l2">LAYER 2</span> 1. Transaksi Cepat (Tanpa Mining)</h3>
        <form action="/tx-l2" method="post">
            <input type="text" name="pengirim" placeholder="Pengirim (cth: Nisfuridhani)" required>
            <input type="text" name="penerima" placeholder="Penerima (cth: Budi)" required>
            <input type="number" name="jumlah" placeholder="Jumlah Koin" required>
            <button type="submit" class="btn-l2">Kirim Instan di Layer 2</button>
        </form>
        <p style="font-size:13px; color:#94a3b8;">Antrean Transaksi di L2 saat ini: <b>{{ tx_l2|length }} transaksi</b></p>
        <pre>{{ tx_l2_json }}</pre>
    </div>

    <div class="card">
        <h3><span class="badge-l1">LAYER 1</span> 2. Gulung & Kunci ke L1 (Rollup)</h3>
        <p style="font-size:13px; color:#cbd5e1;">Gabungkan semua transaksi di atas menjadi 1 bukti kriptografi dan simpan permanen ke Blok Layer 1.</p>
        <form action="/rollup" method="post">
            <button type="submit" class="btn-rollup">Jalankan Rollup & Mining ke Layer 1</button>
        </form>
    </div>

    <div class="card">
        <h3><span class="badge-l1">LAYER 1</span> Rantai Utama ({{ chain_l1|length }} Blok)</h3>
        <pre>{{ chain_l1_json }}</pre>
    </div>
</body>
</html>
"""

@app.route('/', methods=['GET'])
def index():
    return render_template_string(
        HTML_L2,
        tx_l2=l2_network.transaksi_l2_aktif,
        tx_l2_json=json.dumps(l2_network.transaksi_l2_aktif, indent=2),
        chain_l1=l1_chain.chain,
        chain_l1_json=json.dumps(l1_chain.chain, indent=2)
    )

@app.route('/tx-l2', methods=['POST'])
def kirim_l2():
    pengirim = request.form.get('pengirim')
    penerima = request.form.get('penerima')
    jumlah = int(request.form.get('jumlah'))
    l2_network.transaksi_instan(pengirim, penerima, jumlah)
    pesan = f"Transaksi {pengirim} -> {penerima} ({jumlah} koin) diproses INSTAN di Layer 2!"
    return render_template_string(
        HTML_L2,
        pesan=pesan,
        tx_l2=l2_network.transaksi_l2_aktif,
        tx_l2_json=json.dumps(l2_network.transaksi_l2_aktif, indent=2),
        chain_l1=l1_chain.chain,
        chain_l1_json=json.dumps(l1_chain.chain, indent=2)
    )

@app.route('/rollup', methods=['POST'])
def proses_rollup():
    sukses, pesan = l2_network.gulung_dan_kirim_ke_l1()
    return render_template_string(
        HTML_L2,
        pesan=pesan,
        tx_l2=l2_network.transaksi_l2_aktif,
        tx_l2_json=json.dumps(l2_network.transaksi_l2_aktif, indent=2),
        chain_l1=l1_chain.chain,
        chain_l1_json=json.dumps(l1_chain.chain, indent=2)
    )

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000)
