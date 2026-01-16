#!/usr/bin/env python3
"""
Bybit Trading Monitor v2 - Multi-Strategy Real-time Terminal UI.

A Rich-based terminal monitor for tracking multi-strategy paper trading performance.
Supports Trend + Grid strategies with per-symbol metrics and health monitoring.

Features:
- Real-time P&L tracking (Portfolio & Per-Symbol)
- Multi-strategy comparison (Trend vs Grid)
- Health score monitoring
- Risk event logging
- Position monitoring
- Trade history

Usage:
    python -m src.monitor --log-dir ../crypto-trader/logs/paper_trading
"""

import os
import sys
import time
import json
import argparse
import threading
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional, Any
from dataclasses import dataclass, field

import pandas as pd
from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.layout import Layout
from rich.live import Live
from rich.text import Text
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich import box


@dataclass
class TradeRecord:
    """Trade record data."""
    trade_id: str
    symbol: str
    side: str
    amount: float
    entry_price: float
    exit_price: float
    entry_time: datetime
    exit_time: datetime
    pnl: float
    fee: float
    net_pnl: float
    exit_reason: str
    strategy: str = "Trend"  # Trend or Grid


@dataclass
class PositionRecord:
    """Position record data."""
    symbol: str
    side: str
    size: float
    entry_price: float
    current_price: float
    unrealized_pnl: float
    entry_time: datetime


@dataclass
class PerformanceSnapshot:
    """Performance snapshot data."""
    timestamp: datetime
    initial_capital: float
    current_capital: float
    portfolio_value: float
    total_realized_pnl: float
    unrealized_pnl: float
    total_fees: float
    return_pct: float
    total_trades: int
    winning_trades: int
    losing_trades: int
    win_rate: float
    # Grid specific fields
    cta_unrealized_pnl: float = 0.0
    dgt_unrealized_pnl: float = 0.0
    dgt_inventory_value: float = 0.0


@dataclass
class HealthSnapshot:
    """Strategy health snapshot."""
    timestamp: datetime
    health_status: str  # HEALTHY, CAUTION, WARNING, CRITICAL
    consecutive_losses: int
    recent_win_rate: float
    unrealized_stress: float
    max_concentration: float
    profit_factor: float
    concerns: List[str]
    recommendation: str
    drawdown_pct: float
    drawdown_warning: str
    distance_to_stop: float


@dataclass
class RiskEvent:
    """Risk event record."""
    timestamp: datetime
    symbol: str
    risk_score: float
    risk_level: str  # GREEN, YELLOW, ORANGE, RED
    signal: int
    blocked: bool
    threshold: float


@dataclass
class SymbolPerformance:
    """Per-symbol performance metrics."""
    symbol: str
    total_trades: int = 0
    winning_trades: int = 0
    losing_trades: int = 0
    total_pnl: float = 0.0
    win_rate: float = 0.0
    last_signal: int = 0
    last_signal_time: Optional[datetime] = None


@dataclass
class GridStatus:
    """Grid strategy status for a symbol."""
    symbol: str
    adx: float = 0.0
    state: str = "UNKNOWN"
    can_trade: bool = False
    inventory: float = 0.0
    inventory_usdt: float = 0.0
    lower_bound: float = 0.0
    upper_bound: float = 0.0
    current_price: float = 0.0
    grid_position_pct: float = 0.0
    level: Optional[int] = None
    last_update: Optional[datetime] = None


