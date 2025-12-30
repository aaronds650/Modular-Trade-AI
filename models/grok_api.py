import os
import json
from typing import Dict, Optional
from openai import OpenAI


class GrokWrapper:
    def __init__(self, model: str = 'grok-beta'):
        self.model = model
        self.client = OpenAI(
            api_key=os.getenv('XAI_API_KEY'),
            base_url="https://api.x.ai/v1"
        )
    
    def generate(self, system_prompt: str, user_message: str) -> Optional[Dict]:
        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_message}
                ],
                temperature=0.7,
                max_tokens=500
            )
            
            content = response.choices[0].message.content
            if content is None:
                print("Grok API returned empty content")
                return None
            return self._parse_response(content)
            
        except Exception as e:
            print(f"Grok API error: {e}")
            return None
    
    def _parse_response(self, content: str) -> Optional[Dict]:
        try:
            content = content.strip()
            if content.startswith('```json'):
                content = content[7:]
            if content.startswith('```'):
                content = content[3:]
            if content.endswith('```'):
                content = content[:-3]
            content = content.strip()
            
            return json.loads(content)
        except json.JSONDecodeError as e:
            print(f"Failed to parse Grok response as JSON: {e}")
            print(f"Raw content: {content}")
            return None
