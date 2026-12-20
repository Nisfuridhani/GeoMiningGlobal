import hashlib
import json
from time import time

class Blockchain:
    def __init__(self):
        self.chain = []
        self.transaksi_tertunda = []
        # Membuat Genesis Block (Blok pertama dalam rantai)
        self.buat_blok(proof=100, hash_sebelumnya='0')

    def buat_blok(self, proof, hash_sebelumnya=None):
        blok = {
            'index': len(self.chain) + 1,
            'timestamp': time(),
            'transaksi': self.transaksi_tertunda,
            'proof': proof,
            'hash_sebelumnya': hash_sebelumnya or self.hash(self.chain[-1]),
        }
        # Mengosongkan daftar transaksi karena sudah masuk ke blok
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
        # Simulasi proses mining sederhana (mencari angka yang menghasilkan 4 angka nol di depan)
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
        # Mengubah data blok menjadi kode unik SHA-256
        blok_string = json.dumps(blok, sort_keys=True).encode()
        return hashlib.sha256(blok_string).hexdigest()

# --- SIMULASI PENGGUNAAN ---
if __name__ == '__main__':
    print("Memulai Jaringan GeoMiningGlobal...")
    geo_chain = Blockchain()

    # 1. Menambahkan transaksi baru
    geo_chain.tambah_transaksi(pengirim="Nisfuridhani", penerima="Budi", jumlah=50)
    
    # 2. Melakukan proses mining untuk mengesahkan transaksi ke blok baru
    print("Sedang melakukan mining blok baru...")
    blok_terakhir = geo_chain.chain[-1]
    proof_baru = geo_chain.proof_of_work(blok_terakhir['proof'])
    
    # Hadiah mining untuk penambang (miner)
    geo_chain.tambah_transaksi(pengirim="SISTEM_REWARD", penerima="Nisfuridhani", jumlah=10)
    
    # Mengunci blok ke dalam rantai blockchain
    blok_baru = geo_chain.buat_blok(proof_baru)
    print(f"Blok #{blok_baru['index']} berhasil ditambang!\n")

    # 3. Menampilkan seluruh isi rantai blockchain
    print("Isi Rantai Blockchain Saat Ini:")
    print(json.dumps(geo_chain.chain, indent=4))
