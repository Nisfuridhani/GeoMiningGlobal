from flask import jsonify, request
from p2p_5000 import P2PNode5000
p2p_5000 = P2PNode5000()
import threading
import requests
from urllib.parse import urlparse
import hashlib
import json
import time
import os
import sys
from flask import Flask, request, render_template_string, redirect, url_for
from ecdsa import SigningKey, VerifyingKey, SECP256k1, BadSignatureError

app = Flask(__name__)
PORT_NUM = os.environ.get('PORT', sys.argv[1] if len(sys.argv) > 1 else '5000')
DATA_FILE = f'mainnet_data_{PORT_NUM}.json'
MAX_SUPPLY = 100000000.0
INITIAL_REWARD = 50.0
HALVING_INTERVAL = 1000000
TX_FEE = 0.01
TARGET_BLOCK_TIME = 1200.0
SHARE_REWARD = 1.0
MAX_TARGET = (1 << 256) // 5242880
TARGET_BLOCK_TIME = 30.0
BASE_DIFFICULTY = 5

class MainnetBlockchain:
    def __init__(self):
        self.chain = []
        self.l2_mempool = []
        self.nodes = set()
        self.load_data()

    def register_node(self, address):
        parsed_url = urlparse(address)
        if parsed_url.netloc:
            self.nodes.add(parsed_url.netloc)
        elif parsed_url.path:
            self.nodes.add(parsed_url.path)

    def valid_chain(self, chain):
        last_block = chain[0]
        current_index = 1
        while current_index < len(chain):
            block = chain[current_index]
            if block['hash_sebelumnya'] != self.hash_block(last_block):
                return False
            last_proof = last_block['proof']
            proof = block['proof']
            check = hashlib.sha256(str(proof**2 - last_proof**2).encode()).hexdigest()
            if check[:4] != '0000':
                return False
            last_block = block
            current_index += 1
        return True

    def resolve_conflicts(self):
        neighbours = self.nodes
        new_chain = None
        max_length = len(self.chain)
        for node in neighbours:
            try:
                response = requests.get(f'http://{node}/api/chain', timeout=3)
                if response.status_code == 200:
                    length = response.json()['length']
                    chain = response.json()['chain']
                    if length > max_length and self.valid_chain(chain):
                        max_length = length
                        new_chain = chain
            except Exception:
                continue
        if new_chain:
            self.chain = new_chain
            self.save_data()
            return True
        return False

    def load_data(self):
        if os.path.exists(DATA_FILE):
            with open(DATA_FILE, 'r') as f:
                data = json.load(f)
                self.chain = data.get('chain', [])
                self.l2_mempool = data.get('l2_mempool', [])
        if not self.chain:
            self.create_block(proof=100, previous_hash='0', l2_batch=[])

    def save_data(self):
        with open(DATA_FILE, 'w') as f:
            json.dump({'chain': self.chain, 'l2_mempool': self.l2_mempool}, f, indent=4)

    def create_block(self, proof, previous_hash, l2_batch):
        batch_hash = hashlib.sha256(json.dumps(l2_batch, sort_keys=True).encode()).hexdigest() if l2_batch else "0"
        block = {
            'index': len(self.chain) + 1,
            'timestamp': time.time(),
            'state_root_hash': batch_hash,
            'transaksi_batch': l2_batch,
            'proof': proof,
            'difficulty_score': self.get_current_difficulty_score(),
            'hash_sebelumnya': previous_hash
        }
        self.chain.append(block)
        self.save_data()
        return block

    def get_last_block(self):
        return self.chain[-1]

    def hash_block(self, block):
        encoded = json.dumps(block, sort_keys=True).encode()
        return hashlib.sha256(encoded).hexdigest()

    def get_current_difficulty_score(self):
        if len(self.chain) < 2:
            return 1.0
        # Hitung rata-rata waktu dari maksimal 10 blok terakhir (Moving Average)
        window = min(len(self.chain) - 1, 10)
        actual_time = self.chain[-1]['timestamp'] - self.chain[-1 - window]['timestamp']
        expected_time = window * TARGET_BLOCK_TIME
        if actual_time <= 0:
            actual_time = 1.0
        
        # Ambil difficulty terakhir yang tersimpan di blok
        last_diff = float(self.chain[-1].get('difficulty_score', 1.0))
        ratio = expected_time / actual_time
        # Batasi lonjakan ekstrem per blok (maks naik 2x atau turun 0.5x agar stabil)
        ratio = max(0.5, min(2.0, ratio))
        new_diff = round(max(1.0, last_diff * ratio), 4)
        return new_diff

    def get_current_target_hex(self):
        diff = self.get_current_difficulty_score()
        target_int = int(MAX_TARGET / diff)
        return hex(target_int)[2:].zfill(64)

    def get_share_target_hex(self):
        # Target share 16x lebih mudah dari blok utama agar HP bisa mengumpulkan 1 GMC per share
        diff = self.get_current_difficulty_score()
        share_target_int = int((MAX_TARGET / diff) * 16)
        return hex(min(share_target_int, (1 << 256) - 1))[2:].zfill(64)

    def get_block_time_left(self):
        elapsed = time.time() - self.chain[-1]['timestamp']
        return max(0.0, round(TARGET_BLOCK_TIME - elapsed, 1))

    def verify_mobile_pow(self, prev_hash, miner, nonce, target_hex):
        seed = f"{prev_hash}:{miner}:{nonce}".encode()
        step1 = hashlib.sha256(seed).digest()
        scratch = bytearray(512)
        for i in range(512):
            scratch[i] = step1[i % 32] ^ ((i * 31) & 0xFF)
        final_hash = hashlib.sha256(step1 + bytes(scratch)).hexdigest()
        # Hash harus lebih kecil secara matematis dibanding Target 256-bit
        return int(final_hash, 16) < int(target_hex, 16), final_hash

    def get_circulating_supply(self):
        total = 0.0
        for block in self.chain:
            for tx in block.get('transaksi_batch', []):
                if tx['pengirim'] == 'SISTEM_REWARD':
                    total += float(tx['jumlah'])
        return total

    def get_current_reward(self):
        circulating = self.get_circulating_supply()
        if circulating >= MAX_SUPPLY:
            return 0.0
        halvings = len(self.chain) // HALVING_INTERVAL
        reward = INITIAL_REWARD / (2 ** halvings)
        if circulating + reward > MAX_SUPPLY:
            reward = MAX_SUPPLY - circulating
        return round(reward, 8)

    def get_balance(self, address):
        balance = 0.0
        for block in self.chain:
            for tx in block.get('transaksi_batch', []):
                if tx['penerima'] == address:
                    balance += float(tx['jumlah'])
                if tx['pengirim'] == address:
                    balance -= (float(tx['jumlah']) + float(tx.get('fee', 0)))
        for tx in self.l2_mempool:
            if tx['penerima'] == address:
                balance += float(tx['jumlah'])
            if tx['pengirim'] == address:
                balance -= (float(tx['jumlah']) + float(tx.get('fee', 0)))
        return balance

    def get_all_balances(self):
        balances = {}
        for block in self.chain:
            for tx in block.get('transaksi_batch', []):
                penerima = tx['penerima']
                pengirim = tx['pengirim']
                jml = float(tx['jumlah'])
                if penerima != 'SISTEM_REWARD':
                    balances[penerima] = balances.get(penerima, 0.0) + jml
                if pengirim != 'SISTEM_REWARD':
                    balances[pengirim] = balances.get(pengirim, 0.0) - (jml + float(tx.get('fee', 0)))
        return balances

    def add_l2_transaction(self, sender_pub, sender_priv, recipient_pub, amount):
        amount = float(amount)
        if amount <= 0:
            return False, "Jumlah harus lebih dari 0!"
        total_cost = amount + TX_FEE
        if self.get_balance(sender_pub) < total_cost:
            return False, f"Saldo tidak cukup! Butuh {total_cost} GMC (termasuk fee {TX_FEE}). Saldo: {self.get_balance(sender_pub)}"
        
        pesan = f"{sender_pub}:{recipient_pub}:{amount}".encode()
        try:
            sk = SigningKey.from_string(bytes.fromhex(sender_priv), curve=SECP256k1)
            vk = sk.get_verifying_key()
            if vk.to_string().hex() != sender_pub:
                return False, "Private Key tidak cocok dengan Public Key pengirim!"
            signature = sk.sign(pesan).hex()
            vk.verify(bytes.fromhex(signature), pesan)
        except Exception:
            return False, "Tanda tangan kriptografi gagal / Private Key tidak valid!"

        tx = {
            'pengirim': sender_pub,
            'penerima': recipient_pub,
            'jumlah': amount,
            'fee': TX_FEE,
            'signature': signature,
            'status': 'L2 Terverifikasi ECDSA'
        }
        self.l2_mempool.append(tx)
        self.save_data()
        return True, "Transaksi L2 sah dan masuk antrean Rollup!"

