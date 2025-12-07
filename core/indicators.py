import pandas as pd
import ta
from typing import Dict, List, Any


class TechnicalIndicators:
    @staticmethod
    def calculate_all(candles: List[Dict]) -> Dict[str, Any]:
        if not candles or len(candles) < 50:
            return TechnicalIndicators._empty_indicators()
        
        df = pd.DataFrame(candles)
        close = df['close']
        high = df['high']
        low = df['low']
        
        indicators = {}
        
        sma_50 = ta.trend.sma_indicator(close, window=50)
        indicators['sma_50'] = float(sma_50.iloc[-1]) if not pd.isna(sma_50.iloc[-1]) else None
        
        if len(close) >= 200:
            sma_200 = ta.trend.sma_indicator(close, window=200)
            indicators['sma_200'] = float(sma_200.iloc[-1]) if not pd.isna(sma_200.iloc[-1]) else None
        else:
            indicators['sma_200'] = None
        
        ema_12 = ta.trend.ema_indicator(close, window=12)
        ema_26 = ta.trend.ema_indicator(close, window=26)
        indicators['ema_12'] = float(ema_12.iloc[-1]) if not pd.isna(ema_12.iloc[-1]) else None
        indicators['ema_26'] = float(ema_26.iloc[-1]) if not pd.isna(ema_26.iloc[-1]) else None
        
        rsi = ta.momentum.rsi(close, window=14)
        indicators['rsi_14'] = float(rsi.iloc[-1]) if not pd.isna(rsi.iloc[-1]) else None
        
        macd_indicator = ta.trend.MACD(close)
        macd_line = macd_indicator.macd()
        macd_signal = macd_indicator.macd_signal()
        macd_diff = macd_indicator.macd_diff()
        
        indicators['macd'] = float(macd_line.iloc[-1]) if not pd.isna(macd_line.iloc[-1]) else None
        indicators['macd_signal'] = float(macd_signal.iloc[-1]) if not pd.isna(macd_signal.iloc[-1]) else None
        indicators['macd_histogram'] = float(macd_diff.iloc[-1]) if not pd.isna(macd_diff.iloc[-1]) else None
        
        bb = ta.volatility.BollingerBands(close, window=20)
        indicators['bb_upper'] = float(bb.bollinger_hband().iloc[-1]) if not pd.isna(bb.bollinger_hband().iloc[-1]) else None
        indicators['bb_middle'] = float(bb.bollinger_mavg().iloc[-1]) if not pd.isna(bb.bollinger_mavg().iloc[-1]) else None
        indicators['bb_lower'] = float(bb.bollinger_lband().iloc[-1]) if not pd.isna(bb.bollinger_lband().iloc[-1]) else None
        
        atr = ta.volatility.average_true_range(high, low, close, window=14)
        indicators['atr_14'] = float(atr.iloc[-1]) if not pd.isna(atr.iloc[-1]) else None
        
        ichimoku = TechnicalIndicators.calculate_ichimoku(candles)
        indicators['ichimoku'] = ichimoku
        
        return indicators
    
    @staticmethod
    def _empty_indicators() -> Dict[str, Any]:
        return {
            'sma_50': None,
            'sma_200': None,
            'ema_12': None,
            'ema_26': None,
            'rsi_14': None,
            'macd': None,
            'macd_signal': None,
            'macd_histogram': None,
            'bb_upper': None,
            'bb_middle': None,
            'bb_lower': None,
            'atr_14': None,
            'ichimoku': None
        }
    
    @staticmethod
    def calculate_ichimoku(candles: List[Dict]) -> Dict[str, Any]:
        if not candles or len(candles) < 52:
            return {
                'tenkan_sen': None,
                'kijun_sen': None,
                'senkou_span_a': None,
                'senkou_span_b': None,
                'chikou_span': None,
                'cloud_state': None
            }
        
        df = pd.DataFrame(candles)
        high = df['high']
        low = df['low']
        close = df['close']
        
        tenkan_sen = (high.rolling(window=9).max() + low.rolling(window=9).min()) / 2
        
        kijun_sen = (high.rolling(window=26).max() + low.rolling(window=26).min()) / 2
        
        senkou_span_a = ((tenkan_sen + kijun_sen) / 2).shift(26)
        
        senkou_span_b = ((high.rolling(window=52).max() + low.rolling(window=52).min()) / 2).shift(26)
        
        chikou_span = close.shift(-26)
        
        current_price = float(close.iloc[-1])
        tenkan_val = float(tenkan_sen.iloc[-1]) if not pd.isna(tenkan_sen.iloc[-1]) else None
        kijun_val = float(kijun_sen.iloc[-1]) if not pd.isna(kijun_sen.iloc[-1]) else None
        
        span_a_current = senkou_span_a.iloc[-1] if len(senkou_span_a) > 0 and not pd.isna(senkou_span_a.iloc[-1]) else None
        span_b_current = senkou_span_b.iloc[-1] if len(senkou_span_b) > 0 and not pd.isna(senkou_span_b.iloc[-1]) else None
        
        cloud_state = 'neutral'
        if span_a_current is not None and span_b_current is not None:
            cloud_top = max(span_a_current, span_b_current)
            cloud_bottom = min(span_a_current, span_b_current)
            
            if current_price > cloud_top:
                if span_a_current > span_b_current:
                    cloud_state = 'bullish_above'
                else:
                    cloud_state = 'bearish_above'
            elif current_price < cloud_bottom:
                if span_a_current > span_b_current:
                    cloud_state = 'bullish_below'
                else:
                    cloud_state = 'bearish_below'
            else:
                cloud_state = 'in_cloud'
        
        chikou_val = None
        if len(chikou_span) > 26 and not pd.isna(chikou_span.iloc[-27]):
            chikou_val = float(chikou_span.iloc[-27])
        
        return {
            'tenkan_sen': round(tenkan_val, 2) if tenkan_val else None,
            'kijun_sen': round(kijun_val, 2) if kijun_val else None,
            'senkou_span_a': round(float(span_a_current), 2) if span_a_current and not pd.isna(span_a_current) else None,
            'senkou_span_b': round(float(span_b_current), 2) if span_b_current and not pd.isna(span_b_current) else None,
            'chikou_span': round(chikou_val, 2) if chikou_val else None,
            'cloud_state': cloud_state,
            'tk_cross': 'bullish' if tenkan_val and kijun_val and tenkan_val > kijun_val else 'bearish'
        }
    
    @staticmethod
    def format_for_prompt(indicators: Dict[str, Any]) -> str:
        lines = []
        lines.append("  Technical Indicators:")
        lines.append(f"    SMA(50): {TechnicalIndicators._fmt(indicators.get('sma_50'))}")
        lines.append(f"    SMA(200): {TechnicalIndicators._fmt(indicators.get('sma_200'))}")
        lines.append(f"    EMA(12): {TechnicalIndicators._fmt(indicators.get('ema_12'))}")
        lines.append(f"    EMA(26): {TechnicalIndicators._fmt(indicators.get('ema_26'))}")
        lines.append(f"    RSI(14): {TechnicalIndicators._fmt(indicators.get('rsi_14'))}")
        lines.append(f"    MACD: {TechnicalIndicators._fmt(indicators.get('macd'))} | Signal: {TechnicalIndicators._fmt(indicators.get('macd_signal'))} | Hist: {TechnicalIndicators._fmt(indicators.get('macd_histogram'))}")
        lines.append(f"    Bollinger: Upper={TechnicalIndicators._fmt(indicators.get('bb_upper'))} | Mid={TechnicalIndicators._fmt(indicators.get('bb_middle'))} | Lower={TechnicalIndicators._fmt(indicators.get('bb_lower'))}")
        lines.append(f"    ATR(14): {TechnicalIndicators._fmt(indicators.get('atr_14'))}")
        
        ichimoku = indicators.get('ichimoku', {})
        if ichimoku:
            lines.append("  Ichimoku Cloud:")
            lines.append(f"    Tenkan-sen: {TechnicalIndicators._fmt(ichimoku.get('tenkan_sen'))}")
            lines.append(f"    Kijun-sen: {TechnicalIndicators._fmt(ichimoku.get('kijun_sen'))}")
            lines.append(f"    Senkou Span A: {TechnicalIndicators._fmt(ichimoku.get('senkou_span_a'))}")
            lines.append(f"    Senkou Span B: {TechnicalIndicators._fmt(ichimoku.get('senkou_span_b'))}")
            lines.append(f"    Chikou Span: {TechnicalIndicators._fmt(ichimoku.get('chikou_span'))}")
            lines.append(f"    Cloud State: {ichimoku.get('cloud_state', 'N/A')}")
            lines.append(f"    TK Cross: {ichimoku.get('tk_cross', 'N/A')}")
        
        return "\n".join(lines)
    
    @staticmethod
    def _fmt(value) -> str:
        if value is None:
            return "N/A"
        if isinstance(value, float):
            return f"{value:.2f}"
        return str(value)
