package main

import (
	"crypto/ecdsa"
	"crypto/elliptic"
	"crypto/rand"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"html"
	"math/big"
	"net/http"
	"net/url"
	"os"
	"strconv"
	"strings"
	"sync"
	"time"
)

const DataFile = "blockchain.json"
const RewardMining = 10.0

type Transaksi struct {
	Pengirim  string  `json:"pengirim"`
	Penerima  string  `json:"penerima"`
	Jumlah    float64 `json:"jumlah"`
	Nonce     *int    `json:"nonce"`
	Signature *string `json:"signature"`
}

type Blok struct {
	Index          int         `json:"index"`
	Timestamp      int64       `json:"timestamp"`
	Transaksi      []Transaksi `json:"transaksi"`
	Proof          int         `json:"proof"`
	HashSebelumnya string      `json:"hash_sebelumnya"`
}

type Blockchain struct {
	Chain            []Blok      `json:"chain"`
	TransaksiTertunda []Transaksi `json:"transaksi_tertunda"`
	mu               sync.Mutex
}

var geoChain Blockchain

// ---------- Wallet & Signature ----------
func buatWallet() (string, string, string) {
	priv, _ := ecdsa.GenerateKey(elliptic.P256(), rand.Reader)
	privateHex := fmt.Sprintf("%064x", priv.D)
	publicHex := fmt.Sprintf("%064x%064x", priv.PublicKey.X, priv.PublicKey.Y)
	hash := sha256.Sum256(mustHex(publicHex))
	alamat := "GEO" + hex.EncodeToString(hash[:])[:40]
	return privateHex, publicHex, alamat
}

func mustHex(s string) []byte {
	b, _ := hex.DecodeString(s)
	return b
}

func privateKePublic(privateHex string) (string, error) {
	d, ok := new(big.Int).SetString(privateHex, 16)
	if !ok || len(privateHex) != 64 {
		return "", fmt.Errorf("private key tidak valid")
	}
	x, y := elliptic.P256().ScalarBaseMult(d.Bytes())
	return fmt.Sprintf("%064x%064x", x, y), nil
}

func tandaTangani(privateHex, data string) string {
	d, _ := new(big.Int).SetString(privateHex, 16)
	x, y := elliptic.P256().ScalarBaseMult(d.Bytes())
	priv := &ecdsa.PrivateKey{PublicKey: ecdsa.PublicKey{Curve: elliptic.P256(), X: x, Y: y}, D: d}
	hash := sha256.Sum256([]byte(data))
	r, s, _ := ecdsa.Sign(rand.Reader, priv, hash[:])
	return fmt.Sprintf("%064x%064x", r, s)
}

func verifikasi(publicHex, data, signatureHex string) bool {
	if len(publicHex) != 128 || len(signatureHex) != 128 {
		return false
	}
	x, ok1 := new(big.Int).SetString(publicHex[:64], 16)
	y, ok2 := new(big.Int).SetString(publicHex[64:], 16)
	r, ok3 := new(big.Int).SetString(signatureHex[:64], 16)
	s, ok4 := new(big.Int).SetString(signatureHex[64:], 16)
	if !ok1 || !ok2 || !ok3 || !ok4 || !elliptic.P256().IsOnCurve(x, y) {
		return false
	}
	pub := &ecdsa.PublicKey{Curve: elliptic.P256(), X: x, Y: y}
	hash := sha256.Sum256([]byte(data))
	return ecdsa.Verify(pub, hash[:], r, s)
}

// ---------- Blockchain ----------
func hashBlok(b Blok) string {
	data, _ := json.Marshal(b)
	hash := sha256.Sum256(data)
	return hex.EncodeToString(hash[:])
}

func validasiProof(proofTerakhir, proof int) bool {
	tebakan := fmt.Sprintf("%d%d", proofTerakhir, proof)
	hash := sha256.Sum256([]byte(tebakan))
	return strings.HasPrefix(hex.EncodeToString(hash[:]), "0000")
}

