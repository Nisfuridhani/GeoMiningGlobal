import hashlib
import json
from time import time
from flask import Flask, request, render_template_string
import ecdsa

class DompetKripto:
    @staticmethod
    def buat_dompet_baru():
        # Membuat Private Key (kunci rahasia) & Public Key (alamat dompet)
        sk = ecdsa.SigningKey.generate(curve=ecdsa.SECP256k1)
        vk = sk.get_verifying_key()
        private_key_hex = sk.to_string().hex()
        public_key_hex = vk.to_string().hex()
        return private_key_hex, public_key_hex

    @staticmethod
    def tanda_tangani_transaksi(private_key_hex, pengirim_pub, penerima_pub, jumlah):
        try:
            sk = ecdsa.SigningKey.from_string(bytes.fromhex(private_key_hex), curve=ecdsa.SECP256k1)
            pesan_tx = f"{pengirim_pub}:{penerima_pub}:{jumlah}".encode()
            signature = sk.sign(pesan_tx).hex()
            return True, signature
        except Exception:
            return False, "Format Private Key tidak valid!"

    @staticmethod
    def verifikasi_tanda_tangan(pengirim_pub, penerima_pub, jumlah, signature_hex):
        try:
            vk = ecdsa.VerifyingKey.from_string(bytes.fromhex(pengirim_pub), curve=ecdsa.SECP256k1)
            pesan_tx = f"{pengirim_pub}:{penerima_pub}:{jumlah}".encode()
            return vk.verify(bytes.fromhex(signature_hex), pesan_tx)
        except Exception:
            return False

class Blockchain:
    def __init__(self):
        self.chain = []
        self.transaksi_tertunda = []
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

    def tambah_transaksi_terverifikasi(self, pengirim_pub, penerima_pub, jumlah, signature):
        # 1. Verifikasi apakah tanda tangan kriptografi cocok dengan alamat dompet pengirim
        if pengirim_pub != "SISTEM_REWARD":
            if not DompetKripto.verifikasi_tanda_tangan(pengirim_pub, penerima_pub, jumlah, signature):
                return False, "DITOLAK! Tanda tangan digital palsu atau Private Key bukan pemilik alamat dompet ini!"

        self.transaksi_tertunda.append({
            'pengirim': pengirim_pub[:16] + "..." if pengirim_pub != "SISTEM_REWARD" else "SISTEM_REWARD",
            'penerima': penerima_pub[:16] + "...",
            'jumlah': jumlah,
            'signature': signature[:20] + "..." if signature else "SYSTEM"
        })
        return True, f"SAH! Tanda tangan terverifikasi. Transaksi masuk antrean Blok #{len(self.chain) + 1}."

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

# --- SERVER WEB KRIPTOGRAFI ---
app = Flask(__name__)
geo_chain = Blockchain()

HTML_CRYPTO = """
<!DOCTYPE html>
<html>
<head>
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>GeoMiningGlobal Crypto Wallet</title>
    <style>
        body { font-family: sans-serif; background: #111827; color: #f3f4f6; padding: 15px; }
        .card { background: #1f2937; padding: 15px; border-radius: 10px; margin-bottom: 15px; border: 1px solid #374151; }
        input, button { width: 100%; padding: 10px; margin-top: 8px; border-radius: 6px; border: none; box-sizing: border-box; font-size: 13px; }
        input { background: #111827; color: #10b981; border: 1px solid #4b5563; font-family: monospace; }
        button { font-weight: bold; cursor: pointer; background: #10b981; color: #000; }
        .btn-gen { background: #3b82f6; color: #fff; }
        .btn-mine { background: #f59e0b; color: #000; }
        .alert { padding: 12px; background: #1e293b; border-left: 4px solid #3b82f6; margin-bottom: 15px; word-break: break-all; font-size: 12px; }
        pre { background: #030717; padding: 10px; border-radius: 6px; overflow-x: auto; font-size: 11px; }
    </style>
</head>
<body>
    <h2>GeoMiningGlobal <span style="color:#10b981;">ECDSA</span></h2>
    {% if pesan %}<div class="alert">{{ pesan|safe }}</div>{% endif %}

    <div class="card">
        <h3>1. Buat Dompet Kriptografi Baru</h3>
        <form action="/buat-dompet" method="post">
            <button type="submit" class="btn-gen">Generate Public & Private Key</button>
        </form>
    </div>

    <div class="card">
        <h3>2. Kirim Transaksi Bertanda Tangan</h3>
        <form action="/kirim-crypto" method="post">
            <input type="text" name="pengirim_pub" placeholder="Alamat Dompet Pengirim (Public Key)" required>
            <input type="text" name="private_key" placeholder="Kunci Rahasia Pengirim (Private Key)" required>
            <input type="text" name="penerima_pub" placeholder="Alamat Dompet Penerima (Public Key)" required>
            <input type="number" name="jumlah" placeholder="Jumlah Koin" required>
            <button type="submit">Tanda Tangani & Kirim</button>
        </form>
    </div>

    <div class="card">
        <h3>3. Tambang Blok untuk Mengesahkan</h3>
        <form action="/mine-crypto" method="post">
            <button type="submit" class="btn-mine">Mining Blok Baru</button>
        </form>
    </div>

    <div class="card">
        <h3>Rantai Blok Terverifikasi ({{ chain|length }} Blok)</h3>
        <pre>{{ chain_json }}</pre>
    </div>
</body>
</html>
"""

@app.route('/', methods=['GET'])
def home():
    return render_template_string(HTML_CRYPTO, chain=geo_chain.chain, chain_json=json.dumps(geo_chain.chain, indent=2))

@app.route('/buat-dompet', methods=['POST'])
def buat_dompet():
    priv, pub = DompetKripto.buat_dompet_baru()
    pesan = f"<b>Dompet Berhasil Dibuat! Simpan baik-baik:</b><br><br><b>Public Key (Alamat):</b><br>{pub}<br><br><b>Private Key (Rahasia):</b><br>{priv}"
    return render_template_string(HTML_CRYPTO, pesan=pesan, chain=geo_chain.chain, chain_json=json.dumps(geo_chain.chain, indent=2))

@app.route('/kirim-crypto', methods=['POST'])
def kirim_crypto():
    pengirim_pub = request.form.get('pengirim_pub').strip()
    private_key = request.form.get('private_key').strip()
    penerima_pub = request.form.get('penerima_pub').strip()
    jumlah = int(request.form.get('jumlah'))

    sukses_sign, signature = DompetKripto.tanda_tangani_transaksi(private_key, pengirim_pub, penerima_pub, jumlah)
    if not sukses_sign:
        return render_template_string(HTML_CRYPTO, pesan=signature, chain=geo_chain.chain, chain_json=json.dumps(geo_chain.chain, indent=2))

    sukses_tx, pesan = geo_chain.tambah_transaksi_terverifikasi(pengirim_pub, penerima_pub, jumlah, signature)
    return render_template_string(HTML_CRYPTO, pesan=pesan, chain=geo_chain.chain, chain_json=json.dumps(geo_chain.chain, indent=2))

@app.route('/mine-crypto', methods=['POST'])
def mine_crypto():
    proof_baru = geo_chain.proof_of_work(geo_chain.chain[-1]['proof'])
    blok = geo_chain.buat_blok(proof_baru)
    pesan = f"Blok #{blok['index']} berhasil ditambang dan mengunci transaksi!"
    return render_template_string(HTML_CRYPTO, pesan=pesan, chain=geo_chain.chain, chain_json=json.dumps(geo_chain.chain, indent=2))

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000)
