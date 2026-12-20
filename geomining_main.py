import hashlib
import json
import os
from time import time
from flask import Flask, jsonify
import ecdsa

DB_FILE = "geomining_chain.json"

class GeoMiningFullNode:
    def __init__(self):
        self.chain_l1 = []
        self.mempool_l1 = []
        self.mempool_l2 = []

        if os.path.exists(DB_FILE):
            with open(DB_FILE, 'r') as f:
                self.chain_l1 = json.load(f)
        else:
            self.buat_blok_l1(proof=100, hash_sebelumnya='0')

    def simpan_db(self):
        with open(DB_FILE, 'w') as f:
            json.dump(self.chain_l1, f, indent=2)

    def buat_blok_l1(self, proof, hash_sebelumnya=None):
        blok = {
            'index': len(self.chain_l1) + 1,
            'timestamp': time(),
            'transaksi_l1': self.mempool_l1,
            'proof': proof,
            'hash_sebelumnya': hash_sebelumnya or self.hash(self.chain_l1[-1]),
        }
        self.mempool_l1 = []
        self.chain_l1.append(blok)
        self.simpan_db()
        return blok

    def hitung_saldo(self, alamat_pub):
        saldo = 0
        for blok in self.chain_l1:
            for item in blok['transaksi_l1']:
                if item.get('tipe') != 'L2_ROLLUP':
                    if item.get('penerima') == alamat_pub:
                        saldo += item.get('jumlah', 0)
                    if item.get('pengirim') == alamat_pub:
                        saldo -= item.get('jumlah', 0)
                else:
                    for tx in item.get('daftar_tx', []):
                        if tx.get('penerima') == alamat_pub:
                            saldo += tx.get('jumlah', 0)
                        if tx.get('pengirim') == alamat_pub:
                            saldo -= tx.get('jumlah', 0)
        for tx in self.mempool_l2:
            if tx.get('pengirim') == alamat_pub:
                saldo -= tx.get('jumlah', 0)
        return saldo

    def proof_of_work(self, proof_terakhir):
        proof = 0
        while hashlib.sha256(f'{proof_terakhir}{proof}'.encode()).hexdigest()[:4] != "0000":
            proof += 1
        return proof

    @staticmethod
    def hash(blok):
        return hashlib.sha256(json.dumps(blok, sort_keys=True).encode()).hexdigest()

app = Flask(__name__)
node = GeoMiningFullNode()

@app.route('/wallet/new')
def new_wallet():
    sk = ecdsa.SigningKey.generate(curve=ecdsa.SECP256k1)
    vk = sk.get_verifying_key()
    return jsonify({
        'public_key': vk.to_string().hex(),
        'private_key': sk.to_string().hex()
    })

@app.route('/mine/<miner_pub>')
def mine_and_rollup(miner_pub):
    jumlah_l2 = len(node.mempool_l2)
    if jumlah_l2 > 0:
        state_root = hashlib.sha256(json.dumps(node.mempool_l2, sort_keys=True).encode()).hexdigest()
        node.mempool_l1.append({
            'tipe': 'L2_ROLLUP',
            'jumlah_tx': jumlah_l2,
            'state_root': state_root,
            'daftar_tx': node.mempool_l2
        })
        node.mempool_l2 = []

    node.mempool_l1.append({
        'tipe': 'REWARD_L1',
        'pengirim': 'SISTEM',
        'penerima': miner_pub,
        'jumlah': 10
    })

    proof = node.proof_of_work(node.chain_l1[-1]['proof'])
    blok = node.buat_blok_l1(proof)
    return jsonify({'pesan': f'Blok L1 #{blok["index"]} ditambang!', 'rollup_tx_l2': jumlah_l2, 'blok': blok})

@app.route('/l2/send/<priv_key>/<pengirim_pub>/<penerima_pub>/<int:jumlah>')
def send_l2(priv_key, pengirim_pub, penerima_pub, jumlah):
    try:
        sk = ecdsa.SigningKey.from_string(bytes.fromhex(priv_key), curve=ecdsa.SECP256k1)
        vk = sk.get_verifying_key()
        if vk.to_string().hex() != pengirim_pub:
            return jsonify({'status': 'DITOLAK', 'alasan': 'Private Key bukan pemilik Public Key ini!'}), 400
    except Exception:
        return jsonify({'status': 'DITOLAK', 'alasan': 'Format kunci salah!'}), 400

    if node.hitung_saldo(pengirim_pub) < jumlah:
        return jsonify({'status': 'DITOLAK', 'alasan': 'Saldo tidak cukup! Silakan mining L1 dulu.'}), 400

    node.mempool_l2.append({'pengirim': pengirim_pub, 'penerima': penerima_pub, 'jumlah': jumlah})
    return jsonify({'status': 'SUKSES L2', 'antrean_l2': len(node.mempool_l2)})

@app.route('/balance/<alamat_pub>')
def balance(alamat_pub):
    return jsonify({'alamat': alamat_pub, 'saldo': node.hitung_saldo(alamat_pub)})

@app.route('/chain')
def chain():
    return jsonify({'panjang_l1': len(node.chain_l1), 'antrean_l2': node.mempool_l2, 'chain_l1': node.chain_l1})

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000)