TREASURY_FILE = 'treasury_wallet.json'

def get_or_create_treasury():
    if os.path.exists(TREASURY_FILE):
        with open(TREASURY_FILE, 'r') as f:
            return json.load(f)
    sk = SigningKey.generate(curve=SECP256k1)
    vk = sk.get_verifying_key()
    wallet = {
        'public_key': vk.to_string().hex(),
        'private_key': sk.to_string().hex()
    }
    with open(TREASURY_FILE, 'w') as f:
        json.dump(wallet, f, indent=4)
    return wallet

TREASURY_WALLET = get_or_create_treasury()
blockchain = MainnetBlockchain()

HTML_TEMPLATE = """
<!DOCTYPE html>
<html>
<head>
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>GeoMiningGlobal Mainnet</title>
    <style>
        body { font-family: sans-serif; background: #0f172a; color: #f8fafc; padding: 15px; }
        .card { background: #1e293b; padding: 15px; border-radius: 10px; margin-bottom: 15px; }
        input, button { width: 100%; padding: 10px; margin: 5px 0; border-radius: 6px; border: none; box-sizing: border-box; }
        input { background: #334155; color: white; }
        button { background: #10b981; color: #0f172a; font-weight: bold; cursor: pointer; }
        .btn-mine { background: #f59e0b; }
        .msg { padding: 10px; background: #3b82f6; border-radius: 6px; margin-bottom: 15px; word-break: break-all; }
        pre { background: #020617; padding: 10px; border-radius: 6px; overflow-x: auto; font-size: 12px; color: #38bdf8; }
        h2, h3 { margin-top: 0; color: #38bdf8; }
    </style>
<script>
function saveWalletToBrowser(pub, priv) {
    localStorage.setItem('gmg_pub', pub);
    localStorage.setItem('gmg_priv', priv);
    alert('Dompet berhasil disimpan di browser HP ini!');
    loadSavedWallet();
}

function loadSavedWallet() {
    var pub = localStorage.getItem('gmg_pub');
    var priv = localStorage.getItem('gmg_priv');
    var statusBox = document.getElementById('saved-wallet-status');
    if (pub && priv) {
        statusBox.innerHTML = '<div style="background:#020617; padding:10px; border-radius:6px; margin-bottom:10px; border:1px solid #3b82f6;">' +
            '<div style="font-size:12px; color:#38bdf8; font-weight:bold;">Dompet Aktif Tersimpan di Browser:</div>' +
            '<div style="font-size:11px; color:#94a3b8; word-break:break-all; margin:4px 0;">' + pub + '</div>' +
            '<button type="button" style="background:#3b82f6; color:white; padding:7px; font-size:12px;" onclick="autoFillSender()">Isi Otomatis Form Pengirim & Miner</button>' +
            '<button type="button" style="background:#475569; color:white; padding:5px; font-size:11px; margin-top:4px;" onclick="clearSavedWallet()">Hapus Dompet dari Browser</button>' +
            '</div>';
    } else {
        statusBox.innerHTML = '';
    }
}

function autoFillSender() {
    var pub = localStorage.getItem('gmg_pub');
    var priv = localStorage.getItem('gmg_priv');
    if (pub && priv) {
        document.getElementsByName('sender_pub')[0].value = pub;
        document.getElementsByName('sender_priv')[0].value = priv;
        document.getElementsByName('miner')[0].value = pub;
        alert('Public Key & Private Key berhasil diisi otomatis!');
    }
}

function clearSavedWallet() {
    localStorage.removeItem('gmg_pub');
    localStorage.removeItem('gmg_priv');
    loadSavedWallet();
    alert('Dompet dihapus dari penyimpanan browser.');
}

window.onload = function() {
    loadSavedWallet();
};


let isMining = false;
async function sha256Bytes(buffer) {
    const hashBuffer = await crypto.subtle.digest('SHA-256', buffer);
    return new Uint8Array(hashBuffer);
}

function bytesToHex(bytes) {
    return Array.from(bytes).map(b => b.toString(16).padStart(2, '0')).join('');
}

async function toggleMobileMining() {
    const minerInput = document.getElementById('miner_addr').value.trim();
    if (!minerInput) {
        alert('Masukkan atau Isi Otomatis Public Key Miner terlebih dahulu!');
        return;
    }
    isMining = !isMining;
    const btn = document.getElementById('btn_start_mine');
    const statusEl = document.getElementById('mine_status');
    
    if (!isMining) {
        btn.innerText = 'Mulai Menambang dengan CPU HP';
        btn.style.background = '#f59e0b';
        statusEl.innerText = 'Dihentikan';
        statusEl.style.color = '#ef4444';
        return;
    }

    btn.innerText = 'Hentikan Penambangan';
    btn.style.background = '#ef4444';
    statusEl.innerText = 'Menghitung Hash di CPU HP...';
    statusEl.style.color = '#f59e0b';

    const prevHash = "{{ last_block_hash }}";
    const targetBigInt = BigInt('0x{{ target_hex }}');
    const shareTargetBigInt = BigInt('0x{{ share_target_hex }}');
    const encoder = new TextEncoder();
    let nonce = Math.floor(Math.random() * 100000);
    let hashes = 0;
    let startTime = performance.now();

    while (isMining) {
        for (let batch = 0; batch < 250; batch++) {
            nonce++;
            hashes++;
            const seed = encoder.encode(`${prevHash}:${minerInput}:${nonce}`);
            const step1 = await sha256Bytes(seed);
            const combined = new Uint8Array(32 + 512);
            combined.set(step1, 0);
            for (let i = 0; i < 512; i++) {
                combined[32 + i] = step1[i % 32] ^ ((i * 31) & 0xFF);
            }
            const finalBytes = await sha256Bytes(combined);
            const hexHash = bytesToHex(finalBytes);

            const hashVal = BigInt('0x' + hexHash);
            if (hashVal < targetBigInt) {
                isMining = false;
                statusEl.innerText = 'BLOK DITEMUKAN! Mengirim bukti ke jaringan...';
                statusEl.style.color = '#10b981';
                document.getElementById('form_miner').value = minerInput;
                document.getElementById('form_nonce').value = nonce;
                document.getElementById('submit_block_form').submit();
                return;
            } else if (hashVal < shareTargetBigInt) {
                isMining = false;
                statusEl.innerText = 'SHARE DITEMUKAN! Mengklaim 1 GMC...';
                statusEl.style.color = '#38bdf8';
                document.getElementById('share_miner').value = minerInput;
                document.getElementById('share_nonce').value = nonce;
                document.getElementById('submit_share_form').submit();
                return;
            }
        }
        const now = performance.now();
        const elapsedSec = (now - startTime) / 1000;
        if (elapsedSec >= 0.5) {
            document.getElementById('hashrate').innerText = Math.round(hashes / elapsedSec) + ' H/s';
            document.getElementById('nonce_count').innerText = nonce;
            hashes = 0;
            startTime = now;
        }
        await new Promise(r => setTimeout(r, 1));
    }
}

function copyText(text, label) {
    navigator.clipboard.writeText(text).then(function() {
        alert(label + ' berhasil disalin!');
    }, function() {
        var temp = document.createElement('textarea');
        temp.value = text;
        document.body.appendChild(temp);
        temp.select();
        document.execCommand('copy');
        document.body.removeChild(temp);
        alert(label + ' berhasil disalin!');
    });
}
</script>
</head>
<body>
    <h2>GeoMiningGlobal <span style="color:#10b981;">MAINNET</span></h2>
    <div id="saved-wallet-status"></div>

    <div class="card" style="border: 1px solid #10b981;">
        <h3 style="color:#10b981;">Kontrak Penampung Node (Auto-Mining Aktif)</h3>
        <div style="font-size:12px; color:#94a3b8; margin-bottom:5px;">Menambang otomatis di latar belakang selama server node hidup:</div>
        <div style="font-size:11px; color:#38bdf8; word-break:break-all; background:#020617; padding:8px; border-radius:6px;">{{ treasury_pub }}</div>
        <div style="font-size:15px; font-weight:bold; color:#10b981; margin:8px 0;">Saldo Penampung: {{ treasury_bal }} GMC</div>
        <button type="button" style="background:#3b82f6; color:white; padding:6px; font-size:12px;" onclick="copyText('{{ treasury_pub }}', 'Alamat Kontrak Penampung')">Salin Alamat Penampung</button>
    </div>

    <div class="card" style="border: 1px solid #f59e0b;">
        <h3 style="color:#f59e0b;">Statistik Suplai GMC (Model Bitcoin)</h3>
        <div style="font-size:13px; line-height:1.6;">
            <div><b>Max Supply:</b> 100.000.000 GMC</div>
            <div><b>Suplai Beredar:</b> {{ circulating }} GMC</div>
            <div><b>Sisa Belum Tertambang:</b> {{ remaining }} GMC</div>
            <div><b>Reward Blok Saat Ini:</b> {{ current_reward }} GMC / blok (+ Fee 0.01 GMC)</div>
            <div><b>Tingkat Kesulitan (Difficulty):</b> {{ difficulty }} Nol (Jeda: {{ target_time }} detik/blok)</div>
        </div>
    </div>
    {% if msg %}<div class="msg">{{ msg }}</div>{% endif %}

    {% if new_pub %}
    <div class="card" style="border: 1px solid #10b981;">
        <h3 style="color:#10b981;">Dompet Baru Siap Digunakan!</h3>
        <p style="font-size:12px; margin-bottom:4px;"><b>Public Key (Alamat):</b></p>
        <pre>{{ new_pub }}</pre>
        <button type="button" onclick="copyText('{{ new_pub }}', 'Public Key')">Salin Public Key</button>
        <p style="font-size:12px; margin-bottom:4px; margin-top:10px;"><b>Private Key (Rahasia):</b></p>
        <pre>{{ new_priv }}</pre>
        <button type="button" style="background:#ef4444; color:white;" onclick="copyText('{{ new_priv }}', 'Private Key')">Salin Private Key</button>
        <button type="button" style="background:#10b981; color:#0f172a; margin-top:6px;" onclick="saveWalletToBrowser('{{ new_pub }}', '{{ new_priv }}')">Simpan Dompet Ini di Browser (Auto-Login)</button>
    </div>
    {% endif %}

    <div class="card">
        <h3>1. Buat Dompet ECDSA</h3>
        <form method="POST" action="/wallet">
            <button type="submit">Generate Public & Private Key</button>
        </form>
        <form id="submit_share_form" method="POST" action="/claim_share" style="display:none;">
            <input type="hidden" name="miner" id="share_miner">
            <input type="hidden" name="nonce" id="share_nonce">
        </form>
    </div>

    <div class="card" style="border: 1px solid #10b981;">
        <h3 style="color:#10b981;">Kontrak Penampung Node (Auto-Mining Aktif)</h3>
        <div style="font-size:12px; color:#94a3b8; margin-bottom:5px;">Menambang otomatis di latar belakang selama server node hidup:</div>
        <div style="font-size:11px; color:#38bdf8; word-break:break-all; background:#020617; padding:8px; border-radius:6px;">{{ treasury_pub }}</div>
        <div style="font-size:15px; font-weight:bold; color:#10b981; margin:8px 0;">Saldo Penampung: {{ treasury_bal }} GMC</div>
        <button type="button" style="background:#3b82f6; color:white; padding:6px; font-size:12px;" onclick="copyText('{{ treasury_pub }}', 'Alamat Kontrak Penampung')">Salin Alamat Penampung</button>
    </div>

    <div class="card" style="border: 1px solid #f59e0b;">
        <h3 style="color:#f59e0b;">2. Penambang CPU HP (Verus-Style PoW)</h3>
        <input type="text" id="miner_addr" name="miner" placeholder="Masukkan Public Key Miner Anda" required>
        <div style="background:#020617; padding:10px; border-radius:6px; margin:8px 0; font-size:12px;">
            <div><b>Status:</b> <span id="mine_status" style="color:#94a3b8;">Siap Menambang</span></div>
            <div><b>Kecepatan (Hashrate):</b> <span id="hashrate" style="color:#10b981;">0 H/s</span></div>
            <div><b>Percobaan (Nonce):</b> <span id="nonce_count" style="color:#38bdf8;">0</span></div>
            <div><b>Network Difficulty:</b> {{ diff_score }}x (Batas Waktu Blok: 20 Menit)</div>
            <div><b>Sisa Waktu Ronde Blok:</b> <span style='color:#f59e0b;'>{{ time_left }} detik</span></div>
        </div>
        <button type="button" id="btn_start_mine" class="btn-mine" onclick="toggleMobileMining()">Mulai Menambang dengan CPU HP</button>
        <form id="submit_block_form" method="POST" action="/mine_submit" style="display:none;">
            <input type="hidden" name="miner" id="form_miner">
            <input type="hidden" name="nonce" id="form_nonce">
        </form>
        <form id="submit_share_form" method="POST" action="/claim_share" style="display:none;">
            <input type="hidden" name="miner" id="share_miner">
            <input type="hidden" name="nonce" id="share_nonce">
        </form>
    </div>

    <div class="card">
        <h3>3. Kirim Koin (ECDSA + Cek Saldo + L2)</h3>
        <form method="POST" action="/send">
            <input type="text" name="sender_pub" placeholder="Public Key Pengirim" required>
            <input type="text" name="sender_priv" placeholder="Private Key Pengirim (Rahasia)" required>
            <input type="text" name="recipient_pub" placeholder="Public Key Penerima" required>
            <input type="number" step="any" name="amount" placeholder="Jumlah Koin" required>
            <button type="submit">Kirim & Sahkan Instan (Tanpa Tertunda)</button>
            <button type="button" style="background:#334155; color:#38bdf8; font-size:12px;" onclick="saveWalletToBrowser(document.getElementsByName('sender_pub')[0].value, document.getElementsByName('sender_priv')[0].value)">Simpan Kunci Pengirim di Atas ke Browser</button>
        </form>
        <form id="submit_share_form" method="POST" action="/claim_share" style="display:none;">
            <input type="hidden" name="miner" id="share_miner">
            <input type="hidden" name="nonce" id="share_nonce">
        </form>
    </div>

    <div class="card">
        <h3>4. Cek Saldo Dompet</h3>
        <form method="POST" action="/balance">
            <input type="text" name="address" placeholder="Masukkan Public Key" required>
            <button type="submit">Cek Saldo</button>
        </form>
        <form id="submit_share_form" method="POST" action="/claim_share" style="display:none;">
            <input type="hidden" name="miner" id="share_miner">
            <input type="hidden" name="nonce" id="share_nonce">
        </form>
    </div>

    <div class="card">
        <h3>5. Sinkronisasi Antar-Node (Konsensus)</h3>
        <form method="POST" action="/nodes/register">
            <input type="text" name="node_url" placeholder="Contoh: http://127.0.0.1:5000" required>
            <button type="submit" style="background:#8b5cf6; color:white;">Daftarkan Node Tetangga</button>
        </form>
        <form method="POST" action="/nodes/resolve" style="margin-top:8px;">
            <button type="submit" style="background:#06b6d4; color:#0f172a;">Sinkronkan Rantai Terpanjang Sekarang</button>
        </form>
        <p style="font-size:12px; color:#94a3b8; margin-top:8px;">Node Terhubung: {{ nodes_list }}</p>
    </div>

    <div class="card">
        <h3>Total Saldo Semua Dompet Aktif</h3>
        {% for addr, bal in balances.items() %}
        <div style="background:#020617; padding:10px; border-radius:6px; margin-bottom:8px;">
            <div style="font-size:11px; color:#94a3b8; word-break:break-all;">{{ addr }}</div>
            <div style="font-size:16px; font-weight:bold; color:#10b981; margin:5px 0;">Saldo: {{ bal }}</div>
            <button type="button" style="padding:6px; font-size:12px; background:#3b82f6; color:white;" onclick="copyText('{{ addr }}', 'Alamat Dompet')">Salin Alamat</button>
        </div>
        {% else %}
        <p style="font-size:13px; color:#94a3b8;">Belum ada dompet yang memiliki saldo.</p>
        {% endfor %}
    </div>

    <div class="card">
        <h3>Antrean Layer 2 ({{ l2|length }} Tx)</h3>
        <pre>{{ l2_json }}</pre>
    </div>

    <div class="card">
        <h3>Rantai Utama Layer 1 ({{ chain|length }} Blok)</h3>
        <pre>{{ chain_json }}</pre>
    </div>
</body>
</html>
"""

