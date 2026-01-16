# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

Bybit Trading Monitor v2 is a Rich-based terminal UI for monitoring paper trading performance. It displays real-time P&L, per-symbol metrics, strategy health, and risk events for CTA (trend-following) and DGT (grid trading) strategies.

## Commands

```bash
# Install in development mode
pip install -e .

# Run the monitor
python -m src.monitor --log-dir ../crypto-trader/logs/paper_trading

# With custom refresh rate
python -m src.monitor --refresh-rate 2.0

# Or via installed entry point
bybit-monitor --log-dir /path/to/logs

# Linting and formatting
black src/
mypy src/

# Run tests
pytest
```

## Architecture

### Single-Module Design

The entire application is in `src/monitor.py` (~1700 lines). Key components:

1. **Data Classes** (lines 42-150): `TradeRecord`, `PositionRecord`, `PerformanceSnapshot`, `HealthSnapshot`, `RiskEvent`, `SymbolPerformance`, `DGTStatus` - structured data from CSV logs

2. **TradingDataReader** (lines 152-534): Reads and parses CSV log files from crypto-trader:
   - `trades_*.csv`, `signals_*.csv`, `performance_*.csv`, `health_*.csv`, `risk_events_*.csv`
   - Uses filename timestamps (not mtime) to find latest files
   - Also parses `nohup_output.log` for real-time DGT grid status and CTA positions

3. **TradingMonitor** (lines 537-1663): Rich Live dashboard with two tabs:
   - **Trading tab**: Portfolio, metrics, system pulse, trades, signals, DGT grid status, health, risk events
   - **Config tab**: Shows paper trading configuration loaded from crypto-trader

### External Dependencies

The monitor integrates with a sibling `crypto-trader` project:
- Reads log files from `crypto-trader/logs/paper_trading/`
- Optionally imports `PaperTradingConfig` from `paper.future.paper_trading_engine`
- Optionally imports CTA configs from `config.cta_paper_trading_config_v2`
- Can use `utils.crypto_data_loader` and `utils.technical_analyzer` for ADX calculations

### Terminal UI

Uses Rich library for TUI:
- `Layout` for multi-panel dashboard
- `Panel` and `Table` for individual sections
- `Live` for real-time updates
- Keyboard navigation: 1=Trading, 2=Config, q=Quit
