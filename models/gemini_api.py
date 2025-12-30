import os
import json
from typing import Dict, Optional
from google import genai
from google.genai import types


class GeminiWrapper:
    def __init__(self, model: str = 'gemini-1.5-pro'):
        self.model = model
        api_key = os.getenv('GEMINI_API_KEY')
        self.client = genai.Client(api_key=api_key)
    
    def generate(self, system_prompt: str, user_message: str) -> Optional[Dict]:
        try:
            full_prompt = f"{system_prompt}\n\n{user_message}"
            
            response = self.client.models.generate_content(
                model=self.model,
                contents=full_prompt,
                config=types.GenerateContentConfig(
                    temperature=0.7,
                    max_output_tokens=500
                )
            )
            
            content = response.text
            if content is None:
                print("Gemini API returned empty content")
                return None
            return self._parse_response(content)
            
        except Exception as e:
            print(f"Gemini API error: {e}")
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
            print(f"Failed to parse Gemini response as JSON: {e}")
            print(f"Raw content: {content}")
            return None