@app.route('/', methods=['GET'])
def index():
    msg = request.args.get('msg', '')
    new_pub = request.args.get('new_pub', '')
    new_priv = request.args.get('new_priv', '')
    balances = blockchain.get_all_balances()
    return render_template_string(
        HTML_TEMPLATE, msg=msg, new_pub=new_pub, new_priv=new_priv, balances=balances, nodes_list=list(blockchain.nodes), treasury_pub=TREASURY_WALLET['public_key'], treasury_bal=blockchain.get_balance(TREASURY_WALLET['public_key']), last_block_hash=blockchain.hash_block(blockchain.get_last_block()), diff_score=blockchain.get_current_difficulty_score(), target_hex=blockchain.get_current_target_hex(), share_target_hex=blockchain.get_share_target_hex(), time_left=blockchain.get_block_time_left(), current_reward=blockchain.get_current_reward(), circulating=blockchain.get_circulating_supply(), remaining=round(MAX_SUPPLY - blockchain.get_circulating_supply(), 8),
        l2=blockchain.l2_mempool, l2_json=json.dumps(blockchain.l2_mempool, indent=2),
        chain=blockchain.chain, chain_json=json.dumps(blockchain.chain, indent=2)
    )

@app.route('/wallet', methods=['POST'])
def create_wallet():
    sk = SigningKey.generate(curve=SECP256k1)
    vk = sk.get_verifying_key()
    return redirect(url_for('index', new_pub=vk.to_string().hex(), new_priv=sk.to_string().hex()))

