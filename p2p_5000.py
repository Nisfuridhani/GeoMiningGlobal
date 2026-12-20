import json
import os
import time
import requests

DATA_FILE = "p2p_data_5000.json"
CHAIN_FILE = "mainnet_data_5000.json"

class P2PNode5000:
    def __init__(self):
        self.data = self.load_p2p_data()

    def load_p2p_data(self):
        if os.path.exists(DATA_FILE):
            with open(DATA_FILE, "r") as f:
                return json.load(f)
        return {
            "node_id": "node_5000",
            "host": "0.0.0.0",
            "port": 5000,
            "peers": [],
            "sync_status": {"last_sync": None, "total_synced_blocks": 0}
        }

    def save_p2p_data(self):
        with open(DATA_FILE, "w") as f:
            json.dump(self.data, f, indent=4)

    def add_peer(self, peer_address):
        # Membersihkan format http:// jika ada
        clean_addr = peer_address.replace("http://", "").replace("https://", "").strip("/")
        if clean_addr != "127.0.0.1:5000" and clean_addr not in self.data["peers"]:
            self.data["peers"].append(clean_addr)
            self.save_p2p_data()
            return True
        return False

    def broadcast_to_peers(self, endpoint, payload):
        results = {}
        for peer in self.data["peers"]:
            url = f"http://{peer}{endpoint}"
            try:
                res = requests.post(url, json=payload, timeout=3)
                results[peer] = res.status_code
            except requests.exceptions.RequestException:
                results[peer] = "offline"
        return results

    def pull_and_sync_chain(self, current_chain):
        longest_chain = current_chain
        updated = False

        for peer in self.data["peers"]:
            try:
                res = requests.get(f"http://{peer}/api/chain", timeout=3)
                if res.status_code == 200:
                    peer_data = res.json()
                    peer_chain = peer_data.get("chain", [])
                    if len(peer_chain) > len(longest_chain):
                        longest_chain = peer_chain
                        updated = True
            except requests.exceptions.RequestException:
                continue

        if updated:
            self.data["sync_status"]["last_sync"] = int(time.time())
            self.data["sync_status"]["total_synced_blocks"] = len(longest_chain)
            self.save_p2p_data()
            
            # Simpan chain terbaru ke mainnet_data_5000.json
            with open(CHAIN_FILE, "w") as f:
                json.dump(longest_chain, f, indent=4)

        return updated, longest_chain