func (bc *Blockchain) simpanData() {
	data, _ := json.MarshalIndent(bc, "", "  ")
	os.WriteFile(DataFile+".tmp", data, 0644)
	os.Rename(DataFile+".tmp", DataFile)
}

func (bc *Blockchain) muatData() {
	if data, err := os.ReadFile(DataFile); err == nil {
		json.Unmarshal(data, bc)
	}
	if len(bc.Chain) == 0 {
		bc.buatBlok(100, "0")
	}
	if bc.TransaksiTertunda == nil {
		bc.TransaksiTertunda = []Transaksi{}
	}
}

func (bc *Blockchain) buatBlok(proof int, hashSebelumnya string) Blok {
	if hashSebelumnya == "" {
		hashSebelumnya = hashBlok(bc.Chain[len(bc.Chain)-1])
	}
	tx := bc.TransaksiTertunda
	if tx == nil {
		tx = []Transaksi{}
	}
	blok := Blok{
		Index: len(bc.Chain) + 1, Timestamp: time.Now().Unix(),
		Transaksi: tx, Proof: proof, HashSebelumnya: hashSebelumnya,
	}
	bc.TransaksiTertunda = []Transaksi{}
	bc.Chain = append(bc.Chain, blok)
	bc.simpanData()
	return blok
}

func (bc *Blockchain) hitungSaldo(publicKey string) float64 {
	saldo := 0.0
	for _, blok := range bc.Chain {
		for _, tx := range blok.Transaksi {
			if tx.Penerima == publicKey {
				saldo += tx.Jumlah
			}
			if tx.Pengirim == publicKey {
				saldo -= tx.Jumlah
			}
		}
	}
	for _, tx := range bc.TransaksiTertunda {
		if tx.Pengirim == publicKey {
			saldo -= tx.Jumlah
		}
	}
	return saldo
}

func (bc *Blockchain) nonceBerikutnya(publicKey string) int {
	nonce := 0
	for _, blok := range bc.Chain {
		for _, tx := range blok.Transaksi {
			if tx.Pengirim == publicKey {
				nonce++
			}
		}
	}
	for _, tx := range bc.TransaksiTertunda {
		if tx.Pengirim == publicKey {
			nonce++
		}
	}
	return nonce
}

func formatJumlah(j float64) string {
	return strconv.FormatFloat(j, 'f', -1, 64)
}

func (bc *Blockchain) tambahTransaksi(pengirim, penerima string, jumlah float64, nonce *int, signature *string, isReward bool) (bool, string) {
	pengirim = strings.TrimSpace(pengirim)
	penerima = strings.TrimSpace(penerima)
	if pengirim == "" || penerima == "" {
		return false, "Pengirim dan penerima tidak boleh kosong!"
	}
	if pengirim == penerima {
		return false, "Tidak dapat mengirim koin ke diri sendiri!"
	}
	if jumlah <= 0 {
		return false, "Jumlah koin harus lebih dari 0!"
	}
	if pengirim == "SISTEM_REWARD" {
		if !isReward || jumlah != RewardMining {
			return false, "Transaksi DITOLAK! Pengirim tidak valid."
		}
	} else {
		if nonce == nil || signature == nil {
			return false, "Transaksi DITOLAK! Tanda tangan private key tidak valid!"
		}
		data := fmt.Sprintf("%s%s%s%d", pengirim, penerima, formatJumlah(jumlah), *nonce)
		if !verifikasi(pengirim, data, *signature) {
			return false, "Transaksi DITOLAK! Tanda tangan private key tidak valid!"
		}
		if *nonce != bc.nonceBerikutnya(pengirim) {
			return false, "Transaksi DITOLAK! Nonce tidak valid / transaksi duplikat!"
		}
		if saldo := bc.hitungSaldo(pengirim); saldo < jumlah {
			return false, fmt.Sprintf("Transaksi DITOLAK! Saldo hanya %v koin (butuh %v koin).", saldo, jumlah)
		}
	}
	bc.TransaksiTertunda = append(bc.TransaksiTertunda, Transaksi{pengirim, penerima, jumlah, nonce, signature})
	bc.simpanData()
	return true, fmt.Sprintf("Transaksi BERHASIL masuk antrean Blok #%d!", bc.Chain[len(bc.Chain)-1].Index+1)
}

