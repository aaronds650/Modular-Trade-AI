import pandas as pd
import ta
from typing import Dict, List, Any


class TechnicalIndicators:
    @staticmethod
    def calculate_all(candles: List[Dict]) -> Dict[str, Any]:
        if not candles or len(candles) < 50:
            return {
                'sma_50': None,
                'sma_200': None,
                'rsi_14': None,
                'macd': None,
                'macd_signal': None,
                'macd_histogram': None
            }
        
        df = pd.DataFrame(candles)
        close = df['close']
        
        indicators = {}
        
        sma_50 = ta.trend.sma_indicator(close, window=50)
        indicators['sma_50'] = float(sma_50.iloc[-1]) if not pd.isna(sma_50.iloc[-1]) else None
        
        if len(close) >= 200:
            sma_200 = ta.trend.sma_indicator(close, window=200)
            indicators['sma_200'] = float(sma_200.iloc[-1]) if not pd.isna(sma_200.iloc[-1]) else None
        else:
            indicators['sma_200'] = None
        
        rsi = ta.momentum.rsi(close, window=14)
        indicators['rsi_14'] = float(rsi.iloc[-1]) if not pd.isna(rsi.iloc[-1]) else None
        
        macd_indicator = ta.trend.MACD(close)
        macd_line = macd_indicator.macd()
        macd_signal = macd_indicator.macd_signal()
        macd_diff = macd_indicator.macd_diff()
        
        indicators['macd'] = float(macd_line.iloc[-1]) if not pd.isna(macd_line.iloc[-1]) else None
        indicators['macd_signal'] = float(macd_signal.iloc[-1]) if not pd.isna(macd_signal.iloc[-1]) else None
        indicators['macd_histogram'] = float(macd_diff.iloc[-1]) if not pd.isna(macd_diff.iloc[-1]) else None
        
        return indicators
    
    @staticmethod
    def format_for_prompt(indicators: Dict[str, Any]) -> str:
        lines = []
        lines.append("Technical Indicators:")
        lines.append(f"  SMA(50): {indicators.get('sma_50', 'N/A')}")
        lines.append(f"  SMA(200): {indicators.get('sma_200', 'N/A')}")
        lines.append(f"  RSI(14): {indicators.get('rsi_14', 'N/A')}")
        lines.append(f"  MACD: {indicators.get('macd', 'N/A')}")
        lines.append(f"  MACD Signal: {indicators.get('macd_signal', 'N/A')}")
        lines.append(f"  MACD Histogram: {indicators.get('macd_histogram', 'N/A')}")
        return "\n".join(lines)
