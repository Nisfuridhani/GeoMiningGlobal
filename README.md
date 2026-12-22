# GeoMiningGlobal Blockchain (L1 & L2 Prototype)

Repositori pembelajaran dan pengembangan prototipe arsitektur Blockchain Layer 1 dan Layer 2 menggunakan Python dan Flask.

## Struktur Modul Pembelajaran

1. **`blockchain.py`** — Implementasi dasar struktur blok (*Genesis Block*), hashing kriptografi SHA-256, dan algoritma konsensus *Proof of Work* (Mining).
2. **`server_node.py`** — Integrasi REST API menggunakan Flask agar jaringan blockchain dapat diakses melalui HTTP.
3. **`wallet_node.py`** — Sistem perhitungan saldo otomatis (*ledger balance*) untuk mencegah pengiriman melebihi saldo, dilengkapi antarmuka web (*Explorer*).
4. **`persistent_node.py`** — Penyimpanan rantai blok secara permanen ke dalam file JSON serta fitur audit integritas rantai (*Chain Validation*) untuk mendeteksi manipulasi data.
5. **`layer2_rollup.py`** — Simulasi jaringan Layer 2 (*Rollup*) yang memproses transaksi secara instan dan menggabungkannya (*batching*) menjadi satu *State Root Hash* sebelum dikunci ke Layer 1.
6. **`crypto_wallet.py`** — Keamanan dompet kriptografi menggunakan kurva eliptik **ECDSA (SECP256k1)** untuk pembuatan *Public/Private Key* dan verifikasi tanda tangan digital (*Digital Signature*).

## Cara Menjalankan di Lokal / Termux

```bash
pip install flask ecdsa
python crypto_wallet.py
```
Buka browser dan akses `http://localhost:5000`.
# GeoMiningGlobal
For Bitcoin Core. Blockchain untuk GeoMiningGlobal - Jaringan Mining Global