func (bc *Blockchain) validasiRantai() bool {
	saldo := map[string]float64{}
	for i := 1; i < len(bc.Chain); i++ {
		sekarang, sebelumnya := bc.Chain[i], bc.Chain[i-1]
		if sekarang.HashSebelumnya != hashBlok(sebelumnya) {
			return false
		}
		if !validasiProof(sebelumnya.Proof, sekarang.Proof) {
			return false
		}
		jumlahReward := 0
		for _, tx := range sekarang.Transaksi {
			if tx.Pengirim == "SISTEM_REWARD" {
				jumlahReward++
				if tx.Jumlah != RewardMining || jumlahReward > 1 {
					return false
				}
			} else {
				if tx.Nonce == nil || tx.Signature == nil {
					return false
				}
				data := fmt.Sprintf("%s%s%s%d", tx.Pengirim, tx.Penerima, formatJumlah(tx.Jumlah), *tx.Nonce)
				if !verifikasi(tx.Pengirim, data, *tx.Signature) || saldo[tx.Pengirim] < tx.Jumlah {
					return false
				}
				saldo[tx.Pengirim] -= tx.Jumlah
			}
			saldo[tx.Penerima] += tx.Jumlah
		}
	}
	return true
}

// ---------- Web ----------
func redirectPesan(w http.ResponseWriter, r *http.Request, pesan string) {
	http.Redirect(w, r, "/?pesan="+url.QueryEscape(pesan), http.StatusSeeOther)
}

func home(w http.ResponseWriter, r *http.Request) {
	geoChain.mu.Lock()
	defer geoChain.mu.Unlock()
	chainJSON, _ := json.MarshalIndent(geoChain.Chain, "", "  ")
	pendingJSON, _ := json.MarshalIndent(geoChain.TransaksiTertunda, "", "  ")
	status := "Rantai Valid"
	if !geoChain.validasiRantai() {
		status = "Rantai Tidak Valid!"
	}
	pesan := r.URL.Query().Get("pesan")
	alert := ""
	if pesan != "" {
		alert = `<div class="alert">` + html.EscapeString(pesan) + `</div>`
	}
	fmt.Fprintf(w, `<!DOCTYPE html><html lang="id"><head><meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>GeoMiningGlobal Node Go</title><style>
body{font-family:sans-serif;background:#121212;color:#eee;padding:15px;max-width:800px;margin:auto}
.card{background:#1e1e1e;padding:15px;border-radius:10px;margin-bottom:15px;border:1px solid #333}
input,button{width:100%%;padding:10px;margin-top:8px;border-radius:6px;border:none;box-sizing:border-box}
input{background:#2c2c2c;color:#fff}button{background:#00c853;color:#000;font-weight:bold}
.btn-mine{background:#ffab00}.btn-check{background:#29b6f6}.btn-wallet{background:#ab47bc;color:#fff}
.alert{padding:12px;background:#263238;border-left:4px solid #00c853;margin-bottom:15px;word-break:break-all}
pre{background:#000;padding:10px;border-radius:6px;overflow-x:auto;font-size:12px;max-height:400px}
</style></head><body>
<h2>GeoMiningGlobal Explorer (Go) - %s</h2>%s
<div class="card"><h3>0. Buat Wallet Baru</h3>
<form action="/buat-wallet" method="post"><button class="btn-wallet">Buat Wallet Baru</button></form></div>
<div class="card"><h3>1. Tambang Blok (Reward 10 Koin)</h3>
<form action="/mine-web" method="post"><input name="miner" placeholder="Public Key Penambang" required>
<button class="btn-mine">Mining Blok Baru</button></form></div>
<div class="card"><h3>2. Kirim Koin (Wajib Private Key)</h3>
<form action="/kirim-web" method="post">
<input type="password" name="private_key" placeholder="Private Key Pengirim" required>
<input name="penerima" placeholder="Public Key Penerima" required>
<input type="number" step="any" name="jumlah" placeholder="Jumlah Koin" required>
<button>Tanda Tangani &amp; Kirim</button></form></div>
<div class="card"><h3>3. Cek Saldo Dompet</h3>
<form action="/saldo-web" method="post"><input name="nama" placeholder="Masukkan Public Key" required>
<button class="btn-check">Cek Saldo</button></form></div>
<div class="card"><h3>Mempool (%d)</h3><pre>%s</pre></div>
<div class="card"><h3>Rantai Blok (%d Blok)</h3><pre>%s</pre></div>
</body></html>`, status, alert, len(geoChain.TransaksiTertunda),
		html.EscapeString(string(pendingJSON)), len(geoChain.Chain), html.EscapeString(string(chainJSON)))
}