@app.route('/claim_share', methods=['POST'])
def claim_share():
    miner = request.form['miner'].strip()
    nonce = request.form['nonce'].strip()
    last_block = blockchain.get_last_block()
    prev_hash = blockchain.hash_block(last_block)
    share_target = blockchain.get_share_target_hex()

    valid, _ = blockchain.verify_mobile_pow(prev_hash, miner, nonce, share_target)
    if not valid:
        return redirect(url_for('index', msg="Share tidak valid atau ronde blok sudah berganti!"))

    if blockchain.get_circulating_supply() + SHARE_REWARD > MAX_SUPPLY:
        return redirect(url_for('index', msg="Maksimal suplai 100.000.000 GMC telah habis tertambang!"))

    # Catat hadiah 1 GMC sebagai transaksi langsung di blok berjalan atau antrean L1
    last_block['transaksi_batch'].append({
        'pengirim': 'SISTEM_REWARD',
        'penerima': miner,
        'jumlah': SHARE_REWARD,
        'signature': f'SHARE_POW_{nonce}',
        'status': 'Share Mining Reward (1 GMC)'
    })
    blockchain.save_data()
    return redirect(url_for('index', msg=f"Share ditemukan! Anda mendapat {SHARE_REWARD} GMC dari hasil tambang."))