class TradingDataReader:
    """Reader for trading log files."""

    def __init__(self, log_dir: str) -> None:
        """Initialize data reader."""
        self.log_dir = Path(log_dir)

    def get_latest_file(self, pattern: str) -> Optional[Path]:
        """Get the most recent file matching pattern.

        Uses filename timestamp (YYYYMMDD_HHMMSS) for comparison instead of
        file modification time, since multiple sessions may write to files
        at overlapping times.
        """
        files = list(self.log_dir.glob(pattern))
        if not files:
            return None

        def extract_timestamp(f: Path) -> str:
            """Extract timestamp from filename like 'prefix_YYYYMMDD_HHMMSS.csv'."""
            stem = f.stem  # e.g., 'performance_20260113_231201'
            parts = stem.split('_')
            if len(parts) >= 3:
                # Return date_time for sorting: '20260113_231201'
                return f"{parts[-2]}_{parts[-1]}"
            return ""

        return max(files, key=extract_timestamp)

    def read_trades(self, limit: int = 50) -> List[TradeRecord]:
        """Read trade records."""
        trades = []

        trades_file = self.get_latest_file("trades_*.csv")
        if not trades_file:
            return trades

        try:
            df = pd.read_csv(trades_file)
            df = df.tail(limit)

            for _, row in df.iterrows():
                try:
                    trades.append(TradeRecord(
                        trade_id=row.get('trade_id', ''),
                        symbol=row.get('symbol', ''),
                        side=row.get('side', ''),
                        amount=float(row.get('amount', 0)),
                        entry_price=float(row.get('entry_price', 0)),
                        exit_price=float(row.get('exit_price', 0)),
                        entry_time=pd.to_datetime(row.get('entry_time', '')),
                        exit_time=pd.to_datetime(row.get('exit_time', '')),
                        pnl=float(row.get('pnl', 0)),
                        fee=float(row.get('fee', 0)),
                        net_pnl=float(row.get('net_pnl', 0)),
                        exit_reason=row.get('exit_reason', ''),
                        strategy=row.get('strategy', 'Trend')
                    ))
                except Exception:
                    continue

        except Exception as e:
            pass

        return trades

    def read_performance(self) -> Optional[PerformanceSnapshot]:
        """Read latest performance snapshot."""
        perf_file = self.get_latest_file("performance_*.csv")
        if not perf_file:
            return None

        try:
            df = pd.read_csv(perf_file)
            if df.empty:
                return None

            row = df.iloc[-1]

            return PerformanceSnapshot(
                timestamp=pd.to_datetime(row.get('timestamp', '')),
                initial_capital=float(row.get('initial_capital', 1000)),
                current_capital=float(row.get('current_capital', 1000)),
                portfolio_value=float(row.get('portfolio_value', 1000)),
                total_realized_pnl=float(row.get('total_realized_pnl', 0)),
                unrealized_pnl=float(row.get('unrealized_pnl', 0)),
                total_fees=float(row.get('total_fees', 0)),
                return_pct=float(row.get('return_pct', 0)),
                total_trades=int(row.get('total_trades', 0)),
                winning_trades=int(row.get('winning_trades', 0)),
                losing_trades=int(row.get('losing_trades', 0)),
                win_rate=float(row.get('win_rate', 0)),
                # Grid specific fields
                cta_unrealized_pnl=float(row.get('cta_unrealized_pnl', 0)),
                dgt_unrealized_pnl=float(row.get('dgt_unrealized_pnl', 0)),
                dgt_inventory_value=float(row.get('dgt_inventory_value', 0))
            )

        except Exception:
            return None

    def read_signals(self, limit: int = 20) -> List[Dict]:
        """Read signal records.

        Handles inconsistent CSV formats by using on_bad_lines='skip'.
        Returns a mix of Trend and Grid signals to ensure both strategies are represented.
        """
        signals = []

        signal_file = self.get_latest_file("signals_*.csv")
        if not signal_file:
            return signals

        try:
            # Use on_bad_lines='skip' to handle inconsistent row lengths
            df = pd.read_csv(signal_file, on_bad_lines='skip')

            # Get last N signals from each strategy to ensure both are represented
            cta_df = df[df['strategy'].str.lower() == 'cta'].tail(limit)
            dgt_df = df[df['strategy'].str.lower() == 'dgt'].tail(limit)

            # Combine and sort by timestamp
            combined = pd.concat([cta_df, dgt_df])
            if 'timestamp' in combined.columns:
                combined = combined.sort_values('timestamp').tail(limit * 2)

            for _, row in combined.iterrows():
                signals.append({
                    'timestamp': row.get('timestamp', ''),
                    'symbol': row.get('symbol', ''),
                    'signal': row.get('signal', 0),
                    'price': row.get('price', 0),
                    'strategy': row.get('strategy', 'Trend'),
                    # Grid-specific fields
                    'grid_level': row.get('grid_level', ''),
                    'grid_break': row.get('grid_break', ''),
                    'amount': row.get('amount', ''),
                })

        except Exception:
            pass

        return signals

    def read_health(self) -> Optional[HealthSnapshot]:
        """Read latest health snapshot."""
        health_file = self.get_latest_file("health_*.csv")
        if not health_file:
            return None

        try:
            df = pd.read_csv(health_file)
            if df.empty:
                return None

            row = df.iloc[-1]

            # Parse concerns list
            concerns_str = row.get('concerns', '')
            concerns = concerns_str.split(',') if concerns_str and concerns_str != '[]' else []

            return HealthSnapshot(
                timestamp=pd.to_datetime(row.get('timestamp', '')),
                health_status=row.get('health_status', 'NO_DATA'),
                consecutive_losses=int(row.get('consecutive_losses', 0)),
                recent_win_rate=float(row.get('recent_win_rate', 0)),
                unrealized_stress=float(row.get('unrealized_stress', 0)),
                max_concentration=float(row.get('max_concentration', 0)),
                profit_factor=float(row.get('profit_factor', 0)),
                concerns=concerns,
                recommendation=row.get('recommendation', ''),
                drawdown_pct=float(row.get('drawdown_pct', 0)),
                drawdown_warning=row.get('drawdown_warning', 'NONE'),
                distance_to_stop=float(row.get('distance_to_stop', 100))
            )

        except Exception:
            return None

    def read_risk_events(self, limit: int = 10) -> List[RiskEvent]:
        """Read recent risk events."""
        events = []

        risk_file = self.get_latest_file("risk_events_*.csv")
        if not risk_file:
            return events

        try:
            df = pd.read_csv(risk_file)
            df = df.tail(limit)

            for _, row in df.iterrows():
                try:
                    events.append(RiskEvent(
                        timestamp=pd.to_datetime(row.get('timestamp', '')),
                        symbol=row.get('symbol', ''),
                        risk_score=float(row.get('risk_score', 0)),
                        risk_level=row.get('risk_level', 'GREEN'),
                        signal=int(row.get('signal', 0)),
                        blocked=bool(row.get('blocked', False)),
                        threshold=float(row.get('threshold', 0.5))
                    ))
                except Exception:
                    continue

        except Exception:
            pass

        return events

    def calculate_symbol_performance(self, trades: List[TradeRecord]) -> Dict[str, SymbolPerformance]:
        """Calculate per-symbol performance metrics."""
        symbol_perf: Dict[str, SymbolPerformance] = {}

        for trade in trades:
            symbol = trade.symbol
            if symbol not in symbol_perf:
                symbol_perf[symbol] = SymbolPerformance(symbol=symbol)

            perf = symbol_perf[symbol]
            perf.total_trades += 1
            perf.total_pnl += trade.net_pnl

            if trade.net_pnl >= 0:
                perf.winning_trades += 1
            else:
                perf.losing_trades += 1

        # Calculate win rates
        for symbol, perf in symbol_perf.items():
            if perf.total_trades > 0:
                perf.win_rate = (perf.winning_trades / perf.total_trades) * 100

        return symbol_perf

    def read_dgt_status_from_log(self) -> Dict[str, GridStatus]:
        """Parse Grid status from Paper Trading log file.

        Parses log entries like:
        BTCUSDT: 🟢stable | ADX=24.1 ⚡ TREND FORMING | ✅ TRADING
           Grid: [82973.73 - 103192.02] | Price: 92553.40 (47.4% in grid)
           Inventory: 0.001677 (155.20 USDT) | Level: 12
        """
        import re

        dgt_status: Dict[str, GridStatus] = {}

        # Try to find log file in common locations (prefer nohup_output.log first)
        log_paths = [
            self.log_dir / 'nohup_output.log',
            Path('/tmp/paper_trading_v3.log'),
        ]

        log_file = None
        for path in log_paths:
            if path.exists():
                log_file = path
                break

        if not log_file:
            return dgt_status

        try:
            # Read last 500 lines to find recent Grid status
            with open(log_file, 'r') as f:
                lines = f.readlines()[-500:]

            # Find the most recent Grid Status Summary block
            current_symbol = None
            status_block_start = -1

            for i, line in enumerate(lines):
                if '📐 Grid Status Summary:' in line:
                    status_block_start = i

            if status_block_start < 0:
                return dgt_status

            # Parse status block
            # Format: "   BTCUSDT: 🟢stable | ADX=17.2 📈 RISING | ✅ TRADING"
            symbol_pattern = re.compile(
                r'(BTCUSDT|ETHUSDT|SOLUSDT):\s*(.)(stable|active|stretched|broken)\s*\|\s*ADX=([\d.]+)\s*(.+?)\s*\|\s*(✅|⏸️|❄️)\s*(\w+)'
            )
            grid_pattern = re.compile(
                r'Grid:\s*\[([\d.]+)\s*-\s*([\d.]+)\]\s*\|\s*Price:\s*([\d.]+)\s*\(([\d.]+)%'
            )
            inventory_pattern = re.compile(
                r'Inventory:\s*([\d.]+)\s*\(([\d.]+)\s*USDT\)\s*\|\s*Level:\s*(\d+)'
            )

            for line in lines[status_block_start:]:
                # Match symbol line
                # Groups: 1=symbol, 2=emoji, 3=state, 4=adx, 5=adx_status, 6=trade_emoji, 7=trade_status
                symbol_match = symbol_pattern.search(line)
                if symbol_match:
                    current_symbol = symbol_match.group(1)
                    state = symbol_match.group(3).lower()  # stable, active, stretched, broken
                    adx = float(symbol_match.group(4))
                    can_trade = symbol_match.group(6) == '✅'

                    dgt_status[current_symbol] = GridStatus(
                        symbol=current_symbol,
                        adx=adx,
                        state=state,
                        can_trade=can_trade,
                        last_update=datetime.now()
                    )
                    continue

                # Match grid line (for current symbol)
                if current_symbol and current_symbol in dgt_status:
                    grid_match = grid_pattern.search(line)
                    if grid_match:
                        dgt_status[current_symbol].lower_bound = float(grid_match.group(1))
                        dgt_status[current_symbol].upper_bound = float(grid_match.group(2))
                        dgt_status[current_symbol].current_price = float(grid_match.group(3))
                        dgt_status[current_symbol].grid_position_pct = float(grid_match.group(4))
                        continue

                    # Match inventory line
                    inv_match = inventory_pattern.search(line)
                    if inv_match:
                        dgt_status[current_symbol].inventory = float(inv_match.group(1))
                        dgt_status[current_symbol].inventory_usdt = float(inv_match.group(2))
                        dgt_status[current_symbol].level = int(inv_match.group(3))

                # Stop parsing if we reach next log section
                if 'Trend Signals:' in line or 'Trend Status' in line:
                    break

        except Exception as e:
            pass

        return dgt_status

    def read_cta_positions_from_log(self) -> Dict[str, PositionRecord]:
        """Parse Trend positions from Paper Trading log file.

        Parses log entries like:
        📊 Trend Position: ETHUSDT | LONG | Size: 0.0081 | Entry: 3316.83 | Current: 3320.50 | P&L: +3.50
        """
        import re

        cta_positions: Dict[str, PositionRecord] = {}

        log_file = self.log_dir / 'nohup_output.log'
        if not log_file.exists():
            return cta_positions

        try:
            with open(log_file, 'r') as f:
                lines = f.readlines()[-500:]

            # Pattern for Trend Position log line
            cta_pattern = re.compile(
                r'Trend Position:\s*(\w+USDT)\s*\|\s*(LONG|SHORT)\s*\|\s*Size:\s*([\d.]+)\s*\|\s*'
                r'Entry:\s*([\d.]+)\s*\|\s*Current:\s*([\d.]+)\s*\|\s*P&L:\s*([+-]?[\d.]+)'
            )

            for line in lines:
                match = cta_pattern.search(line)
                if match:
                    symbol = match.group(1)
                    side = match.group(2).lower()
                    size = float(match.group(3))
                    entry_price = float(match.group(4))
                    current_price = float(match.group(5))
                    unrealized_pnl = float(match.group(6))

                    cta_positions[symbol] = PositionRecord(
                        symbol=symbol,
                        side=side,
                        size=size,
                        entry_price=entry_price,
                        current_price=current_price,
                        unrealized_pnl=unrealized_pnl,
                        entry_time=datetime.now()  # Placeholder
                    )

        except Exception:
            pass

        return cta_positions


