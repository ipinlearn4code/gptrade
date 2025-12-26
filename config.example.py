# ================= GPTrade Configuration Example =================
# Copy this file to config.py and fill in your actual credentials
# This is a template file showing all required configurations

# Trading Configuration
SYMBOL = "XAUUSD"  # Trading symbol
TIMEFRAME_VALUE = 15  # Timeframe in minutes (15 = M15)
MAGIC_NUMBER = 234000  # Unique identifier for this EA
LOT_PER_GRID = 0.01  # Lot size per grid level
GRID_COUNT = 3  # Number of grid levels

# Browser & AI Configuration
USER_DATA_DIR = "./gptrade_user_data"  # Chrome user data directory
CHATGPT_URL = "https://chatgpt.com/"  # Your ChatGPT URL (change if using custom link)

# MT5 Connection Config - REPLACE WITH YOUR ACTUAL CREDENTIALS!
MT5_LOGIN = 0  # Your MT5 account number (e.g., 12345678)
MT5_PASSWORD = ""  # Your MT5 password (e.g., "YourPassword123")
MT5_SERVER = ""  # Your broker server (e.g., "MetaQuotes-Demo" or "ICMarkets-Live02")
MT5_PATH = ""  # Path to MT5 terminal (optional, leave empty for auto-detect)

# Trading Sessions (UTC Hours)
# You can adjust these based on your timezone and trading preferences
SESSION_MAP = {
    "asia": (0, 9),      # Asian session
    "london": (7, 16),   # London session
    "newyork": (13, 22), # New York session
    "overlap": (13, 16)  # London-New York overlap
}


# =================================================================
# SETUP INSTRUCTIONS:
# 1. Copy this file to config.py
# 2. Fill in your actual MT5 credentials (MT5_LOGIN, MT5_PASSWORD, MT5_SERVER)
# 3. Adjust trading parameters if needed (SYMBOL, LOT_PER_GRID, etc.)
# 4. Run the main script: python gptrade.py
# =================================================================