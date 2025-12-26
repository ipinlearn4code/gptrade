import MetaTrader5 as mt5
import pandas as pd
from datetime import datetime, timedelta
import pytz
import time
import json
from playwright.sync_api import sync_playwright

# ================= K O N F I G U R A S I =================
SYMBOL = "XAUUSD"
TIMEFRAME = mt5.TIMEFRAME_M15
MAGIC_NUMBER = 234000
LOT_PER_GRID = 0.01
GRID_COUNT = 3
USER_DATA_DIR = "./gptrade_user_data"

# Mapping Sesi
SESSION_MAP = {
    "asia": (0, 9), "london": (7, 16), "newyork": (13, 22), "overlap": (13, 16)
}

# Template JSON untuk Prompt Pertama (Indoctrination)
JSON_TEMPLATE_STR = """
{
  "meta": {
    "symbol": "XAUUSD", "timeframe": "15m", "analysis_time": "YYYY-MM-DD HH:MM UTC+7", "data_status": "valid"
  },
  "market_structure": {
    "trend": "bullish | bearish | sideways",
    "structure": "higher_high_higher_low | lower_low_lower_high | range"
  },
  "key_levels": {
    "resistance": [price1, price2], "support": [price1, price2]
  },
  "main_setup": {
    "bias": "long | short",
    "entry_zone": [price_min, price_max],
    "stop_loss": price,
    "take_profit": { "tp1": price, "tp2": price },
    "risk_reward": "1:3"
  },
  "running_estimation": { "duration": "1-3 hours", "volatility": "medium" },
  "confidence_level": "high | medium | low"
}
"""

# ================= HELPER FUNCTIONS =================

def init_mt5():
    if not mt5.initialize():
        print("❌ Init failed:", mt5.last_error())
        return False
    return True

def get_market_session(dt_utc):
    h = dt_utc.hour
    if SESSION_MAP["overlap"][0] <= h < SESSION_MAP["overlap"][1]: return "london_newyork_overlap"
    if SESSION_MAP["newyork"][0] <= h < SESSION_MAP["newyork"][1]: return "newyork"
    if SESSION_MAP["london"][0] <= h < SESSION_MAP["london"][1]: return "london"
    if SESSION_MAP["asia"][0] <= h < SESSION_MAP["asia"][1]: return "asia"
    return "sideways_quiet"

def get_ohlc_data(count=50):
    """
    Mengambil data candle sejumlah 'count'.
    Candle terakhir (sedang jalan) dibuang agar data valid close.
    """
    # Ambil count + 1 (karena yg terakhir belum close)
    rates = mt5.copy_rates_from_pos(SYMBOL, TIMEFRAME, 0, count + 1)
    
    if rates is None or len(rates) < 2:
        return None

    df = pd.DataFrame(rates)
    df['time'] = pd.to_datetime(df['time'], unit='s')
    
    # Buang candle terakhir (running)
    df = df.iloc[:-1] 
    
    ohlc_list = []
    for _, row in df.iterrows():
        dt_str = row['time'].strftime("%Y-%m-%d %H:%M")
        ohlc_list.append([
            dt_str, float(row['open']), float(row['high']), 
            float(row['low']), float(row['close']), int(row['tick_volume'])
        ])
    
    # Tentukan sesi saat ini
    now_utc = datetime.now(pytz.utc)
    
    payload = {
        "symbol": SYMBOL,
        "timeframe": "15m",
        "timezone": "GMT+0",
        "session": get_market_session(now_utc),
        "ohlc": ohlc_list
    }
    return payload

def check_previous_trade_status():
    """
    Mengecek history deal terakhir dengan MAGIC_NUMBER ini.
    Mengembalikan: "Hit TP", "Hit SL", atau "Running / No Trade"
    """
    # Cek history 24 jam terakhir
    from_date = datetime.now() - timedelta(hours=24)
    deals = mt5.history_deals_get(from_date, datetime.now(), group=SYMBOL)
    
    if deals:
        # Filter deal milik bot ini (Magic Number) dan Entry Out (Close Position)
        bot_deals = [d for d in deals if d.magic == MAGIC_NUMBER and d.entry == mt5.DEAL_ENTRY_OUT]
        
        if bot_deals:
            last_deal = bot_deals[-1] # Ambil yang paling baru
            
            # Logika profit > 0 = TP, profit < 0 = SL
            # (Simplifikasi: bisa jadi manual close, tapi kita anggap result)
            if last_deal.profit > 0:
                return f"HIT TP (Profit: {last_deal.profit})"
            elif last_deal.profit < 0:
                return f"HIT SL (Loss: {last_deal.profit})"
    
    return "No recent trade / Still Running"

def execute_grid_trade(signal):
    setup = signal.get("main_setup")
    if not setup: return

    bias = setup["bias"].lower()
    entry_zone = setup["entry_zone"]
    sl = float(setup["stop_loss"])
    tp1 = float(setup["take_profit"]["tp1"])
    tp2 = float(setup["take_profit"]["tp2"])
    
    low_p, high_p = min(entry_zone), max(entry_zone)
    step = (high_p - low_p) / (GRID_COUNT - 1) if GRID_COUNT > 1 else 0
    
    levels = [low_p + (step * i) for i in range(GRID_COUNT)]
    
    action = mt5.ORDER_TYPE_BUY_LIMIT if bias == "long" else mt5.ORDER_TYPE_SELL_LIMIT
    
    print(f"🚀 EXECUTE {bias.upper()} | Zone: {entry_zone} | TP1: {tp1} | TP2: {tp2}")

    for price in levels:
        price = float(f"{price:.2f}")
        lot_split = round(LOT_PER_GRID / 2, 2)
        if lot_split < 0.01: lot_split = 0.01
        
        # Kirim 2 order per level (TP1 & TP2)
        send_order(action, price, lot_split, sl, tp1, f"G-TP1")
        send_order(action, price, lot_split, sl, tp2, f"G-TP2")