@app.route('/mine_submit', methods=['POST'])
def mine_submit():
    miner = request.form['miner'].strip()
    nonce = request.form['nonce'].strip()
    last_block = blockchain.get_last_block()
    prev_hash = blockchain.hash_block(last_block)
    target_hex = blockchain.get_current_target_hex()

    if blockchain.get_block_time_left() <= 0:
        # Waktu 20 menit habis: blok gagal dipecahkan tepat waktu, tidak ada block reward, ronde di-reset
        last_block['timestamp'] = time.time()
        blockchain.save_data()
        return redirect(url_for('index', msg="Waktu 20 menit habis! Gagal memecahkan blok utama (0 Block Reward). Ronde baru dimulai!"))

    valid, block_hash = blockchain.verify_mobile_pow(prev_hash, miner, nonce, target_hex)
    if not valid:
        return redirect(url_for('index', msg="Bukti penambangan (Nonce) tidak valid atau blok sudah didahului penambang lain!"))

    batch = list(blockchain.l2_mempool)
    total_fees = sum(float(tx.get('fee', 0)) for tx in batch)
    reward = blockchain.get_current_reward()
    total_payout = round(reward + total_fees, 8)
    if total_payout > 0:
        batch.append({
            'pengirim': 'SISTEM_REWARD',
            'penerima': miner,
            'jumlah': total_payout,
            'signature': f'VERUS_POW_{nonce}',
            'status': f'Mobile PoW Reward ({reward}) + Fee ({total_fees})'
        })
    blockchain.l2_mempool = []
    block = blockchain.create_block(int(nonce), prev_hash, batch)
    return redirect(url_for('index', msg=f"Blok #{block['index']} sah ditemukan oleh CPU HP Anda! Reward: {total_payout} GMC."))

