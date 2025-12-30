import os
import json
from typing import Dict, Optional
from openai import OpenAI


class OpenAIWrapper:
    def __init__(self, model: str = 'gpt-4o'):
        self.model = model
        self.client = OpenAI(api_key=os.getenv('OPENAI_API_KEY'))
    
    def generate(self, system_prompt: str, user_message: str) -> Optional[Dict]:
        try:
            is_new_model = any(x in self.model.lower() for x in ['gpt-5', 'o1', 'o3'])
            
            params = {
                "model": self.model,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_message}
                ],
                "temperature": 0.7
            }
            
            if is_new_model:
                params["max_completion_tokens"] = 500
            else:
                params["max_tokens"] = 500
            
            response = self.client.chat.completions.create(**params)
            
            content = response.choices[0].message.content
            if content is None:
                print("OpenAI API returned empty content")
                return None
            return self._parse_response(content)
            
        except Exception as e:
            print(f"OpenAI API error: {e}")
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
            print(f"Failed to parse OpenAI response as JSON: {e}")
            print(f"Raw content: {content}")
            return None
