# Bybit Trading Monitor v2

Multi-strategy real-time terminal UI for monitoring paper trading performance.
Supports CTA + DGT strategies with per-symbol metrics and health monitoring.

## Features

- 📊 Real-time P&L tracking (Portfolio & Per-Symbol)
- 📈 Per-symbol performance breakdown
- 🏥 Strategy health monitoring
- 🛡️ Risk event logging
- 📜 Trade history
- 📡 Signal logging
- ⚙️ Strategy configuration display
- 🎨 Beautiful Rich terminal UI

## Installation

```bash
cd bybit-trading-monitor
pip install -e .
```

Or install dependencies directly:

```bash
pip install rich pandas
```

## Usage

### Start the monitor

```bash
# Default log directory
python -m src.monitor

# Custom log directory
python -m src.monitor --log-dir /path/to/logs

# Custom refresh rate
python -m src.monitor --refresh-rate 2.0
```

### Using with paper trading

1. Start paper trading in the crypto-trader project:
   ```bash
   cd ../crypto-trader
   python run_paper_trading.py --symbols BTCUSDT ETHUSDT SOLUSDT
   ```

2. In another terminal, start the monitor:
   ```bash
   cd ../bybit-trading-monitor
   python -m src.monitor --log-dir ../crypto-trader/logs/paper_trading
   ```

## Dashboard Layout v2

```
╔══════════════════════════════════════════════════════════════════════════════╗
║                      📊 BYBIT TRADING MONITOR v2                               ║
║              Multi-Strategy Paper Trading Dashboard | CTA + DGT               ║
╚══════════════════════════════════════════════════════════════════════════════╝
┌─────────────────────┬────────────────────────────────┬─────────────────────────┐
│  💰 Portfolio       │      📜 Recent Trades          │  📈 Per-Symbol Perf     │
│                     │                                │                         │
│  Initial: $1000     │  Time   Sym  Side  Entry  P&L │  Symbol  W/L  Win%  P&L │
│  Portfolio: $1050   │  12:30  BTC   L   95000  +$50 │  BTC    3/1   75%  +$80 │
│  Realized: +$50     │  11:45  ETH   S    3200  +$30 │  ETH    2/1   67%  +$45 │
│  Return: +5.0%      │                                │  SOL    1/2   33%  -$20 │
├─────────────────────┼────────────────────────────────┼─────────────────────────┤
│  📊 Statistics      │      📡 Recent Signals         │  🏥 Strategy Health     │
│                     │                                │                         │
│  Total Trades: 15   │  Time    Sym   Signal  Price  │  🟢 Status: HEALTHY     │
│  Winning: 10        │  12:35   BTC    L     95200   │  Consec. Losses: 0      │
│  Losing: 5          │  12:30   ETH    -      3210   │  Recent Win Rate: 65%   │
│  Win Rate: 66.7%    │  12:25   SOL    S       145   │  Drawdown: 2.5%         │
├─────────────────────┤                                ├─────────────────────────┤
│  ⚙️ Strategy Config │                                │  🛡️ Risk Events        │
│                     │                                │                         │
│  Quant Team v2      │                                │  Time  Sym  Lvl  Action │
│  ─────────────────  │                                │  12:30 BTC  🟢   OK     │
│  BTC: SL=2.5 TP=5.0│                                │  12:25 ETH  🟡   OK     │
│  ETH: SL=3.0 TP=5.0│                                │  12:20 SOL  🔴   BLOCKED│
│  SOL: SL=4.5 TP=6.0│                                │                         │
└─────────────────────┴────────────────────────────────┴─────────────────────────┘
  📊 Bybit Trading Monitor v2 | Paper Trading Mode | CTA: *USDT | DGT: *USDC
```

## New Features in v2

### Per-Symbol Performance
Track individual performance for each trading pair:
- Win/Loss count
- Win rate percentage
- Total P&L per symbol

### Strategy Health Monitoring
Real-time health status with graduated levels:
- 🟢 HEALTHY - All metrics normal
- 🟡 CAUTION - Minor concerns
- 🟠 WARNING - Multiple concerns
- 🔴 CRITICAL - Immediate attention needed

Tracked metrics:
- Consecutive losses
- Recent win rate (last 10 trades)
- Unrealized stress
- Drawdown percentage
- Distance to global stop loss

### Risk Event Logging
Monitor risk model decisions:
- 🟢 GREEN - Normal risk
- 🟡 YELLOW - Elevated risk (monitoring)
- 🟠 ORANGE - High risk (caution)
- 🔴 RED - Signal blocked

### Strategy Configuration Display
Shows Quant Team v2 optimized parameters:
- Per-symbol SL/TP ATR multipliers
- ADX thresholds
- Validated Sharpe ratios from backtest

## Log Files

The monitor reads from these log files:
- `trades_*.csv` - Completed trades
- `signals_*.csv` - Trading signals
- `performance_*.csv` - Performance snapshots
- `health_*.csv` - Strategy health status
- `risk_events_*.csv` - Risk model events

## Requirements

- Python 3.9+
- rich>=13.7.0
- pandas>=2.0.0

## Changelog

### v2.0.0 (2026-01-11)
- Multi-strategy dashboard layout
- Per-symbol performance tracking
- Strategy health monitoring panel
- Risk event logging panel
- Strategy configuration display
- Support for CTA (*USDT) + DGT (*USDC) strategies

### v1.0.0 (2026-01-10)
- Initial release
- Basic P&L tracking
- Trade history
- Signal logging

## License

MIT