@app.route('/mine', methods=['POST'])
def mine():
    miner = request.form['miner'].strip()
    last_block = blockchain.get_last_block()
    sisa_waktu = TARGET_BLOCK_TIME - (time.time() - last_block['timestamp'])
    if sisa_waktu > 0:
        return redirect(url_for('index', msg=f"Terlalu cepat! Tunggu {round(sisa_waktu, 1)} detik lagi sebelum blok berikutnya bisa ditambang."))
    proof = blockchain.proof_of_work(last_block['proof'])
    prev_hash = blockchain.hash_block(last_block)
    
    batch = list(blockchain.l2_mempool)
    total_fees = sum(float(tx.get('fee', 0)) for tx in batch)
    reward = blockchain.get_current_reward()
    total_payout = round(reward + total_fees, 8)
    if total_payout > 0:
        batch.append({
            'pengirim': 'SISTEM_REWARD',
            'penerima': miner,
            'jumlah': total_payout,
            'signature': 'COINBASE_REWARD',
            'status': f'L1 Reward ({reward}) + Fee ({total_fees})'
        })
    blockchain.l2_mempool = []
    block = blockchain.create_block(proof, prev_hash, batch)
    return redirect(url_for('index', msg=f"Blok #{block['index']} berhasil di-mining! Total Reward: {total_payout} GMC."))