func main() {
	geoChain.muatData()

	http.HandleFunc("/", home)
	http.HandleFunc("/buat-wallet", func(w http.ResponseWriter, r *http.Request) {
		priv, pub, alamat := buatWallet()
		redirectPesan(w, r, fmt.Sprintf("WALLET BARU! Alamat: %s | Public Key: %s | Private Key (RAHASIA): %s", alamat, pub, priv))
	})
	http.HandleFunc("/mine-web", func(w http.ResponseWriter, r *http.Request) {
		geoChain.mu.Lock()
		defer geoChain.mu.Unlock()
		miner := strings.TrimSpace(r.FormValue("miner"))
		if len(miner) != 128 {
			redirectPesan(w, r, "Mining DITOLAK! Masukkan Public Key yang valid.")
			return
		}
		proof := 0
		terakhir := geoChain.Chain[len(geoChain.Chain)-1].Proof
		for !validasiProof(terakhir, proof) {
			proof++
		}
		geoChain.tambahTransaksi("SISTEM_REWARD", miner, RewardMining, nil, nil, true)
		blok := geoChain.buatBlok(proof, "")
		redirectPesan(w, r, fmt.Sprintf("Sukses! Blok #%d ditambang (+10 koin).", blok.Index))
	})
	http.HandleFunc("/kirim-web", func(w http.ResponseWriter, r *http.Request) {
		geoChain.mu.Lock()
		defer geoChain.mu.Unlock()
		privateKey := strings.TrimSpace(r.FormValue("private_key"))
		penerima := strings.TrimSpace(r.FormValue("penerima"))
		jumlah, err := strconv.ParseFloat(r.FormValue("jumlah"), 64)
		pengirim, err2 := privateKePublic(privateKey)
		if err != nil || err2 != nil {
			redirectPesan(w, r, "Private Key atau jumlah koin tidak valid!")
			return
		}
		nonce := geoChain.nonceBerikutnya(pengirim)
		data := fmt.Sprintf("%s%s%s%d", pengirim, penerima, formatJumlah(jumlah), nonce)
		signature := tandaTangani(privateKey, data)
		_, pesan := geoChain.tambahTransaksi(pengirim, penerima, jumlah, &nonce, &signature, false)
		redirectPesan(w, r, pesan)
	})
	http.HandleFunc("/saldo-web", func(w http.ResponseWriter, r *http.Request) {
		geoChain.mu.Lock()
		defer geoChain.mu.Unlock()
		nama := strings.TrimSpace(r.FormValue("nama"))
		redirectPesan(w, r, fmt.Sprintf("Saldo dompet saat ini: %v koin.", geoChain.hitungSaldo(nama)))
	})

	fmt.Println("GeoMiningGlobal Go Node jalan di http://127.0.0.1:5000")
	http.ListenAndServe("0.0.0.0:5000", nil)
}