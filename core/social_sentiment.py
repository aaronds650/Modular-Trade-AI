import os
import re
import json
import requests
from datetime import datetime
from typing import Dict, Any, List, Optional

import config
from models.openai_api import OpenAIWrapper
from models.gemini_api import GeminiWrapper


class SocialSentimentFetcher:
    
    CRYPTO_KEYWORDS = [
        'bitcoin', 'btc', 'ethereum', 'eth', 'solana', 'sol',
        'crypto', 'defi', 'nft', 'altcoin', 'bullish', 'bearish',
        'pump', 'dump', 'moon', 'hodl', 'whale', 'fomo', 'fud'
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
    
    def fetch_reddit_sentiment(self) -> Dict[str, Any]:
        subreddits = ['cryptocurrency', 'bitcoin', 'ethtrader']
        posts = []
        
        for sub in subreddits:
            try:
                url = f"https://www.reddit.com/r/{sub}/hot.json?limit=10"
                headers = {'User-Agent': 'AI-Trading-Engine/1.0'}
                response = requests.get(url, headers=headers, timeout=10)
                
                if response.status_code == 200:
                    data = response.json()
                    for post in data.get('data', {}).get('children', []):
                        post_data = post.get('data', {})
                        posts.append({
                            'subreddit': sub,
                            'title': post_data.get('title', ''),
                            'score': post_data.get('score', 0),
                            'num_comments': post_data.get('num_comments', 0),
                            'upvote_ratio': post_data.get('upvote_ratio', 0)
                        })
            except Exception as e:
                print(f"[Social] Error fetching r/{sub}: {e}")
        
        return self._analyze_reddit_posts(posts)
    
    def _analyze_reddit_posts(self, posts: List[Dict]) -> Dict[str, Any]:
        if not posts:
            return {
                'source': 'reddit',
                'trending_topics': [],
                'sentiment_score': 0.0,
                'activity_level': 'low'
            }
        
        bullish_words = ['bull', 'moon', 'pump', 'buy', 'long', 'ath', 'breakout', 'rally']
        bearish_words = ['bear', 'crash', 'dump', 'sell', 'short', 'drop', 'fear', 'panic']
        
        all_titles = ' '.join([p['title'].lower() for p in posts])
        
        bullish_count = sum(1 for word in bullish_words if word in all_titles)
        bearish_count = sum(1 for word in bearish_words if word in all_titles)
        
        total = bullish_count + bearish_count
        if total == 0:
            sentiment_score = 0.0
        else:
            sentiment_score = round((bullish_count - bearish_count) / max(total, 1), 2)
        
        total_score = sum(p['score'] for p in posts)
        total_comments = sum(p['num_comments'] for p in posts)
        
        if total_score > 10000 or total_comments > 2000:
            activity_level = 'very_high'
        elif total_score > 5000 or total_comments > 1000:
            activity_level = 'high'
        elif total_score > 1000 or total_comments > 300:
            activity_level = 'moderate'
        else:
            activity_level = 'low'
        
        symbol_mentions = {}
        for symbol in ['BTC', 'ETH', 'SOL', 'XRP', 'ADA', 'DOGE']:
            count = all_titles.lower().count(symbol.lower())
            if count > 0:
                symbol_mentions[symbol] = count
        
        trending = sorted(symbol_mentions.items(), key=lambda x: x[1], reverse=True)[:5]
        
        return {
            'source': 'reddit',
            'trending_topics': [t[0] for t in trending],
            'symbol_mentions': symbol_mentions,
            'sentiment_score': sentiment_score,
            'activity_level': activity_level,
            'total_engagement': total_score + total_comments,
            'sample_size': len(posts)
        }
    
    def get_fear_greed_index(self) -> Dict[str, Any]:
        try:
            url = "https://api.alternative.me/fng/"
            response = requests.get(url, timeout=10)
            
            if response.status_code == 200:
                data = response.json()
                if data.get('data'):
                    latest = data['data'][0]
                    return {
                        'value': int(latest.get('value', 50)),
                        'classification': latest.get('value_classification', 'Neutral'),
                        'timestamp': latest.get('timestamp'),
                        'time_until_update': latest.get('time_until_update')
                    }
        except Exception as e:
            print(f"[Social] Error fetching Fear & Greed: {e}")
        
        return {
            'value': 50,
            'classification': 'Neutral',
            'error': 'Unable to fetch Fear & Greed index'
        }
    
    def summarize_social_sentiment(self, reddit_data: Dict, fear_greed: Dict) -> Dict[str, Any]:
        reddit_sentiment = reddit_data.get('sentiment_score', 0)
        fg_value = fear_greed.get('value', 50)
        
        fg_normalized = (fg_value - 50) / 50
        
        combined_sentiment = round((reddit_sentiment * 0.4 + fg_normalized * 0.6), 2)
        
        if combined_sentiment > 0.3:
            overall_mood = 'bullish'
        elif combined_sentiment < -0.3:
            overall_mood = 'bearish'
        else:
            overall_mood = 'neutral'
        
        return {
            'combined_sentiment_score': combined_sentiment,
            'overall_mood': overall_mood,
            'reddit': reddit_data,
            'fear_greed_index': fear_greed,
            'updated_at': datetime.utcnow().isoformat()
        }
    
    def get_social_sentiment(self) -> Dict[str, Any]:
        reddit_data = self.fetch_reddit_sentiment()
        fear_greed = self.get_fear_greed_index()
        
        return self.summarize_social_sentiment(reddit_data, fear_greed)