@app.route('/send', methods=['POST'])
def send():
    sender_pub = request.form['sender_pub'].strip()
    ok, msg = blockchain.add_l2_transaction(
        sender_pub,
        request.form['sender_priv'].strip(),
        request.form['recipient_pub'].strip(),
        request.form['amount']
    )
    if not ok:
        return redirect(url_for('index', msg=msg))
    
    # Otomatis Rollup & Cetak Blok ke Layer 1 agar tidak tertunda
    last_block = blockchain.get_last_block()
    proof = blockchain.proof_of_work(last_block['proof'])
    prev_hash = blockchain.hash_block(last_block)
    batch = list(blockchain.l2_mempool)
    blockchain.l2_mempool = []
    block = blockchain.create_block(proof, prev_hash, batch)
    return redirect(url_for('index', msg=f"Transaksi instan berhasil & langsung disahkan ke Blok #{block['index']}!"))

@app.route('/balance', methods=['POST'])
def balance():
    addr = request.form['address'].strip()
    bal = blockchain.get_balance(addr)
    return redirect(url_for('index', msg=f"Saldo untuk {addr[:16]}... adalah: {bal}"))

@app.route('/api/chain', methods=['GET'])
def api_chain():
    return {'chain': blockchain.chain, 'length': len(blockchain.chain)}, 200

