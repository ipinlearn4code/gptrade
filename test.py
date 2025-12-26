import time
import json
import random
from playwright.sync_api import sync_playwright

# --- KONFIGURASI ---
USER_DATA_DIR = "./gpt_user_data"
HEADLESS_MODE = False 

# Simulasi data yang mau dikirim (bisa dari Excel/Database nantinya)
ANTRIAN_DATA = [
    {"id": 101, "nama": "Budi", "request": "Cek status user ini"},
    {"id": 102, "nama": "Siti", "request": "Verifikasi email user ini"},
    {"id": 103, "nama": "Joko", "request": "Apakah user ini aktif?"},
]

def run_bot():
    with sync_playwright() as p:
        print("[INIT] Membuka Browser dengan Mode Ringan...")
        
        try:
            browser = p.chromium.launch_persistent_context(
                user_data_dir=USER_DATA_DIR,
                headless=HEADLESS_MODE,
                channel="chrome",  # <-- PENTING: Memakai Google Chrome asli di PC Anda
                viewport={"width": 1000, "height": 800}, # Ukuran window jangan terlalu besar
                args=[
                    "--disable-blink-features=AutomationControlled",
                    "--disable-gpu",                # <--- PENTING: Matikan akselerasi GPU (sumber utama lag)
                    "--disable-software-rasterizer", # <--- PENTING: Matikan Rasterizer
                    "--disable-dev-shm-usage",      # Gunakan disk alih-alih RAM untuk temp file
                    "--no-sandbox",
                    "--disable-extensions",         # Matikan ekstensi lain yg memberatkan
                    "--disable-background-networking",
                ]
            )
        except Exception as e:
            print(f"Error membuka Chrome: {e}")
            print("⚠️ Jika error, hapus baris 'channel=chrome' (mungkin Anda belum install Chrome biasa).")
            return

        page = browser.pages[0]
        
        # Set timeout default lebih panjang (60 detik) biar gak gampang error
        page.set_default_timeout(60000) 
        
        print("Mencoba buka Google untuk tes koneksi...")
        try:
            page.goto("https://google.com")
            print("✅ Google terbuka! Koneksi lancar.")
        except:
            print("❌ Masih berat membuka Google.")
        
        print("Navigasi ke ChatGPT...")
        page.goto("https://chatgpt.com/")

        print("\n" + "="*50)
        print("  BROWSER SUDAH TERBUKA")
        print("  1. Login Manual / Selesaikan Cloudflare.")
        print("  2. Pastikan halaman Chat sudah siap.")
        print("="*50 + "\n")

        # Index untuk mengambil data dari list contoh
        data_index = 0

        # --- LOOPING MENUNGGU PERINTAH (SAMA SEPERTI SEBELUMNYA) ---
        while True:
            print(f"\n[STANDBY] Data berikutnya: {ANTRIAN_DATA[data_index % len(ANTRIAN_DATA)]['nama']}")
            user_input = input(">>> Ketik '1' kirim, 'q' keluar: ")

            if user_input.lower() == 'q':
                break
            
            elif user_input == '1':
                current_data = ANTRIAN_DATA[data_index % len(ANTRIAN_DATA)]
                data_index += 1
                
                # ... (bagian atas loop sama) ...
            
                # ... (bagian atas loop sama) ...
            
                print(f"[PROCESS] Mengirim data ID {current_data['id']}...")
                try:
                    # 1. Kirim Prompt
                    prompt = (
                        f"Data: {json.dumps(current_data)}. "
                        "Analisa dan return JSON valid: {id, nama, status_analisa, rekomendasi}. "
                        "HANYA JSON."
                    )
                    
                    # Pastikan input box siap
                    page.wait_for_selector("#prompt-textarea", state="visible")
                    page.click("#prompt-textarea")
                    page.fill("#prompt-textarea", prompt)
                    time.sleep(0.5)
                    page.keyboard.press("Enter")
                    
                    # 2. Tunggu Response (SOFT WAIT)
                    # Kita pakai try-except agar script TIDAK CRASH jika tombol send telat muncul
                    print("Menunggu balasan GPT...")
                    try:
                        # Tunggu tombol send (panah atas) muncul lagi
                        page.wait_for_selector("button[data-testid='send-button']", timeout=30000)
                        time.sleep(1) # Tambahan waktu napas agar teks render sempurna
                    except:
                        print("⚠️ Waktu tunggu tombol habis, tapi kita coba baca text yang ada...")

                    # 3. EKSTRAKSI DATA (METODE UNIVERSAL)
                    # Ambil semua chat bubble dari assistant
                    assistant_msgs = page.query_selector_all("div[data-message-author-role='assistant']")
                    
                    if assistant_msgs:
                        # Ambil pesan TERAKHIR (paling baru)
                        last_msg = assistant_msgs[-1]
                        
                        # Ambil seluruh teks apa adanya (termasuk <p>, <br>, <code>, dll)
                        # .inner_text() otomatis merubah <br> menjadi baris baru
                        raw_text = last_msg.inner_text()
                        
                        print(f"\n[DEBUG] Raw Text: {raw_text[:50]}...") # Cek sekilas
                        
                        # 4. JSON FINDER (Cari kurung kurawal)
                        # Kita cari posisi kurung kurawal '{' pertama dan '}' terakhir
                        start_index = raw_text.find('{')
                        end_index = raw_text.rfind('}') + 1
                        
                        if start_index != -1 and end_index != 0:
                            json_str = raw_text[start_index:end_index]
                            
                            # Parsing ke Python Dictionary
                            hasil_akhir = json.loads(json_str)
                            
                            print("\n✅ DATA DITEMUKAN:")
                            print(json.dumps(hasil_akhir, indent=2))
                            print(f"Status: {hasil_akhir.get('status_analisa')}")
                            print("-" * 20)
                        else:
                            print("❌ Gagal menemukan format JSON kurung kurawal {}.")
                    else:
                        print("❌ Elemen chat tidak ditemukan sama sekali.")

                except json.JSONDecodeError:
                    print("❌ Text ditemukan tapi format JSON error (mungkin kepotong).")
                except Exception as e:
                    print(f"❌ Error System: {e}")

        browser.close()

if __name__ == "__main__":
    run_bot()