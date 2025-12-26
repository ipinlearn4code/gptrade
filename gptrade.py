import MetaTrader5 as mt5
import pandas as pd
from datetime import datetime, timedelta
import pytz
import time
import json
from playwright.sync_api import sync_playwright
import os
import sys

# Import configuration
try:
    from config import *
    print("✅ Configuration loaded from config.py")
except ImportError:
    print("❌ config.py not found!")
    print("📋 Please copy config.example.py to config.py and fill in your credentials")
    print("💡 Run: cp config.example.py config.py")
    sys.exit(1)

# Convert timeframe value to MT5 constant
TIMEFRAME = getattr(mt5, f'TIMEFRAME_M{TIMEFRAME_VALUE}', mt5.TIMEFRAME_M15)

# AI Analysis Configuration
JSON_TEMPLATE_STR = """
{"meta":{"symbol":"XAUUSD","timeframe":"15m","analysis_time":"YYYY-MM-DD HH:MM UTC+7","data_status":"valid"},"market_structure":{"trend":"bullish|bearish|sideways","structure":"hh_hl|ll_lh|range"},"key_levels":{"resistance":[0,0],"support":[0,0]},"main_setup":{"bias":"long|short","entry_zone":[0,0],"stop_loss":0,"take_profit":{"tp1":0,"tp2":0},"risk_reward":"1:3"},"running_estimation":{"duration":"1-3h","volatility":"low|medium|high"},"confidence_level":"high|medium|low"}
"""

# JSON Schema untuk validasi
JSON_SCHEMA = {
    "required": ["meta", "market_structure", "key_levels", "main_setup", "confidence_level"],
    "properties": {
        "main_setup": {"required": ["bias", "entry_zone", "stop_loss", "take_profit"]},
        "confidence_level": {"enum": ["high", "medium", "low"]}
    }
}

# ================= HELPER FUNCTIONS =================

def validate_json_signal(data):
    """Validasi cepat struktur JSON signal"""
    try:
        required_keys = ["meta", "market_structure", "key_levels", "main_setup", "confidence_level"]
        if not all(key in data for key in required_keys):
            return False
        
        setup = data.get("main_setup", {})
        setup_required = ["bias", "entry_zone", "stop_loss", "take_profit"]
        if not all(key in setup for key in setup_required):
            return False
            
        # Validate confidence level
        if data["confidence_level"].lower() not in ["high", "medium", "low"]:
            return False
            
        return True
    except (KeyError, TypeError, AttributeError):
        return False

def compress_json_payload(data):
    """Compress JSON dengan menghapus whitespace dan round numbers"""
    return json.dumps(data, separators=(',', ':'), ensure_ascii=False)

def check_mt5_connection():
    """Check dan reconnect MT5 jika perlu"""
    account_info = mt5.account_info()
    if account_info is None:
        print("⚠️ MT5 connection lost. Attempting reconnect...")
        mt5.shutdown()
        return init_mt5()
    return True

def get_account_status():
    """Get current account trading status"""
    account = mt5.account_info()
    if account is None:
        return "Disconnected"
    
    return {
        "login": account.login,
        "server": account.server,
        "balance": account.balance,
        "equity": account.equity,
        "margin_free": account.margin_free,
        "trade_allowed": account.trade_allowed,
        "currency": account.currency
    }

