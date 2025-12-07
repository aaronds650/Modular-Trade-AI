import os
import re
import json
import requests
import feedparser
from datetime import datetime, timedelta
from typing import Dict, Any, List, Optional

from models.openai_api import OpenAIWrapper
from models.gemini_api import GeminiWrapper


class NewsSentimentFetcher:
    RSS_FEEDS = [
        {
            'name': 'CoinDesk',
            'url': 'https://www.coindesk.com/arc/outboundfeeds/rss/',
            'max_items': 3
        },
        {
            'name': 'CoinTelegraph',
            'url': 'https://cointelegraph.com/rss',
            'max_items': 3
        },
        {
            'name': 'The Block',
            'url': 'https://www.theblock.co/rss.xml',
            'max_items': 2
        }
    ]
    
    def __init__(self):
        self.llm = None
        if os.getenv('OPENAI_API_KEY'):
            try:
                self.llm = OpenAIWrapper(model='gpt-4o-mini')
            except:
                pass
        if not self.llm and os.getenv('GEMINI_API_KEY'):
            try:
                self.llm = GeminiWrapper(model='gemini-1.5-flash')
            except:
                pass
    
    def fetch_rss_headlines(self) -> List[Dict[str, str]]:
        headlines = []
        
        for feed_config in self.RSS_FEEDS:
            try:
                feed = feedparser.parse(feed_config['url'])
                for entry in feed.entries[:feed_config['max_items']]:
                    headline = {
                        'source': feed_config['name'],
                        'title': entry.get('title', ''),
                        'summary': entry.get('summary', '')[:200] if entry.get('summary') else '',
                        'published': entry.get('published', ''),
                        'link': entry.get('link', '')
                    }
                    headline['summary'] = re.sub('<[^<]+?>', '', headline['summary'])
                    headlines.append(headline)
            except Exception as e:
                print(f"[News] Error fetching {feed_config['name']}: {e}")
        
        return headlines[:8]
    
    def summarize_with_llm(self, headlines: List[Dict]) -> Dict[str, Any]:
        if not headlines:
            return {
                'summary': 'No recent news available.',
                'sentiment_score': 0.0,
                'key_themes': [],
                'market_impact': 'neutral'
            }
        
        if not self.llm:
            return self._basic_sentiment_analysis(headlines)
        
        headlines_text = "\n".join([
            f"- [{h['source']}] {h['title']}"
            for h in headlines
        ])
        
        system_prompt = """You are a crypto market analyst. Analyze the following headlines and provide:
1. A 2-3 sentence summary of the overall market sentiment
2. A sentiment score from -1.0 (very bearish) to +1.0 (very bullish)
3. Key themes (max 3)
4. Expected market impact: bullish, bearish, or neutral

Respond in JSON format only:
{
  "summary": "...",
  "sentiment_score": 0.0,
  "key_themes": ["theme1", "theme2"],
  "market_impact": "neutral|bullish|bearish"
}"""
        
        try:
            result = self.llm.generate(system_prompt, headlines_text)
            if result and isinstance(result, dict):
                return {
                    'summary': result.get('summary', 'Unable to summarize.'),
                    'sentiment_score': float(result.get('sentiment_score', 0)),
                    'key_themes': result.get('key_themes', []),
                    'market_impact': result.get('market_impact', 'neutral')
                }
        except Exception as e:
            print(f"[News] LLM summarization error: {e}")
        
        return self._basic_sentiment_analysis(headlines)
    
    def _basic_sentiment_analysis(self, headlines: List[Dict]) -> Dict[str, Any]:
        bullish_words = ['surge', 'rally', 'bull', 'gain', 'rise', 'pump', 'moon', 'breakout', 'adoption', 'approval', 'etf']
        bearish_words = ['crash', 'drop', 'bear', 'fall', 'dump', 'plunge', 'hack', 'ban', 'reject', 'sec', 'lawsuit']
        
        text = ' '.join([h['title'].lower() + ' ' + h.get('summary', '').lower() for h in headlines])
        
        bullish_count = sum(1 for word in bullish_words if word in text)
        bearish_count = sum(1 for word in bearish_words if word in text)
        
        total = bullish_count + bearish_count
        if total == 0:
            sentiment_score = 0.0
        else:
            sentiment_score = (bullish_count - bearish_count) / total
        
        if sentiment_score > 0.3:
            market_impact = 'bullish'
        elif sentiment_score < -0.3:
            market_impact = 'bearish'
        else:
            market_impact = 'neutral'
        
        return {
            'summary': f"Analyzed {len(headlines)} headlines. Bullish signals: {bullish_count}, Bearish signals: {bearish_count}.",
            'sentiment_score': round(sentiment_score, 2),
            'key_themes': [],
            'market_impact': market_impact
        }
    
    def get_news_sentiment(self) -> Dict[str, Any]:
        headlines = self.fetch_rss_headlines()
        analysis = self.summarize_with_llm(headlines)
        
        return {
            'headlines': [
                {'source': h['source'], 'title': h['title']}
                for h in headlines[:6]
            ],
            'summary': analysis['summary'],
            'sentiment_score': analysis['sentiment_score'],
            'key_themes': analysis['key_themes'],
            'market_impact': analysis['market_impact'],
            'updated_at': datetime.utcnow().isoformat()
        }
