import sys
import hashlib
import json
from time import time
from flask import Flask, jsonify, request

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

    def tambah_transaksi(self, pengirim, penerima, jumlah):
        self.transaksi_tertunda.append({
            'pengirim': pengirim,
            'penerima': penerima,
            'jumlah': jumlah,
        })
        return self.chain[-1]['index'] + 1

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

# --- INISIALISASI SERVER WEB (NODE) ---
app = Flask(__name__)
geo_chain = Blockchain()

# 1. Alamat untuk melakukan MINING blok baru
@app.route('/mine', methods=['GET'])
def mine():
    blok_terakhir = geo_chain.chain[-1]
    proof_baru = geo_chain.proof_of_work(blok_terakhir['proof'])

    # Hadiah untuk penambang
    geo_chain.tambah_transaksi(
        pengirim="SISTEM_REWARD",
        penerima="Nisfuridhani",
        jumlah=10,
    )

    blok = geo_chain.buat_blok(proof_baru)
    respon = {
        'pesan': "Blok Baru Berhasil Ditambang!",
        'index': blok['index'],
        'transaksi': blok['transaksi'],
        'proof': blok['proof'],
        'hash_sebelumnya': blok['hash_sebelumnya'],
    }
    return jsonify(respon), 200

# 2. Alamat untuk melihat seluruh RANTAI BLOCKCHAIN
@app.route('/chain', methods=['GET'])
def full_chain():
    respon = {
        'chain': geo_chain.chain,
        'panjang_rantai': len(geo_chain.chain),
    }
    return jsonify(respon), 200

# 3. Alamat cepat untuk SIMULASI TRANSAKSI lewat browser
@app.route('/kirim/<pengirim>/<penerima>/<int:jumlah>', methods=['GET'])
def kirim_cepat(pengirim, penerima, jumlah):
    index = geo_chain.tambah_transaksi(pengirim, penerima, jumlah)
    return jsonify({'pesan': f'Transaksi masuk antrean dan akan dicatat di Blok #{index}'}), 201

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=int(sys.argv[1]) if len(sys.argv) > 1 else 5000)