def init_mt5():
    """Initialize MT5 dengan proper login credentials"""
    # Initialize MT5 terminal
    if MT5_PATH:
        if not mt5.initialize(MT5_PATH):
            print(f"❌ MT5 Init failed (custom path): {mt5.last_error()}")
            return False
    else:
        if not mt5.initialize():
            print(f"❌ MT5 Init failed (auto-detect): {mt5.last_error()}")
            return False
    
    # Login ke account trading (WAJIB untuk trading real)
    if MT5_LOGIN and MT5_PASSWORD and MT5_SERVER:
        login_result = mt5.login(MT5_LOGIN, MT5_PASSWORD, MT5_SERVER)
        if not login_result:
            print(f"❌ Login failed: {mt5.last_error()}")
            print(f"Account: {MT5_LOGIN} | Server: {MT5_SERVER}")
            mt5.shutdown()
            return False
        
        # Verify connection
        account_info = mt5.account_info()
        if account_info is None:
            print("❌ Failed to get account info")
            mt5.shutdown()
            return False
        
        print(f"✅ MT5 Connected | Account: {account_info.login} | Server: {account_info.server}")
        print(f"Balance: ${account_info.balance} | Equity: ${account_info.equity}")
    else:
        print("⚠️ No login credentials - Demo/Testing mode only")
        # Cek apakah sudah login sebelumnya
        account_info = mt5.account_info()
        if account_info:
            print(f"✅ MT5 Already Connected | Account: {account_info.login}")
        else:
            print("❌ MT5 Not logged in - Perlu credentials untuk trading")
            return False
    
    # Test symbol availability
    symbol_info = mt5.symbol_info(SYMBOL)
    if symbol_info is None:
        print(f"❌ Symbol {SYMBOL} not found")
        mt5.shutdown()
        return False
    
    # Enable symbol for trading
    if not symbol_info.visible:
        if not mt5.symbol_select(SYMBOL, True):
            print(f"❌ Failed to enable {SYMBOL}")
            mt5.shutdown()
            return False
    
    print(f"✅ Symbol {SYMBOL} ready | Spread: {symbol_info.spread}")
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
    Mengambil data candle dengan payload optimized.
    Candle terakhir (sedang jalan) dibuang agar data valid close.
    """
    rates = mt5.copy_rates_from_pos(SYMBOL, TIMEFRAME, 0, count + 1)
    
    if rates is None or len(rates) < 2:
        return None

    # Optimasi: Skip DataFrame creation, langsung process array
    df = pd.DataFrame(rates[:-1])  # Buang candle terakhir langsung
    df['time'] = pd.to_datetime(df['time'], unit='s')
    
    # Optimasi payload: Compact structure dengan round ke 2 decimal
    ohlc_compact = []
    for _, row in df.iterrows():
        ohlc_compact.append([
            int(row['time'].timestamp()),  # Unix timestamp (lebih compact)
            round(float(row['open']), 2),
            round(float(row['high']), 2), 
            round(float(row['low']), 2),
            round(float(row['close']), 2),
            int(row['tick_volume'])
        ])
    
    # Payload optimized - hapus redundant info
    now_utc = datetime.now(pytz.utc)
    return {
        "s": SYMBOL,  # symbol shortened
        "tf": "15m",  # timeframe
        "sess": get_market_session(now_utc)[:3],  # session shortened (asi/lon/ny/ovr)
        "data": ohlc_compact,
        "count": len(ohlc_compact)
    }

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
    """Send order dengan validasi dan error handling"""
    # Check connection sebelum order
    if not check_mt5_connection():
        print("❌ Cannot send order - MT5 not connected")
        return False
    
    # Validate symbol info
    symbol_info = mt5.symbol_info(SYMBOL)
    if symbol_info is None:
        print(f"❌ Symbol {SYMBOL} not available")
        return False
    
    # Round price sesuai digits
    price = round(price, symbol_info.digits)
    sl = round(sl, symbol_info.digits)
    tp = round(tp, symbol_info.digits)
    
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
    
    if res.retcode == mt5.TRADE_RETCODE_DONE:
        print(f"✅ Order OK | {cmt} | Price: {price} | Ticket: {res.order}")
        return True
    else:
        print(f"❌ Order Failed | {cmt} | Price: {price}")
        print(f"   Error: {res.retcode} - {res.comment}")
        return False

# ================= BROWSER SESSION MANAGER =================

class GPTBrowserSession:
    def __init__(self):
        self.browser = None
        self.page = None
        self.playwright = None
        
    def initialize(self):
        """Initialize persistent browser session"""
        try:
            from playwright.sync_api import sync_playwright
            
            self.playwright = sync_playwright().start()
            
            self.browser = self.playwright.chromium.launch_persistent_context(
                user_data_dir=USER_DATA_DIR,
                headless=False,
                channel="chrome",
                viewport={"width": 1000, "height": 800},
                args=[
                    "--disable-blink-features=AutomationControlled",
                    "--disable-gpu",
                    "--disable-software-rasterizer", 
                    "--disable-dev-shm-usage",
                    "--no-sandbox",
                    "--disable-extensions",
                    "--disable-background-networking",
                ]
            )
            
            self.page = self.browser.pages[0]
            self.page.set_default_timeout(60000)
            
            return True
            
        except Exception as e:
            print(f"❌ Browser initialization failed: {e}")
            return False
    
    def test_connection(self):
        """Test browser and ChatGPT connection"""
        try:
            print("🌐 Testing Google connection...")
            self.page.goto("https://google.com")
            print("✅ Google accessible!")
            
            print("🤖 Navigating to ChatGPT...")
            self.page.goto(CHATGPT_URL)
            
            print("\n" + "="*60)
            print("  BROWSER READY FOR SETUP!")
            print("  Manual steps required:")
            print("  1. Complete login if needed")
            print("  2. Handle Cloudflare verification") 
            print("  3. Ensure chat interface is ready")
            print("  4. Browser will stay open during trading")
            print("="*60)
            
            return True
            
        except Exception as e:
            print(f"❌ Browser connection test failed: {e}")
            return False
    
    def send_prompt_and_get_response(self, prompt):
        """Send prompt dan ambil response dengan handling yang robust"""
        try:
            # Pastikan input box siap
            self.page.wait_for_selector("#prompt-textarea", state="visible")

            # Kirim prompt
            self.page.click("#prompt-textarea")
            self.page.fill("#prompt-textarea", prompt)
            time.sleep(0.5)
            self.page.keyboard.press("Enter")

            # Soft wait untuk response
            print("⏳ Waiting for GPT response...")
            try:
                self.page.wait_for_selector("button[data-testid='send-button']", timeout=60000)
                time.sleep(1)  # Buffer time for text rendering
            except:
                print("⚠️ Send button timeout, attempting to read available response...")

            # Extract response
            assistant_msgs = self.page.query_selector_all("div[data-message-author-role='assistant']")
            if assistant_msgs:
                last_msg = assistant_msgs[-1]
                raw_text = last_msg.inner_text().strip()
                
                print(f"[DEBUG] Raw GPT Response: {raw_text[:100]}...")
                
                # Multi-pattern JSON extraction
                json_patterns = [
                    (raw_text.find('{'), raw_text.rfind('}') + 1),
                    (raw_text.find('```json') + 7, raw_text.rfind('```')),
                    (raw_text.find('```\n{') + 4, raw_text.rfind('\n```')),
                    (raw_text.find('`{'), raw_text.rfind('}`') + 2),
                ]
                
                for i, (start, end) in enumerate(json_patterns):
                    if start != -1 and end > start:
                        try:
                            json_str = raw_text[start:end].strip()
                            json_str = json_str.replace('```json', '').replace('```', '').strip()
                            
                            parsed = json.loads(json_str)
                            
                            if validate_json_signal(parsed):
                                print(f"✅ JSON parsed successfully (pattern {i+1})")
                                return parsed
                            else:
                                print(f"⚠️ JSON structure invalid (pattern {i+1})")
                                
                        except json.JSONDecodeError as e:
                            print(f"⚠️ JSON decode error pattern {i+1}: {e}")
                            continue
                            
            print("❌ Failed to parse JSON from all patterns")
            return None
            
        except Exception as e:
            print(f"❌ Browser communication error: {e}")
            return None
    
    def close(self):
        """Clean up browser resources"""
        try:
            if self.browser:
                self.browser.close()
            if self.playwright:
                self.playwright.stop()
        except:
            pass

# Global browser session instance
gpt_browser = GPTBrowserSession()

# ================= AI BRAIN =================

def get_gpt_analysis(payload, is_first_run, last_status):
    """Simplified GPT analysis menggunakan persistent browser session"""
    
    # Compress payload untuk efficiency
    compressed_data = compress_json_payload(payload)
    
    if is_first_run:
        # PROMPT 1: Inisialisasi + Template (Optimized)
        prompt = (
            f"Market analysis task. Data: {compressed_data}\n\n"
            f"Output EXACT JSON format:\n{JSON_TEMPLATE_STR}\n"
            f"Rules: ONLY JSON response, no extra text."
        )
    else:
        # PROMPT 2: Update (Optimized)
        prompt = (
            f"Update: {last_status}\nData: {compressed_data}\n\n"
            f"JSON output only, same format as established."
        )
    
    return gpt_browser.send_prompt_and_get_response(prompt)

# ================= MAIN LOOP =================

def test_browser_connection():
    """Test browser setup dan koneksi ChatGPT"""
    print("🔍 Testing browser setup...")
    
    with sync_playwright() as p:
        try:
            browser = p.chromium.launch_persistent_context(
                user_data_dir=USER_DATA_DIR,
                headless=False,
                channel="chrome",
                viewport={"width": 1000, "height": 800},
                args=[
                    "--disable-blink-features=AutomationControlled",
                    "--disable-gpu",
                    "--disable-software-rasterizer", 
                    "--disable-dev-shm-usage",
                    "--no-sandbox",
                    "--disable-extensions",
                    "--disable-background-networking",
                ]
            )
            
            page = browser.pages[0]
            page.set_default_timeout(30000)
            
            print("✅ Browser launched successfully!")
            print("🌐 Testing Google connection...")
            
            page.goto("https://google.com")
            print("✅ Google accessible!")
            
            print("🤖 Navigating to ChatGPT...")
            page.goto(CHATGPT_URL)
            
            print("\n" + "="*60)
            print("  BROWSER SETUP COMPLETE!")
            print("  Please complete manual steps:")
            print("  1. Login to ChatGPT if required")
            print("  2. Complete any Cloudflare verification")
            print("  3. Ensure chat interface is ready")
            print("="*60)
            
            input("\n>>> Press ENTER when ChatGPT is ready to continue...")
            
            # Test prompt input
            try:
                page.wait_for_selector("#prompt-textarea", state="visible", timeout=10000)
                print("✅ ChatGPT interface ready!")
                browser.close()
                return True
            except:
                print("⚠️ ChatGPT interface not ready, but continuing...")
                browser.close()
                return True
                
        except Exception as e:
            print(f"❌ Browser setup failed: {e}")
            print("💡 Try these solutions:")
            print("   - Install Google Chrome")
            print("   - Check internet connection") 
            print("   - Remove 'channel=\"chrome\"' from code if needed")
            return False

def main():
    print(f"⚡ GPT-EA Starting | {SYMBOL} M15 | Magic: {MAGIC_NUMBER}")
    
    # STEP 1: Initialize Persistent Browser Session
    print("\n🔧 STEP 1: Browser Initialization")
    if not gpt_browser.initialize():
        print("❌ Browser initialization failed. Cannot continue.")
        return
        
    if not gpt_browser.test_connection():
        print("❌ Browser connection test failed. Cannot continue.")
        gpt_browser.close()
        return
    
    print("\n👤 Complete ChatGPT setup manually in the browser window...")
    input(">>> Press ENTER when ChatGPT is ready and you want to continue...")
    
    # STEP 2: Initialize MT5
    print("\n🔧 STEP 2: MT5 Connection")
    if not init_mt5(): 
        print("❌ MT5 initialization failed. Cannot continue.")
        gpt_browser.close()
        return
    
    print(f"\n🚀 All systems ready! Starting trading loop...")
    print(f"📊 Monitoring {SYMBOL} on {TIMEFRAME_VALUE}M timeframe")
    print("🌐 Browser will stay open throughout the session")
    
    last_candle_id = None
    is_first_run = True

    try:
        while True:
            now = datetime.now()
            
            # Trigger tiap close candle M15 (detik 0-30)
            if now.minute % 15 == 0 and 0 <= now.second < 30:
            current_id = f"{now.hour}:{now.minute}"
            if last_candle_id == current_id:
                time.sleep(1)
                continue
            
            print(f"\n⏰ NEW CANDLE: {current_id}")
            
            # Check MT5 connection stability
            if not check_mt5_connection():
                print("❌ MT5 connection failed, skipping this candle")
                last_candle_id = current_id
                time.sleep(60)
                continue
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

    except KeyboardInterrupt:
        print("\n🛑 Trading stopped by user")
    finally:
        print("🧹 Cleaning up resources...")
        gpt_browser.close()
        mt5.shutdown()
        print("✅ Cleanup complete")

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n🛑 Program interrupted")
        gpt_browser.close()
        mt5.shutdown()