class TradingMonitor:
    """Real-time trading monitor with Rich UI - Multi-Strategy Version."""

    # Tab definitions
    TABS = ['Trading', 'Config']

    def __init__(
        self,
        log_dir: str,
        refresh_rate: float = 1.0
    ) -> None:
        """Initialize monitor."""
        self.reader = TradingDataReader(log_dir)
        self.refresh_rate = refresh_rate
        self.console = Console()
        self.is_running = False

        # Tab state
        self.current_tab = 0  # 0=Trading, 1=Config

        # Data
        self.performance: Optional[PerformanceSnapshot] = None
        self.trades: List[TradeRecord] = []
        self.signals: List[Dict] = []
        self.health: Optional[HealthSnapshot] = None
        self.risk_events: List[RiskEvent] = []
        self.symbol_performance: Dict[str, SymbolPerformance] = {}
        self.dgt_status: Dict[str, GridStatus] = {}
        self.cta_positions: Dict[str, PositionRecord] = {}  # Trend open positions

        # Config data (loaded once)
        self.paper_trading_config: Dict[str, Any] = {}
        self.cta_asset_configs: Dict[str, Dict] = {}

        # ADX data loader (optional - for real-time ADX)
        self.crypto_trader_path = self._find_crypto_trader_path()

        # Load configuration
        self._load_config()

    def _load_config(self) -> None:
        """Load Paper Trading configuration from crypto-trader."""
        if not self.crypto_trader_path:
            return

        try:
            import sys
            if self.crypto_trader_path not in sys.path:
                sys.path.insert(0, self.crypto_trader_path)

            # Load Paper Trading Engine config
            from paper.future.paper_trading_engine import PaperTradingConfig
            # Get default config values
            default_config = PaperTradingConfig(symbols=['BTCUSDT', 'ETHUSDT', 'SOLUSDT'])
            self.paper_trading_config = {
                'symbols': default_config.symbols,
                'initial_capital': default_config.initial_capital,
                'leverage': default_config.leverage,
                'enable_cta': default_config.enable_cta,
                'enable_dgt': default_config.enable_dgt,
                'cta_capital_ratio': default_config.cta_capital_ratio,
                'dgt_capital_ratio': default_config.dgt_capital_ratio,
                'htf_timeframe': default_config.htf_timeframe,
                'mtf_timeframe': default_config.mtf_timeframe,
                'stf_timeframe': default_config.stf_timeframe,
                'cta_sl_atr': default_config.cta_sl_atr,
                'cta_tp_atr': default_config.cta_tp_atr,
                'dgt_grid_size': default_config.dgt_grid_size,
                'dgt_grid_numbers_half': default_config.dgt_grid_numbers_half,
                'dgt_adx_threshold': default_config.dgt_adx_threshold,
                'risk_block_threshold': default_config.risk_block_threshold,
                'global_stop_loss_pct': default_config.global_stop_loss_pct,
                'slippage_rate': default_config.slippage_rate,
                'taker_fee': default_config.taker_fee,
                'maker_fee': default_config.maker_fee,
                'signal_cooldown_seconds': default_config.signal_cooldown_seconds,
            }

            # Load Trend asset-specific configs
            try:
                from config.cta_paper_trading_config_v2 import ASSET_CONFIG, DEFAULT_CONFIG
                self.cta_asset_configs = {
                    'default': DEFAULT_CONFIG,
                    'assets': ASSET_CONFIG,
                }
            except ImportError:
                pass

        except Exception as e:
            # Silently fail - config display will show "Not loaded"
            pass

    def _find_crypto_trader_path(self) -> Optional[str]:
        """Find the crypto-trader project path for ADX calculation."""
        possible_paths = [
            Path(__file__).parent.parent.parent / "crypto-trader",
            Path.home() / "Documents/quant/crypto-trader",
            Path("../crypto-trader"),
        ]
        for p in possible_paths:
            if p.exists() and (p / "utils").exists():
                return str(p)
        return None

    def _calculate_adx_for_symbol(self, symbol: str) -> Optional[GridStatus]:
        """Calculate current ADX for a symbol using crypto-trader utilities."""
        if not self.crypto_trader_path:
            return None

        try:
            import sys
            if self.crypto_trader_path not in sys.path:
                sys.path.insert(0, self.crypto_trader_path)

            from utils.crypto_data_loader import CryptoDataLoader
            from utils.technical_analyzer import TechnicalAnalyzer

            loader = CryptoDataLoader(base_data_dir=str(Path(self.crypto_trader_path) / 'data'))

            from datetime import timedelta
            end_date = datetime.now()
            start_date = end_date - timedelta(days=3)

            data = loader.load_data(
                crypto=symbol,
                timeframes=['15m'],
                start_date=start_date.strftime('%Y-%m-%d'),
                end_date=end_date.strftime('%Y-%m-%d')
            )

            df = data.get('15m')
            if df is None or len(df) < 14:
                return None

            analyzer = TechnicalAnalyzer(df)
            analyzer.add_dmi(14)

            adx_col = 'ADX_14'
            if adx_col not in analyzer.df.columns:
                return None

            adx = float(analyzer.df[adx_col].iloc[-1])
            current_price = float(df['close'].iloc[-1])

            # Determine state based on ADX
            if adx >= 25:
                state = "GRID_BROKEN"
                can_trade = False
            elif adx >= 20:
                state = "GRID_STRETCHED"
                can_trade = True
            elif adx >= 15:
                state = "GRID_ACTIVE"
                can_trade = True
            else:
                state = "GRID_STABLE"
                can_trade = True

            return GridStatus(
                symbol=symbol,
                adx=adx,
                state=state,
                can_trade=can_trade,
                current_price=current_price
            )

        except Exception as e:
            return None

    def create_header_panel(self) -> Panel:
        """Create header panel with tab navigation."""
        text = Text()
        text.append("📊 BYBIT TRADING MONITOR v2", style="bold cyan")

        # Tab navigation
        text.append("  │  ", style="dim")
        for i, tab_name in enumerate(self.TABS):
            if i == self.current_tab:
                text.append(f"[{i+1}] {tab_name}", style="bold white on blue")
            else:
                text.append(f"[{i+1}] {tab_name}", style="dim")
            if i < len(self.TABS) - 1:
                text.append("  ", style="dim")

        text.append("\n", style="")
        text.append("Multi-Strategy Paper Trading Dashboard | ", style="dim")
        text.append("Trend + Grid", style="bold yellow")
        text.append(f"\nLast Update: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}", style="dim")

        return Panel(
            text,
            box=box.DOUBLE,
            border_style="cyan",
            title="[bold white]Strategy v2[/bold white]",
            subtitle="[dim]Press 1-2 to switch tabs, q to quit[/dim]"
        )

    def create_performance_panel(self) -> Panel:
        """Create performance metrics panel with portfolio breakdown."""
        if not self.performance:
            return Panel(
                "[yellow]Loading performance data...[/yellow]",
                title="[bold]Performance[/bold]",
                border_style="yellow"
            )

        perf = self.performance

        # Color based on P&L
        return_color = "green" if perf.return_pct >= 0 else "red"
        dgt_pnl_color = "green" if perf.dgt_unrealized_pnl >= 0 else "red"

        text = Text()

        # Portfolio Summary
        text.append("Portfolio Value\n", style="bold")
        text.append(f"  ${perf.portfolio_value:,.2f}", style=f"bold {return_color}")
        text.append(f" ({perf.return_pct:+.2f}%)\n", style=return_color)

        # Asset Breakdown
        text.append("\n📊 Asset Breakdown\n", style="bold cyan")
        text.append(f"  Cash:     ", style="dim")
        text.append(f"${perf.current_capital:,.2f}\n", style="white")
        text.append(f"  Grid Inv:  ", style="dim")
        text.append(f"${perf.dgt_inventory_value:,.2f}", style="yellow")
        text.append(f" ({perf.dgt_unrealized_pnl:+.2f})\n", style=dgt_pnl_color)

        # P&L Summary
        text.append("\n📈 P&L\n", style="bold cyan")
        realized_color = "green" if perf.total_realized_pnl >= 0 else "red"
        text.append(f"  Realized: ", style="dim")
        text.append(f"${perf.total_realized_pnl:+,.2f}\n", style=realized_color)
        text.append(f"  Fees:     ", style="dim")
        text.append(f"${perf.total_fees:,.2f}\n", style="dim")

        return Panel(
            text,
            title="[bold]💰 Portfolio[/bold]",
            border_style="green" if perf.return_pct >= 0 else "red"
        )

    def create_symbol_performance_panel(self) -> Panel:
        """Create per-symbol performance panel."""
        if not self.symbol_performance:
            return Panel(
                "[yellow]No symbol data...[/yellow]",
                title="[bold]Per-Symbol[/bold]",
                border_style="yellow"
            )

        table = Table(box=box.SIMPLE, padding=(0, 1))
        table.add_column("Symbol", style="bold")
        table.add_column("Trades", justify="center")
        table.add_column("W/L", justify="center")
        table.add_column("Win%", justify="right")
        table.add_column("P&L", justify="right")

        # Sort by P&L
        sorted_symbols = sorted(
            self.symbol_performance.values(),
            key=lambda x: x.total_pnl,
            reverse=True
        )

        for perf in sorted_symbols:
            pnl_color = "green" if perf.total_pnl >= 0 else "red"
            wr_color = "green" if perf.win_rate >= 50 else "red"

            table.add_row(
                perf.symbol.replace("USDT", ""),
                str(perf.total_trades),
                f"[green]{perf.winning_trades}[/green]/[red]{perf.losing_trades}[/red]",
                f"[{wr_color}]{perf.win_rate:.0f}%[/{wr_color}]",
                f"[{pnl_color}]${perf.total_pnl:+,.2f}[/{pnl_color}]"
            )

        return Panel(
            table,
            title="[bold]📈 Per-Symbol Performance[/bold]",
            border_style="blue"
        )

    def create_health_panel(self) -> Panel:
        """Create health status panel."""
        if not self.health:
            return Panel(
                "[yellow]Loading health data...[/yellow]",
                title="[bold]Health[/bold]",
                border_style="yellow"
            )

        health = self.health

        # Status emoji and color
        status_styles = {
            'HEALTHY': ('🟢', 'green'),
            'CAUTION': ('🟡', 'yellow'),
            'WARNING': ('🟠', 'orange1'),
            'CRITICAL': ('🔴', 'red'),
            'NO_DATA': ('⚪', 'dim')
        }

        emoji, color = status_styles.get(health.health_status, ('⚪', 'dim'))

        text = Text()
        text.append(f"{emoji} Status: ", style="bold")
        text.append(f"{health.health_status}\n", style=f"bold {color}")

        text.append(f"Consec. Losses: ", style="dim")
        text.append(f"{health.consecutive_losses}\n",
                    style="red" if health.consecutive_losses >= 3 else "white")

        text.append(f"Recent Win Rate: ", style="dim")
        wr_color = "green" if health.recent_win_rate >= 50 else "red"
        text.append(f"{health.recent_win_rate:.1f}%\n", style=wr_color)

        text.append(f"Drawdown: ", style="dim")
        dd_color = "green" if health.drawdown_pct < 10 else "yellow" if health.drawdown_pct < 15 else "red"
        text.append(f"{health.drawdown_pct:.1f}%\n", style=dd_color)

        text.append(f"Distance to Stop: ", style="dim")
        text.append(f"{health.distance_to_stop:.1f}%", style="dim")

        # Add concerns if any
        if health.concerns and health.concerns[0]:
            text.append("\n\n⚠️ Concerns:\n", style="bold yellow")
            for concern in health.concerns[:3]:
                text.append(f"  • {concern}\n", style="yellow")

        return Panel(
            text,
            title="[bold]🏥 Strategy Health[/bold]",
            border_style=color
        )

    def create_risk_events_panel(self) -> Panel:
        """Create risk events panel."""
        if not self.risk_events:
            return Panel(
                "[green]No risk events[/green]",
                title="[bold]Risk Events[/bold]",
                border_style="green"
            )

        table = Table(box=box.SIMPLE, padding=(0, 1))
        table.add_column("Time", style="dim")
        table.add_column("Symbol")
        table.add_column("Level", justify="center")
        table.add_column("Score", justify="right")
        table.add_column("Action")

        level_styles = {
            'GREEN': ('🟢', 'green'),
            'YELLOW': ('🟡', 'yellow'),
            'ORANGE': ('🟠', 'orange1'),
            'RED': ('🔴', 'red')
        }

        for event in reversed(self.risk_events[-5:]):
            emoji, color = level_styles.get(event.risk_level, ('⚪', 'dim'))

            timestamp = event.timestamp.strftime("%H:%M") if event.timestamp else ""
            action = "[red]BLOCKED[/red]" if event.blocked else "[green]OK[/green]"

            table.add_row(
                timestamp,
                event.symbol.replace("USDT", ""),
                f"[{color}]{emoji}[/{color}]",
                f"{event.risk_score:.2f}",
                action
            )

        return Panel(
            table,
            title="[bold]🛡️ Risk Events[/bold]",
            border_style="yellow"
        )

    def create_statistics_panel(self) -> Panel:
        """Create trading statistics panel."""
        if not self.performance:
            return Panel(
                "[yellow]Loading statistics...[/yellow]",
                title="[bold]Statistics[/bold]",
                border_style="yellow"
            )

        perf = self.performance

        table = Table(show_header=False, box=None, padding=(0, 1))
        table.add_column("Metric", style="bold")
        table.add_column("Value", justify="right")

        table.add_row("Total Trades", str(perf.total_trades))
        table.add_row("Winning", f"[green]{perf.winning_trades}[/green]")
        table.add_row("Losing", f"[red]{perf.losing_trades}[/red]")
        table.add_row(
            "Win Rate",
            f"[{'green' if perf.win_rate >= 50 else 'red'}]{perf.win_rate:.1f}%[/]"
        )

        return Panel(
            table,
            title="[bold]📊 Statistics[/bold]",
            border_style="blue"
        )

    def create_system_pulse_panel(self) -> Panel:
        """Create system pulse panel showing execution verification.

        This panel answers: "Is the strategy actually running?"
        """
        table = Table(show_header=False, box=None, padding=(0, 0))
        table.add_column("M", style="dim", width=8)
        table.add_column("V")

        # 1. Data Freshness
        if self.signals:
            last_signal_time = self.signals[-1].get('timestamp', '')
            if last_signal_time:
                try:
                    last_dt = pd.to_datetime(last_signal_time)
                    age_seconds = (datetime.now() - last_dt).total_seconds()
                    if age_seconds < 120:
                        freshness_color = "green"
                        freshness_text = f"{int(age_seconds)}s"
                    elif age_seconds < 300:
                        freshness_color = "yellow"
                        freshness_text = f"{int(age_seconds/60)}m"
                    else:
                        freshness_color = "red"
                        freshness_text = f"{int(age_seconds/60)}m ⚠️"
                    table.add_row("Last Sig", f"[{freshness_color}]{freshness_text}[/]")
                except:
                    table.add_row("Last Sig", "[yellow]?[/]")
        else:
            table.add_row("Last Sig", "[red]None[/]")

        # 2. Strategy Status
        cta_signals = [s for s in self.signals if s.get('strategy', '').lower() == 'cta']
        dgt_signals = [s for s in self.signals if s.get('strategy', '').lower() == 'dgt']

        cta_running = len(cta_signals) > 0
        dgt_running = len(dgt_signals) > 0

        cta_status = "🟢" if cta_running else "🔴"
        dgt_status = "🟢" if dgt_running else "🔴"
        table.add_row("Status", f"{cta_status}Trend {dgt_status}Grid")

        # 3. Trend Position - show actual open positions from log
        if self.cta_positions:
            for symbol, pos in self.cta_positions.items():
                side_emoji = "🟢" if pos.side == "long" else "🔴"
                pnl_color = "green" if pos.unrealized_pnl >= 0 else "red"
                short_symbol = symbol[:3]  # BTC, ETH, SOL
                table.add_row(
                    f"Trend {short_symbol}",
                    f"{side_emoji}{pos.side.upper()[:1]} [{pnl_color}]${pos.unrealized_pnl:+.1f}[/]"
                )
        else:
            table.add_row("Trend", "[dim]FLAT[/]")

        # 4. Grid Activity
        dgt_active = sum(1 for s in dgt_signals if int(s.get('signal', 0)) in [1, -1])
        if dgt_active > 0:
            table.add_row("Grid", f"[green]{dgt_active} trade[/]")
        else:
            table.add_row("Grid", "[cyan]HOLD[/]")

        return Panel(
            table,
            title="[bold]💓 Pulse[/bold]",
            border_style="magenta"
        )

    def create_performance_metrics_panel(self) -> Panel:
        """Create advanced performance metrics panel.

        Shows professional quant metrics for strategy evaluation.
        """
        if not self.performance:
            return Panel(
                "[yellow]Loading...[/yellow]",
                title="[bold]Metrics[/bold]",
                border_style="yellow"
            )

        perf = self.performance

        # Use table for compact display
        table = Table(show_header=False, box=None, padding=(0, 0))
        table.add_column("M", style="dim", width=8)
        table.add_column("V", justify="right")

        # 1. Return
        return_color = "green" if perf.return_pct >= 0 else "red"
        table.add_row("Return", f"[bold {return_color}]{perf.return_pct:+.2f}%[/]")

        # 2. Drawdown
        if self.health:
            dd_pct = abs(self.health.drawdown_pct)
            dd_color = "green" if dd_pct < 5 else ("yellow" if dd_pct < 10 else "red")
            table.add_row("Max DD", f"[{dd_color}]-{dd_pct:.2f}%[/]")
            table.add_row("To Stop", f"{self.health.distance_to_stop:.0f}%")

        # 3. Strategy P&L
        cta_pnl = perf.cta_unrealized_pnl
        dgt_pnl = perf.dgt_unrealized_pnl
        cta_color = "green" if cta_pnl >= 0 else "red"
        dgt_color = "green" if dgt_pnl >= 0 else "red"
        table.add_row("Trend", f"[{cta_color}]${cta_pnl:+.0f}[/]")
        table.add_row("Grid", f"[{dgt_color}]${dgt_pnl:+.0f}[/]")

        return Panel(
            table,
            title="[bold]📈 Metrics[/bold]",
            border_style="cyan"
        )

    def create_trades_panel(self) -> Panel:
        """Create recent trades panel with Trend/Grid distinction."""
        if not self.trades:
            return Panel(
                "[yellow]No trades yet...[/yellow]",
                title="[bold]Recent Trades[/bold]",
                border_style="yellow"
            )

        table = Table(box=box.SIMPLE, padding=(0, 1))
        table.add_column("Time", style="dim")
        table.add_column("Type", justify="center")
        table.add_column("Symbol")
        table.add_column("Side")
        table.add_column("P&L", justify="right")
        table.add_column("Reason")

        for trade in reversed(self.trades[-8:]):
            pnl_color = "green" if trade.net_pnl >= 0 else "red"
            side_color = "green" if trade.side == "buy" else "red"

            # Determine strategy type from symbol
            is_dgt = "_dgt" in trade.symbol.lower()
            strategy_badge = "[yellow]Grid[/yellow]" if is_dgt else "[cyan]Trend[/cyan]"

            # Clean symbol name
            clean_symbol = trade.symbol.replace("USDT", "").replace("_dgt", "").replace("_Grid", "")

            table.add_row(
                trade.exit_time.strftime("%m-%d %H:%M") if trade.exit_time else "",
                strategy_badge,
                clean_symbol,
                f"[{side_color}]{trade.side.upper()[:1]}[/{side_color}]",
                f"[{pnl_color}]${trade.net_pnl:+,.2f}[/{pnl_color}]",
                trade.exit_reason[:8]
            )

        return Panel(
            table,
            title="[bold]📜 Recent Trades[/bold]",
            border_style="magenta"
        )

    def create_signals_panel(self) -> Panel:
        """Create recent signals panel with Trend/Grid distinction."""
        if not self.signals:
            return Panel(
                "[yellow]No signals yet...[/yellow]",
                title="[bold]Recent Signals[/bold]",
                border_style="yellow"
            )

        table = Table(box=box.SIMPLE, padding=(0, 1))
        table.add_column("Time", style="dim")
        table.add_column("Type", justify="center")
        table.add_column("Symbol")
        table.add_column("Signal", justify="center")
        table.add_column("Price", justify="right")

        for signal in reversed(self.signals[-10:]):
            sig_value = int(signal.get('signal', 0))
            strategy = signal.get('strategy', 'cta').lower()

            # Determine signal display based on strategy
            if strategy == 'dgt':
                strategy_badge = "[yellow]Grid[/yellow]"
                if sig_value == 1:
                    sig_text = "[green bold]BUY[/green bold]"
                elif sig_value == -1:
                    sig_text = "[red bold]SELL[/red bold]"
                elif sig_value == 99:
                    sig_text = "[dim]HOLD[/dim]"
                else:
                    sig_text = "[dim]-[/dim]"
            else:
                strategy_badge = "[cyan]Trend[/cyan]"
                if sig_value == 1:
                    sig_text = "[green bold]LONG[/green bold]"
                elif sig_value == -1:
                    sig_text = "[red bold]SHORT[/red bold]"
                elif sig_value == 0:
                    sig_text = "[dim]FLAT[/dim]"
                else:
                    sig_text = "[dim]-[/dim]"

            timestamp = signal.get('timestamp', '')
            if timestamp:
                try:
                    dt = pd.to_datetime(timestamp)
                    timestamp = dt.strftime("%H:%M:%S")
                except:
                    pass

            table.add_row(
                timestamp,
                strategy_badge,
                signal.get('symbol', '').replace("USDT", ""),
                sig_text,
                f"${float(signal.get('price', 0)):,.0f}"
            )

        return Panel(
            table,
            title="[bold]📡 Recent Signals[/bold]",
            border_style="cyan"
        )

    def create_dgt_adx_panel(self) -> Panel:
        """Create Grid status panel showing detailed grid trading info."""
        if not self.dgt_status:
            return Panel(
                "[yellow]Loading Grid data...[/yellow]",
                title="[bold]📐 Grid Grid Status[/bold]",
                border_style="yellow"
            )

        state_styles = {
            'stable': ('🟢', 'green'),
            'active': ('🟡', 'yellow'),
            'stretched': ('🟠', 'orange1'),
            'broken': ('🔴', 'red'),
            'GRID_STABLE': ('🟢', 'green'),
            'GRID_ACTIVE': ('🟡', 'yellow'),
            'GRID_STRETCHED': ('🟠', 'orange1'),
            'GRID_BROKEN': ('🔴', 'red'),
            'UNKNOWN': ('⚪', 'dim')
        }

        text = Text()

        for symbol, status in self.dgt_status.items():
            emoji, color = state_styles.get(status.state, ('⚪', 'dim'))
            short_symbol = symbol.replace("USDT", "")

            # ADX color based on value
            if status.adx >= 25:
                adx_color = "red"
            elif status.adx >= 20:
                adx_color = "orange1"
            elif status.adx >= 15:
                adx_color = "yellow"
            else:
                adx_color = "green"

            trade_text = "✅" if status.can_trade else "⏸️"

            # Symbol line: BTC 🟢stable | ADX=24.1 | ✅
            text.append(f"{short_symbol} ", style="bold")
            text.append(f"{emoji}{status.state} ", style=color)
            text.append("| ADX=", style="dim")
            text.append(f"{status.adx:.1f} ", style=adx_color)
            text.append(f"| {trade_text}\n")

            # Grid bounds if available
            if status.lower_bound > 0:
                text.append(f"  Grid: ", style="dim")
                text.append(f"[{status.lower_bound:,.0f} - {status.upper_bound:,.0f}]", style="cyan")

                # Price position in grid
                if status.grid_position_pct > 0:
                    pos_color = "green" if 30 <= status.grid_position_pct <= 70 else "yellow"
                    text.append(f" ({status.grid_position_pct:.0f}%)", style=pos_color)
                text.append("\n")

            # Inventory line
            if status.inventory > 0 or status.inventory_usdt > 0:
                text.append(f"  Inv: ", style="dim")
                text.append(f"{status.inventory:.4f} ", style="white")
                text.append(f"(${status.inventory_usdt:.0f}) ", style="cyan")
                if status.level is not None:
                    text.append(f"Lv{status.level}", style="yellow")
                text.append("\n")

            text.append("\n")

        return Panel(
            text,
            title="[bold]📐 Grid Grid Status[/bold]",
            border_style="magenta"
        )

    def create_strategy_config_panel(self) -> Panel:
        """Create strategy configuration panel showing Strategy v2 params."""
        text = Text()
        text.append("Strategy v2 Configuration\n", style="bold cyan")
        text.append("━" * 30 + "\n", style="dim")

        # Per-symbol config (from paper_trading_engine.py)
        configs = [
            ("BTC", "SL=2.5 TP=5.0 ADX=18", "5.72"),
            ("ETH", "SL=3.0 TP=5.0 ADX=20", "2.08"),
            ("SOL", "SL=4.5 TP=6.0 ADX=22", "1.85"),
        ]

        for symbol, params, sharpe in configs:
            text.append(f"{symbol}: ", style="bold")
            text.append(f"{params} ", style="dim")
            text.append(f"(Sharpe {sharpe})\n", style="green")

        text.append("\nTimeframes: ", style="dim")
        text.append("1d/4h/15m", style="yellow")

        return Panel(
            text,
            title="[bold]⚙️ Strategy Config[/bold]",
            border_style="dim"
        )

    # ==================== CONFIG TAB PANELS ====================

    def create_config_general_panel(self) -> Panel:
        """Create panel showing general Paper Trading configuration."""
        config = self.paper_trading_config

        table = Table(box=box.SIMPLE, padding=(0, 1), show_header=False)
        table.add_column("Parameter", style="dim")
        table.add_column("Value", style="bold")

        if config:
            table.add_row("Initial Capital", f"${config.get('initial_capital', 0):,.0f}")
            table.add_row("Leverage", f"{config.get('leverage', 0)}x")
            table.add_row("Trend Enabled", "✅" if config.get('enable_cta') else "❌")
            table.add_row("Grid Enabled", "✅" if config.get('enable_dgt') else "❌")
            table.add_row("Trend Capital", f"{config.get('cta_capital_ratio', 0)*100:.0f}%")
            table.add_row("Grid Capital", f"{config.get('dgt_capital_ratio', 0)*100:.0f}%")
            table.add_row("Global Stop Loss", f"{config.get('global_stop_loss_pct', 0):.0f}%")
        else:
            table.add_row("Status", "[yellow]Config not loaded[/yellow]")

        return Panel(
            table,
            title="[bold]💰 General Settings[/bold]",
            border_style="cyan"
        )

    def create_config_timeframe_panel(self) -> Panel:
        """Create panel showing timeframe configuration."""
        config = self.paper_trading_config

        table = Table(box=box.SIMPLE, padding=(0, 1), show_header=False)
        table.add_column("Timeframe", style="dim")
        table.add_column("Value", style="bold yellow")

        if config:
            table.add_row("HTF (Higher)", config.get('htf_timeframe', 'N/A'))
            table.add_row("MTF (Medium)", config.get('mtf_timeframe', 'N/A'))
            table.add_row("STF (Short)", config.get('stf_timeframe', 'N/A'))
        else:
            table.add_row("Status", "[yellow]Config not loaded[/yellow]")

        return Panel(
            table,
            title="[bold]⏱️ Timeframes[/bold]",
            border_style="yellow"
        )

    def create_config_cta_panel(self) -> Panel:
        """Create panel showing Trend strategy parameters."""
        config = self.paper_trading_config
        asset_configs = self.cta_asset_configs.get('assets', {})

        table = Table(box=box.SIMPLE, padding=(0, 1))
        table.add_column("Asset", style="bold")
        table.add_column("SL ATR", justify="right")
        table.add_column("TP ATR", justify="right")
        table.add_column("ADX En", justify="right")
        table.add_column("ADX Dis", justify="right")
        table.add_column("Cooldown", justify="right")

        if asset_configs:
            for asset, params in asset_configs.items():
                table.add_row(
                    asset,
                    f"{params.get('cta_sl_atr', 'N/A')}",
                    f"{params.get('cta_tp_atr', 'N/A')}",
                    f"{params.get('cta_adx_enable_threshold', 'N/A')}",
                    f"{params.get('cta_adx_disable_threshold', 'N/A')}",
                    f"{params.get('cta_cooldown_bars', 'N/A')}"
                )
        elif config:
            table.add_row(
                "Default",
                f"{config.get('cta_sl_atr', 'N/A')}",
                f"{config.get('cta_tp_atr', 'N/A')}",
                "N/A", "N/A",
                "N/A"
            )
        else:
            table.add_row("Status", "[yellow]Not loaded[/yellow]", "", "", "", "")

        return Panel(
            table,
            title="[bold]📈 Trend Parameters (USDT)[/bold]",
            border_style="cyan"
        )

    def create_config_dgt_panel(self) -> Panel:
        """Create panel showing Grid strategy parameters."""
        config = self.paper_trading_config

        table = Table(box=box.SIMPLE, padding=(0, 1), show_header=False)
        table.add_column("Parameter", style="dim")
        table.add_column("Value", style="bold")

        if config:
            table.add_row("Grid Size", f"{config.get('dgt_grid_size', 0)*100:.1f}%")
            table.add_row("Grid Levels", f"{config.get('dgt_grid_numbers_half', 0)*2}")
            table.add_row("ADX Threshold", f"{config.get('dgt_adx_threshold', 0)}")
            table.add_row("Quote Currency", "[green]USDT[/green]")
        else:
            table.add_row("Status", "[yellow]Config not loaded[/yellow]")

        return Panel(
            table,
            title="[bold]📐 Grid Parameters (USDT)[/bold]",
            border_style="yellow"
        )

    def create_config_risk_panel(self) -> Panel:
        """Create panel showing risk management parameters."""
        config = self.paper_trading_config

        table = Table(box=box.SIMPLE, padding=(0, 1), show_header=False)
        table.add_column("Parameter", style="dim")
        table.add_column("Value", style="bold")

        if config:
            table.add_row("Risk Block Threshold", f"{config.get('risk_block_threshold', 0):.0%}")
            table.add_row("Global Stop Loss", f"{config.get('global_stop_loss_pct', 0):.0f}%")
            table.add_row("Signal Cooldown", f"{config.get('signal_cooldown_seconds', 0)}s")
        else:
            table.add_row("Status", "[yellow]Config not loaded[/yellow]")

        return Panel(
            table,
            title="[bold]🛡️ Risk Management[/bold]",
            border_style="red"
        )

    def create_config_fees_panel(self) -> Panel:
        """Create panel showing fee configuration."""
        config = self.paper_trading_config

        table = Table(box=box.SIMPLE, padding=(0, 1), show_header=False)
        table.add_column("Parameter", style="dim")
        table.add_column("Value", style="bold")

        if config:
            table.add_row("Taker Fee", f"{config.get('taker_fee', 0)*100:.2f}%")
            table.add_row("Maker Fee", f"{config.get('maker_fee', 0)*100:.2f}%")
            table.add_row("Slippage", f"{config.get('slippage_rate', 0)*100:.2f}%")
        else:
            table.add_row("Status", "[yellow]Config not loaded[/yellow]")

        return Panel(
            table,
            title="[bold]💸 Fees & Slippage[/bold]",
            border_style="dim"
        )

    def create_trading_layout(self) -> Layout:
        """Create the Trading tab layout.

        Professional layout focusing on:
        1. Execution Verification (System Pulse)
        2. Performance Metrics
        3. Strategy Status (Grid/Trend)
        """
        layout = Layout()

        # Main structure: header, body, footer
        layout.split_column(
            Layout(name="header", size=5),
            Layout(name="body"),
            Layout(name="footer", size=3)
        )

        # Body: left sidebar + main content + right sidebar
        layout["body"].split_row(
            Layout(name="sidebar", ratio=1),
            Layout(name="main", ratio=2),
            Layout(name="right", ratio=1)
        )

        # Sidebar: Portfolio + Metrics + System Pulse
        layout["sidebar"].split_column(
            Layout(name="portfolio", ratio=2),
            Layout(name="metrics", ratio=2),
            Layout(name="pulse", ratio=2)
        )

        # Main: Trades + Signals
        layout["main"].split_column(
            Layout(name="trades", ratio=1),
            Layout(name="signals", ratio=1)
        )

        # Right: Grid Status + Health + Risk
        layout["right"].split_column(
            Layout(name="dgt_adx", ratio=3),
            Layout(name="health", ratio=2),
            Layout(name="risk", ratio=1)
        )

        return layout

    def create_config_layout(self) -> Layout:
        """Create the Config tab layout."""
        layout = Layout()

        # Main structure: header, body, footer
        layout.split_column(
            Layout(name="header", size=5),
            Layout(name="body"),
            Layout(name="footer", size=3)
        )

        # Body: two columns (sidebar + main content)
        layout["body"].split_row(
            Layout(name="left", ratio=1),
            Layout(name="right", ratio=2)  # Give more space to Trend table
        )

        # Left: General + Timeframes + Grid + Risk + Fees
        layout["left"].split_column(
            Layout(name="general", ratio=2),
            Layout(name="timeframes", ratio=1),
            Layout(name="dgt_params", ratio=1),
            Layout(name="risk_params", ratio=1),
            Layout(name="fees", ratio=1)
        )

        # Right: Trend params (full width for table)
        layout["right"].split_column(
            Layout(name="cta_params", ratio=1)
        )

        return layout

    def create_layout(self) -> Layout:
        """Create the dashboard layout based on current tab."""
        if self.current_tab == 0:
            return self.create_trading_layout()
        else:
            return self.create_config_layout()

        return layout

    def update_data(self) -> None:
        """Update data from log files."""
        self.performance = self.reader.read_performance()
        self.trades = self.reader.read_trades()
        self.signals = self.reader.read_signals()
        self.health = self.reader.read_health()
        self.risk_events = self.reader.read_risk_events()
        self.symbol_performance = self.reader.calculate_symbol_performance(self.trades)

        # Update Grid ADX status (less frequently to avoid slowdown)
        self._update_dgt_status()

        # Update Trend positions
        self._update_cta_positions()

    def _update_cta_positions(self) -> None:
        """Update Trend positions from Paper Trading log."""
        self.cta_positions = self.reader.read_cta_positions_from_log()

    def _update_dgt_status(self) -> None:
        """Update Grid status from Paper Trading log.

        Reads Grid status directly from the Paper Trading log file
        which contains grid bounds, inventory, ADX, and state info.
        """
        # Only update every 5 seconds to reduce load
        if not hasattr(self, '_last_adx_update'):
            self._last_adx_update = datetime.min

        if (datetime.now() - self._last_adx_update).seconds < 5:
            return

        # Read Grid status from Paper Trading log
        dgt_from_log = self.reader.read_dgt_status_from_log()
        if dgt_from_log:
            self.dgt_status = dgt_from_log
        else:
            # Fallback: calculate ADX independently
            symbols = ['BTCUSDT', 'ETHUSDT', 'SOLUSDT']
            for symbol in symbols:
                status = self._calculate_adx_for_symbol(symbol)
                if status:
                    self.dgt_status[symbol] = status

        self._last_adx_update = datetime.now()

    def generate_dashboard(self) -> Layout:
        """Generate the dashboard based on current tab."""
        layout = self.create_layout()

        # Header with tab navigation
        layout["header"].update(self.create_header_panel())

        if self.current_tab == 0:
            # Trading tab - Professional monitoring layout
            # Left sidebar: Portfolio + Metrics + System Pulse
            layout["portfolio"].update(self.create_performance_panel())
            layout["metrics"].update(self.create_performance_metrics_panel())
            layout["pulse"].update(self.create_system_pulse_panel())

            # Main: Trades + Signals
            layout["trades"].update(self.create_trades_panel())
            layout["signals"].update(self.create_signals_panel())

            # Right: Grid Status + Health + Risk
            layout["dgt_adx"].update(self.create_dgt_adx_panel())
            layout["health"].update(self.create_health_panel())
            layout["risk"].update(self.create_risk_events_panel())
        else:
            # Config tab
            layout["general"].update(self.create_config_general_panel())
            layout["timeframes"].update(self.create_config_timeframe_panel())
            layout["cta_params"].update(self.create_config_cta_panel())
            layout["dgt_params"].update(self.create_config_dgt_panel())
            layout["risk_params"].update(self.create_config_risk_panel())
            layout["fees"].update(self.create_config_fees_panel())

        # Footer with tab navigation hint
        footer_text = Text()
        footer_text.append("📊 Bybit Trading Monitor v2 | ", style="dim")
        footer_text.append("Paper Trading Mode | ", style="yellow")
        footer_text.append("Press ", style="dim")
        footer_text.append("1", style="bold cyan")
        footer_text.append("=Trading ", style="dim")
        footer_text.append("2", style="bold cyan")
        footer_text.append("=Config | ", style="dim")
        footer_text.append("q", style="bold red")
        footer_text.append("=Quit", style="dim")
        layout["footer"].update(Panel(footer_text, box=box.SIMPLE))

        return layout

    def _setup_keyboard_input(self) -> None:
        """Setup non-blocking keyboard input (Unix only)."""
        import sys
        import tty
        import termios
        import select

        self._old_settings = termios.tcgetattr(sys.stdin)
        tty.setcbreak(sys.stdin.fileno())

    def _cleanup_keyboard_input(self) -> None:
        """Restore terminal settings."""
        import sys
        import termios

        if hasattr(self, '_old_settings'):
            termios.tcsetattr(sys.stdin, termios.TCSADRAIN, self._old_settings)

    def _check_keyboard_input(self) -> Optional[str]:
        """Check for keyboard input without blocking."""
        import sys
        import select

        if select.select([sys.stdin], [], [], 0)[0]:
            return sys.stdin.read(1)
        return None

    def _handle_key(self, key: str) -> None:
        """Handle keyboard input for tab switching."""
        if key == '1':
            self.current_tab = 0
        elif key == '2':
            self.current_tab = 1
        elif key in ('q', 'Q'):
            self.is_running = False

    def run(self) -> None:
        """Run the monitor with keyboard navigation."""
        self.is_running = True

        self.console.print("\n[bold cyan]🚀 Starting Bybit Trading Monitor v2...[/bold cyan]\n")
        self.console.print("[dim]Press 1=Trading, 2=Config, q=Quit[/dim]\n")

        try:
            self._setup_keyboard_input()

            with Live(
                self.generate_dashboard(),
                console=self.console,
                refresh_per_second=1 / self.refresh_rate,
                screen=True
            ) as live:
                while self.is_running:
                    # Check for keyboard input
                    key = self._check_keyboard_input()
                    if key:
                        self._handle_key(key)

                    self.update_data()
                    live.update(self.generate_dashboard())
                    time.sleep(self.refresh_rate)

        except KeyboardInterrupt:
            self.is_running = False
        finally:
            self._cleanup_keyboard_input()
            self.console.print("\n[yellow]Monitor stopped.[/yellow]")


def main() -> None:
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description='Bybit Trading Monitor v2 - Multi-Strategy Terminal UI'
    )

    parser.add_argument(
        '--log-dir',
        type=str,
        default='../crypto-trader/logs/paper_trading',
        help='Directory containing trading logs'
    )

    parser.add_argument(
        '--refresh-rate',
        type=float,
        default=1.0,
        help='Refresh rate in seconds (default: 1.0)'
    )

    args = parser.parse_args()

    # Verify log directory exists
    log_dir = Path(args.log_dir)
    if not log_dir.exists():
        print(f"[ERROR] Log directory not found: {log_dir}")
        print("Make sure paper trading is running and producing logs.")
        sys.exit(1)

    # Run monitor
    monitor = TradingMonitor(
        log_dir=str(log_dir),
        refresh_rate=args.refresh_rate
    )
    monitor.run()


if __name__ == "__main__":
    main()