@app.route('/nodes/register', methods=['POST'])
def register_nodes():
    node_url = request.form['node_url'].strip()
    blockchain.register_node(node_url)
    return redirect(url_for('index', msg=f"Node {node_url} berhasil didaftarkan!"))

@app.route('/nodes/resolve', methods=['POST'])
def consensus():
    replaced = blockchain.resolve_conflicts()
    if replaced:
        msg = "Sinkronisasi berhasil! Rantai diperbarui mengikuti node dengan blok terpanjang."
    else:
        msg = "Rantai node ini sudah paling mutakhir (terpanjang)."
    return redirect(url_for('index', msg=msg))

def background_node_miner():
    nonce = 0
    while True:
        try:
            if blockchain.get_circulating_supply() >= MAX_SUPPLY:
                time.sleep(60)
                continue

            last_block = blockchain.get_last_block()
            # Cek jika waktu 20 menit habis, reset ronde tanpa reward blok
            if blockchain.get_block_time_left() <= 0:
                last_block['timestamp'] = time.time()
                blockchain.save_data()
                nonce = 0
                continue

            prev_hash = blockchain.hash_block(last_block)
            miner_addr = TREASURY_WALLET['public_key']
            target_hex = blockchain.get_current_target_hex()
            share_target_hex = blockchain.get_share_target_hex()

            # Hitung batch kecil agar CPU tidak hang & tetap responsif melayani web
            for _ in range(500):
                nonce += 1
                valid_block, _ = blockchain.verify_mobile_pow(prev_hash, miner_addr, nonce, target_hex)
                if valid_block:
                    batch = list(blockchain.l2_mempool)
                    total_fees = sum(float(tx.get('fee', 0)) for tx in batch)
                    reward = blockchain.get_current_reward()
                    total_payout = round(reward + total_fees, 8)
                    if total_payout > 0:
                        batch.append({
                            'pengirim': 'SISTEM_REWARD',
                            'penerima': miner_addr,
                            'jumlah': total_payout,
                            'signature': f'NODE_BLOCK_POW_{nonce}',
                            'status': f'Auto-Node Block Reward ({reward}) + Fee ({total_fees})'
                        })
                    blockchain.l2_mempool = []
                    blockchain.create_block(nonce, prev_hash, batch)
                    try:
                        p2p_5000.broadcast_to_peers('/blocks/receive', blockchain.chain[-1])
                    except Exception:
                        pass
                    nonce = 0
                    break

                valid_share, _ = blockchain.verify_mobile_pow(prev_hash, miner_addr, nonce, share_target_hex)
                if valid_share and (blockchain.get_circulating_supply() + SHARE_REWARD <= MAX_SUPPLY):
                    last_block['transaksi_batch'].append({
                        'pengirim': 'SISTEM_REWARD',
                        'penerima': miner_addr,
                        'jumlah': SHARE_REWARD,
                        'signature': f'NODE_SHARE_POW_{nonce}',
                        'status': 'Auto-Node Share (1 GMC)'
                    })
                    blockchain.save_data()
                    # Jeda singkat setelah dapat share agar suplai tidak terkuras terlalu cepat
                    time.sleep(5)
                    break

            time.sleep(0.2)
        except Exception:
            time.sleep(5)


@app.route('/p2p/status', methods=['GET'])
def p2p_status():
    return jsonify(p2p_5000.data), 200

@app.route('/p2p/add_peer', methods=['POST'])
def p2p_add_peer():
    req = request.get_json() or {}
    peer = req.get('peer')
    if peer and p2p_5000.add_peer(peer):
        return jsonify({"status": "success", "peers": p2p_5000.data["peers"]}), 201
    return jsonify({"status": "ignored atau invalid"}), 400

@app.route('/p2p/sync', methods=['GET'])
def p2p_sync():
    updated, new_chain = p2p_5000.pull_and_sync_chain(blockchain.chain)
    if updated:
        blockchain.chain = new_chain
        blockchain.save_data()
        return jsonify({"status": "synced", "length": len(blockchain.chain)}), 200
    return jsonify({"status": "already_up_to_date", "length": len(blockchain.chain)}), 200


def background_p2p_sync():
    while True:
        try:
            updated, new_chain = p2p_5000.pull_and_sync_chain(blockchain.chain)
            if updated:
                blockchain.chain = new_chain
                blockchain.save_data()
                print(f"[P2P-5000] Chain tersinkronisasi! Panjang: {len(blockchain.chain)}")
        except Exception:
            pass
        time.sleep(20)

threading.Thread(target=background_p2p_sync, daemon=True).start()

threading.Thread(target=background_node_miner, daemon=True).start()

if __name__ == '__main__':
    port = int(PORT_NUM)
    app.run(host='0.0.0.0', port=port)
