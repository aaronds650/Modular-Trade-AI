import json
from typing import Dict, Any, List, Optional
from datetime import datetime

from core.market_data import MarketDataFetcher
from core.indicators import TechnicalIndicators
from core.coingecko import CoinGeckoFetcher
from core.news_sentiment import NewsSentimentFetcher
from core.social_sentiment import SocialSentimentFetcher
import config


class ObservationBuilder:
    def __init__(self, market_data: MarketDataFetcher):
        self.market_data = market_data
        self.coingecko = CoinGeckoFetcher()
        self.news_analyzer = NewsSentimentFetcher()
        self.social_analyzer = SocialSentimentFetcher()
    
    def build_complete_observation(self, symbols: Optional[List[str]] = None) -> Dict[str, Any]:
        symbols = symbols or config.TRADING_SYMBOLS
        
        observation = {
            'timestamp': datetime.utcnow().isoformat(),
            'market_structure': self._get_market_structure(),
            'on_chain_metrics': self._get_on_chain_metrics(),
            'news_sentiment': self._get_news_sentiment(),
            'social_sentiment': self._get_social_sentiment(),
            'symbols': {}
        }
        
        for symbol in symbols:
            observation['symbols'][symbol] = self._build_symbol_observation(symbol)
        
        return observation
    
    def _get_market_structure(self) -> Dict[str, Any]:
        try:
            global_data = self.coingecko.get_global_market_data()
            top_movers = self.coingecko.get_top_gainers_losers()
            
            return {
                'btc_dominance': global_data.get('btc_dominance'),
                'eth_dominance': global_data.get('eth_dominance'),
                'total_market_cap': global_data.get('total_market_cap'),
                'total_volume_24h': global_data.get('total_volume_24h'),
                'market_cap_change_24h': global_data.get('market_cap_change_24h'),
                'top_gainers': top_movers.get('gainers', [])[:5],
                'top_losers': top_movers.get('losers', [])[:5]
            }
        except Exception as e:
            print(f"Error getting market structure: {e}")
            return {}
    
    def _get_on_chain_metrics(self) -> Dict[str, Any]:
        try:
            btc_metrics = self.coingecko.get_on_chain_metrics('bitcoin')
            eth_metrics = self.coingecko.get_on_chain_metrics('ethereum')
            
            return {
                'bitcoin': btc_metrics,
                'ethereum': eth_metrics
            }
        except Exception as e:
            print(f"Error getting on-chain metrics: {e}")
            return {}
    
    def _get_news_sentiment(self) -> Dict[str, Any]:
        try:
            return self.news_analyzer.get_news_sentiment()
        except Exception as e:
            print(f"Error getting news sentiment: {e}")
            return {'articles': [], 'overall_sentiment': 'neutral', 'sentiment_score': 0}
    
    def _get_social_sentiment(self) -> Dict[str, Any]:
        try:
            return self.social_analyzer.get_social_sentiment()
        except Exception as e:
            print(f"Error getting social sentiment: {e}")
            return {
                'fear_greed_index': {'value': 50, 'classification': 'neutral'},
                'reddit': {}
            }
    
    def _build_symbol_observation(self, symbol: str) -> Dict[str, Any]:
        candles = self.market_data.fetch_candles(symbol)
        ticker = self.market_data.fetch_ticker(symbol)
        order_book = self.market_data.fetch_order_book(symbol)
        recent_trades = self.market_data.fetch_recent_trades(symbol)
        
        indicators = TechnicalIndicators.calculate_all(candles) if candles else {}
        
        return {
            'ticker': ticker,
            'candles': {
                'count': len(candles),
                'timeframe': config.CANDLE_TIMEFRAME,
                'latest': candles[-1] if candles else None,
                'data': candles
            },
            'indicators': indicators,
            'order_flow': {
                'order_book': {
                    'best_bid': order_book.get('best_bid'),
                    'best_ask': order_book.get('best_ask'),
                    'spread': order_book.get('spread'),
                    'spread_percent': order_book.get('spread_percent'),
                    'bid_ask_imbalance': order_book.get('bid_ask_imbalance'),
                    'total_bid_volume': order_book.get('total_bid_volume'),
                    'total_ask_volume': order_book.get('total_ask_volume'),
                    'bid_depth': order_book.get('bid_depth', [])[:5],
                    'ask_depth': order_book.get('ask_depth', [])[:5]
                },
                'recent_trades': {
                    'buy_sell_ratio': recent_trades.get('buy_sell_ratio'),
                    'total_volume': recent_trades.get('total_volume'),
                    'buy_volume': recent_trades.get('buy_volume'),
                    'sell_volume': recent_trades.get('sell_volume'),
                    'avg_trade_size': recent_trades.get('avg_trade_size'),
                    'large_trade_count': recent_trades.get('large_trade_count'),
                    'large_buy_volume': recent_trades.get('large_buy_volume'),
                    'large_sell_volume': recent_trades.get('large_sell_volume')
                }
            }
        }
    
    def format_for_llm(self, observation: Dict[str, Any], symbol: str) -> str:
        symbol_data = observation.get('symbols', {}).get(symbol, {})
        
        sections = []
        
        sections.append("=" * 60)
        sections.append(f"TRADING OBSERVATION FOR {symbol}")
        sections.append(f"Timestamp: {observation.get('timestamp', 'N/A')}")
        sections.append("=" * 60)
        
        sections.append("\n### MARKET STRUCTURE ###")
        market = observation.get('market_structure', {})
        sections.append(f"BTC Dominance: {market.get('btc_dominance', 'N/A')}%")
        sections.append(f"ETH Dominance: {market.get('eth_dominance', 'N/A')}%")
        sections.append(f"Total Market Cap: ${market.get('total_market_cap', 0):,.0f}")
        sections.append(f"24h Volume: ${market.get('total_volume_24h', 0):,.0f}")
        sections.append(f"24h Market Cap Change: {market.get('market_cap_change_24h', 'N/A')}%")
        
        gainers = market.get('top_gainers', [])
        if gainers:
            sections.append("\nTop Gainers:")
            for g in gainers[:3]:
                sections.append(f"  - {g.get('symbol', 'N/A')}: +{g.get('change_24h', 0):.2f}%")
        
        losers = market.get('top_losers', [])
        if losers:
            sections.append("Top Losers:")
            for l in losers[:3]:
                sections.append(f"  - {l.get('symbol', 'N/A')}: {l.get('change_24h', 0):.2f}%")
        
        sections.append("\n### ON-CHAIN METRICS ###")
        on_chain = observation.get('on_chain_metrics', {})
        for coin, metrics in on_chain.items():
            if metrics:
                sections.append(f"\n{coin.upper()}:")
                sections.append(f"  Market Cap Rank: #{metrics.get('market_cap_rank', 'N/A')}")
                sections.append(f"  24h High: ${metrics.get('high_24h', 0):,.2f}")
                sections.append(f"  24h Low: ${metrics.get('low_24h', 0):,.2f}")
                sections.append(f"  Price Change 24h: {metrics.get('price_change_24h_pct', 0):.2f}%")
                sections.append(f"  ATH: ${metrics.get('ath', 0):,.2f} ({metrics.get('ath_change_pct', 0):.1f}% from ATH)")
        
        sections.append("\n### NEWS SENTIMENT ###")
        news = observation.get('news_sentiment', {})
        sections.append(f"Overall Sentiment: {news.get('overall_sentiment', 'neutral')}")
        sections.append(f"Sentiment Score: {news.get('sentiment_score', 0)}")
        if news.get('summary'):
            sections.append(f"Summary: {news.get('summary')}")
        articles = news.get('articles', [])
        if articles:
            sections.append("Recent Headlines:")
            for article in articles[:5]:
                sections.append(f"  - [{article.get('sentiment', 'neutral')}] {article.get('title', 'N/A')}")
        
        sections.append("\n### SOCIAL SENTIMENT ###")
        social = observation.get('social_sentiment', {})
        fg = social.get('fear_greed_index', {})
        sections.append(f"Fear & Greed Index: {fg.get('value', 50)} ({fg.get('classification', 'neutral')})")
        reddit = social.get('reddit', {})
        for sub, data in reddit.items():
            if data:
                sections.append(f"\nr/{sub}:")
                sections.append(f"  Sentiment: {data.get('overall_sentiment', 'neutral')}")
                sections.append(f"  Bullish Posts: {data.get('bullish_count', 0)}")
                sections.append(f"  Bearish Posts: {data.get('bearish_count', 0)}")
        
        sections.append(f"\n### {symbol} PRICE DATA ###")
        ticker = symbol_data.get('ticker', {})
        if ticker:
            sections.append(f"Current Price: ${ticker.get('last', 0):,.2f}")
            sections.append(f"Best Bid: ${ticker.get('bid', 0):,.2f}")
            sections.append(f"Best Ask: ${ticker.get('ask', 0):,.2f}")
            sections.append(f"24h High: ${ticker.get('high', 0):,.2f}")
            sections.append(f"24h Low: ${ticker.get('low', 0):,.2f}")
            sections.append(f"24h Volume: {ticker.get('volume', 0):,.4f}")
        
        sections.append(f"\n### {symbol} TECHNICAL INDICATORS ###")
        indicators = symbol_data.get('indicators', {})
        
        if indicators.get('sma'):
            sections.append("\nMoving Averages:")
            sma = indicators['sma']
            for period, value in sma.items():
                if value is not None:
                    sections.append(f"  SMA-{period}: ${value:,.2f}")
        
        if indicators.get('ema'):
            ema = indicators['ema']
            for period, value in ema.items():
                if value is not None:
                    sections.append(f"  EMA-{period}: ${value:,.2f}")
        
        if indicators.get('rsi') is not None:
            sections.append(f"\nRSI(14): {indicators['rsi']:.2f}")
        
        if indicators.get('macd'):
            macd = indicators['macd']
            sections.append(f"\nMACD:")
            sections.append(f"  MACD Line: {macd.get('macd', 0):.4f}")
            sections.append(f"  Signal Line: {macd.get('signal', 0):.4f}")
            sections.append(f"  Histogram: {macd.get('histogram', 0):.4f}")
        
        if indicators.get('bollinger'):
            bb = indicators['bollinger']
            sections.append(f"\nBollinger Bands:")
            sections.append(f"  Upper: ${bb.get('upper', 0):,.2f}")
            sections.append(f"  Middle: ${bb.get('middle', 0):,.2f}")
            sections.append(f"  Lower: ${bb.get('lower', 0):,.2f}")
        
        if indicators.get('atr') is not None:
            sections.append(f"\nATR(14): ${indicators['atr']:,.2f}")
        
        if indicators.get('ichimoku'):
            ich = indicators['ichimoku']
            sections.append(f"\nIchimoku Cloud:")
            sections.append(f"  Tenkan-sen: ${ich.get('tenkan', 0):,.2f}")
            sections.append(f"  Kijun-sen: ${ich.get('kijun', 0):,.2f}")
            sections.append(f"  Senkou Span A: ${ich.get('senkou_a', 0):,.2f}")
            sections.append(f"  Senkou Span B: ${ich.get('senkou_b', 0):,.2f}")
            sections.append(f"  Cloud State: {ich.get('cloud_state', 'N/A')}")
            sections.append(f"  Price vs Cloud: {ich.get('price_vs_cloud', 'N/A')}")
        
        sections.append(f"\n### {symbol} ORDER FLOW ###")
        order_flow = symbol_data.get('order_flow', {})
        ob = order_flow.get('order_book', {})
        sections.append(f"\nOrder Book:")
        sections.append(f"  Spread: ${ob.get('spread', 0):,.2f} ({ob.get('spread_percent', 0):.4f}%)")
        sections.append(f"  Bid/Ask Imbalance: {ob.get('bid_ask_imbalance', 0):.4f}")
        sections.append(f"  Total Bid Volume: {ob.get('total_bid_volume', 0):,.4f}")
        sections.append(f"  Total Ask Volume: {ob.get('total_ask_volume', 0):,.4f}")
        
        trades = order_flow.get('recent_trades', {})
        sections.append(f"\nRecent Trades Analysis:")
        sections.append(f"  Buy/Sell Ratio: {trades.get('buy_sell_ratio', 1):.4f}")
        sections.append(f"  Buy Volume: {trades.get('buy_volume', 0):,.4f}")
        sections.append(f"  Sell Volume: {trades.get('sell_volume', 0):,.4f}")
        sections.append(f"  Avg Trade Size: {trades.get('avg_trade_size', 0):,.6f}")
        sections.append(f"  Large Trades: {trades.get('large_trade_count', 0)}")
        sections.append(f"  Large Buy Volume: {trades.get('large_buy_volume', 0):,.4f}")
        sections.append(f"  Large Sell Volume: {trades.get('large_sell_volume', 0):,.4f}")
        
        sections.append("\n" + "=" * 60)
        
        return "\n".join(sections)
    
    def get_observation_summary(self, observation: Dict[str, Any]) -> Dict[str, Any]:
        summary = {
            'timestamp': observation.get('timestamp'),
            'market_structure': observation.get('market_structure', {}),
            'sentiment': {
                'fear_greed': observation.get('social_sentiment', {}).get('fear_greed_index', {}),
                'news': observation.get('news_sentiment', {}).get('overall_sentiment', 'neutral')
            },
            'symbols': {}
        }
        
        for symbol, data in observation.get('symbols', {}).items():
            ticker = data.get('ticker', {})
            indicators = data.get('indicators', {})
            order_flow = data.get('order_flow', {})
            
            summary['symbols'][symbol] = {
                'price': ticker.get('last'),
                'rsi': indicators.get('rsi'),
                'macd_histogram': indicators.get('macd', {}).get('histogram'),
                'cloud_state': indicators.get('ichimoku', {}).get('cloud_state'),
                'bid_ask_imbalance': order_flow.get('order_book', {}).get('bid_ask_imbalance'),
                'buy_sell_ratio': order_flow.get('recent_trades', {}).get('buy_sell_ratio')
            }
        
        return summary