def send_order(type_ord, price, lot, sl, tp, cmt):
    req = {
        "action": mt5.TRADE_ACTION_PENDING,
        "symbol": SYMBOL,
        "volume": lot,
        "type": type_ord,
        "price": price,
        "sl": sl,
        "tp": tp,
        "magic": MAGIC_NUMBER,
        "comment": cmt,
        "type_time": mt5.ORDER_TIME_DAY,
        "type_filling": mt5.ORDER_FILLING_RETURN,
    }
    res = mt5.order_send(req)
    if res.retcode != mt5.TRADE_RETCODE_DONE:
        print(f"⚠️ Order Fail {price}: {res.comment}")

# ================= AI BRAIN =================

def get_gpt_analysis(payload, is_first_run, last_status):
    with sync_playwright() as p:
        browser = p.chromium.launch_persistent_context(
            user_data_dir=USER_DATA_DIR,
            headless=False,
            channel="chrome",
            args=["--disable-blink-features=AutomationControlled", "--no-sandbox"]
        )
        page = browser.pages[0]
        try:
            page.goto("https://chatgpt.com/")
            page.wait_for_selector("#prompt-textarea", timeout=10000)

            # --- KONSTRUKSI PROMPT DINAMIS ---
            prompt = ""
            
            if is_first_run:
                # PROMPT 1: Inisialisasi + Template
                prompt = (
                    f"Ini adalah data awal market (100 candle).\n"
                    f"Data: {json.dumps(payload)}\n\n"
                    f"Tugas: Analisa market structure dan tentukan setup intraday.\n"
                    f"RULES UTAMA: Output HARUS JSON mengikuti template ini persis:\n"
                    f"{JSON_TEMPLATE_STR}\n"
                    f"JANGAN ADA TEKS LAIN SELAIN JSON."
                )
            else:
                # PROMPT 2 dst: Update + Status Trade
                prompt = (
                    f"Last trade status: {last_status}.\n"
                    f"Ini update candle terbaru (30-50 candle terakhir).\n"
                    f"Data: {json.dumps(payload)}\n\n"
                    f"Tolong update analisa dan berikan setup trading JSON.\n"
                    f"Rules: Berikan output HANYA JSON sesuai template yang disepakati (meta, market_structure, key_levels, main_setup). "
                    f"Jangan ada teks lain."
                )

            # Kirim Prompt
            page.click("#prompt-textarea")
            page.fill("#prompt-textarea", prompt)
            time.sleep(0.5)
            page.keyboard.press("Enter")

            # Tunggu & Ambil Response
            print("⏳ Menunggu analisa GPT...")
            page.wait_for_selector("button[data-testid='send-button']", timeout=60000)
            
            # Parse Response
            msgs = page.query_selector_all("div[data-message-author-role='assistant']")
            if msgs:
                raw = msgs[-1].inner_text()
                start, end = raw.find('{'), raw.rfind('}') + 1
                if start != -1 and end != 0:
                    return json.loads(raw[start:end])
            
            print("❌ Gagal parsing JSON response.")
            return None
        
        except Exception as e:
            print(f"❌ Error Browser: {e}")
            return None
        finally:
            browser.close()

# ================= MAIN LOOP =================

def main():
    if not init_mt5(): return
    print(f"⚡ GPT-EA LIVE | {SYMBOL} M15 | Magic: {MAGIC_NUMBER}")
    
    last_candle_id = None
    is_first_run = True  # Flag untuk menandai run pertama

    while True:
        now = datetime.now()
        
        # Trigger tiap close candle M15 (detik 0-30)
        if now.minute % 15 == 0 and 0 <= now.second < 30:
            current_id = f"{now.hour}:{now.minute}"
            if last_candle_id == current_id:
                time.sleep(1)
                continue
            
            print(f"\n⏰ NEW CANDLE: {current_id}")
            time.sleep(3) # Tunggu MT5 sync

            # 1. Tentukan Jumlah Data
            # Run pertama 100, selanjutnya 50 (cukup untuk context + update)
            fetch_count = 100 if is_first_run else 50
            
            # 2. Ambil Data OHLC
            data = get_ohlc_data(count=fetch_count)
            
            # 3. Cek Status Trade Terakhir (Hanya jika bukan run pertama)
            trade_status = "Baru mulai (First Run)"
            if not is_first_run:
                trade_status = check_previous_trade_status()
            
            print(f"📊 Fetching {fetch_count} data | Status: {trade_status}")

            # 4. Kirim ke GPT
            if data:
                signal = get_gpt_analysis(data, is_first_run, trade_status)
                
                if signal:
                    print("✅ Signal Valid. Cek Confidence...")
                    conf = signal.get("confidence_level", "low").lower()
                    
                    if conf in ["high", "medium"]:
                        execute_grid_trade(signal)
                        
                        # Set flag first_run jadi False setelah sukses mengirim order pertama
                        if is_first_run:
                            is_first_run = False
                            print("🔹 Mode beralih ke: UPDATE (30-50 data)")
                    else:
                        print(f"⚠️ Confidence '{conf}' terlalu rendah. Skip trade.")
            
            last_candle_id = current_id
            time.sleep(60)
        else:
            time.sleep(1)

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        mt5.shutdown()