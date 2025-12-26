# GPTrade - AI-Powered MetaTrader5 Trading Bot

An intelligent trading bot that combines MetaTrader5 with GPT analysis for automated gold (XAUUSD) trading using grid strategy.

## 🚀 Features

- **AI Market Analysis**: Uses ChatGPT for market structure analysis and trade signals
- **Grid Trading Strategy**: Implements multi-level grid orders for better risk distribution
- **Real-time Processing**: Analyzes market data every M15 candle close
- **Smart Risk Management**: Built-in TP/SL levels with confidence-based execution
- **Session Awareness**: Adapts to different trading sessions (Asia, London, NY, Overlap)

## 📋 Requirements

- Python 3.8+
- MetaTrader 5 terminal
- Active MT5 trading account
- Chrome/Chromium browser
- ChatGPT access

## 🔧 Installation

1. **Clone the repository**
   ```bash
   git clone <your-repo-url>
   cd gptrade
   ```

2. **Install dependencies**
   ```bash
   pip install MetaTrader5 pandas pytz playwright
   playwright install chromium
   ```

3. **Setup configuration**
   ```bash
   cp config.example.py config.py
   ```

4. **Edit config.py with your credentials**
   ```python
   # Fill in your actual MT5 credentials
   MT5_LOGIN = 12345678  # Your account number
   MT5_PASSWORD = "YourPassword"  # Your MT5 password
   MT5_SERVER = "YourBroker-Server"  # Your broker server
   ```

## ⚙️ Configuration

### Trading Settings
- `SYMBOL`: Trading instrument (default: XAUUSD)
- `TIMEFRAME_VALUE`: Timeframe in minutes (default: 15)
- `MAGIC_NUMBER`: Unique EA identifier (default: 234000)
- `LOT_PER_GRID`: Lot size per grid level (default: 0.01)
- `GRID_COUNT`: Number of grid levels (default: 3)

### MT5 Connection
- `MT5_LOGIN`: Your MT5 account number
- `MT5_PASSWORD`: Your MT5 password
- `MT5_SERVER`: Your broker's server name
- `MT5_PATH`: MT5 terminal path (optional)

## 🎯 Usage

1. **Setup ChatGPT**
   - Login to ChatGPT in Chrome
   - Keep the session active

2. **Run the bot**
   ```bash
   python gptrade.py
   ```

3. **Monitor the output**
   - Bot will analyze market every M15 candle close
   - Trades executed based on AI confidence levels
   - Connection status and account info displayed

## 📊 How It Works

1. **Data Collection**: Fetches OHLC data from MT5
2. **AI Analysis**: Sends data to ChatGPT for market structure analysis
3. **Signal Processing**: Validates JSON response and extracts trading signals
4. **Grid Execution**: Places multiple pending orders at calculated levels
5. **Risk Management**: Each order has predefined TP/SL levels

## 🔒 Security

- **config.py** is gitignored to protect credentials
- Never commit your actual credentials to version control
- Use **config.example.py** as template for public repos

## 📁 Project Structure

```
gptrade/
├── gptrade.py           # Main trading bot
├── config.py            # Your actual config (gitignored)
├── config.example.py    # Config template
├── .gitignore          # Git ignore rules
├── README.md           # This file
└── gptrade_user_data/  # Chrome user data (gitignored)
```

## ⚠️ Risk Warning

- **Use at your own risk**: This bot involves real money trading
- **Test thoroughly**: Always test on demo account first
- **Monitor actively**: Don't leave unattended for extended periods
- **Understand the code**: Make sure you understand what the bot does
- **Market risks**: Past performance doesn't guarantee future results

## 🛠️ Troubleshooting

### Common Issues

1. **MT5 Connection Failed**
   - Check credentials in config.py
   - Ensure MT5 is running and logged in
   - Verify server name is correct

2. **ChatGPT Access Issues**
   - Login to ChatGPT manually first
   - Check if Chrome user data directory exists
   - Ensure stable internet connection

3. **Symbol Not Found**
   - Verify XAUUSD is available in your account
   - Check symbol name spelling
   - Ensure symbol is visible in Market Watch

## 📞 Support

For issues and questions:
- Check the code comments for implementation details
- Verify all dependencies are installed correctly
- Test individual components (MT5 connection, ChatGPT access) separately

## 📄 License

This project is for educational purposes. Use responsibly and in accordance with your broker's terms of service.

---

**⚡ Happy Trading!** 🚀