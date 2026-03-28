# Binance Futures Testnet Trading Bot

This is a simple Python CLI project I built to place orders on the Binance USDT-M Futures Testnet.  
The goal was to create a clean and reusable structure while handling real API calls, logging, and errors properly.

---

## Features

- Supports MARKET and LIMIT orders (BUY / SELL)
- Basic support for STOP_MARKET (extra)
- CLI-based input using argparse
- Input validation (symbol, quantity, etc.)
- Logging to file + console
- Handles API errors and network issues

---

## Project Structure

trading_bot/
├── bot/
│   ├── client.py        # Handles API calls + signing
│   ├── orders.py        # Order logic
│   ├── validators.py    # Input validation
│   └── logging_config.py
├── cli.py               # Entry point
├── logs/
├── README.md
└── requirements.txt

---

## Setup

### 1. Clone the repo

git clone <your-repo-link>  
cd trading_bot  

---

### 2. Create virtual environment

python -m venv .venv  
.venv\Scripts\activate   # Windows  

---

### 3. Install dependencies

pip install -r requirements.txt  

---

### 4. Add API keys

Create a `.env` file:

BINANCE_API_KEY=your_key  
BINANCE_API_SECRET=your_secret  

---

## How to Run

### MARKET order

python cli.py place --symbol BTCUSDT --side BUY --type MARKET --quantity 0.002  

---

### LIMIT order

python cli.py place --symbol BTCUSDT --side SELL --type LIMIT --quantity 0.002 --price 70000  

---

### Other commands

# account info  
python cli.py account  

# open orders  
python cli.py orders  

# cancel order  
python cli.py cancel --symbol BTCUSDT --order-id <id>  

---

## Notes

- Binance requires minimum order value (~100 USDT), so very small quantities will fail.
- LIMIT orders may stay in NEW state if price is not reached.
- This project uses testnet only, no real money involved.

---

## Logs

Logs are stored in:

logs/trading_bot.log  

Includes:
- API requests  
- responses  
- errors  

---

## Requirements

- Python 3.8+  
- requests  
- urllib3  
- python-dotenv  

---

## Final Thoughts

This project helped me understand:
- how API signing works (HMAC SHA256)
- handling real API errors (timestamp, notional, etc.)
- structuring a small backend-style project

Still room to improve:
- better precision handling  
- config-based settings  
- unit tests  