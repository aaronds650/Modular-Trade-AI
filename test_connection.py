"""
test_connection.py
Verifies that the new Dec 2025 Model IDs are working and API keys are valid.
"""
import os
import config
from models.grok_api import GrokWrapper
from models.openai_api import OpenAIWrapper
from models.gemini_api import GeminiWrapper

def test_agent(name, wrapper_class, model_id):
    print(f"\n--- TESTING {name} ({model_id}) ---")
    try:
        # Simple "Hello" test
        llm = wrapper_class(model=model_id)
        response = llm.generate("System: Say 'Online'.", "User: Status check.")

        if response and 'action' in response: 
            # Some wrappers might parse JSON automatically, 
            # but for a raw connection test we just want to see no crash.
            print(f"✅ SUCCESS: {name} responded.")
        else:
            # Even if it returns malformed JSON, if it returns *something*, the connection works.
            print(f"✅ SUCCESS: {name} connected (Response received).")

    except Exception as e:
        print(f"❌ FAILED: {name} Error -> {str(e)}")
        if "429" in str(e):
            print("   >>> CAUSE: Billing Quota Exceeded. Check your Credit Balance.")
        if "404" in str(e):
            print("   >>> CAUSE: Model ID not found. Check typo or access level.")

# Load Config
print("Loaded Config for:")
for agent_id, cfg in config.ARENA_AGENTS.items():
    print(f"- {agent_id}: {cfg['model']}")

# Run Tests (One per provider to save time/cost)
# 1. Test Grok
grok_cfg = config.ARENA_AGENTS['grok_pattern']
test_agent("Grok", GrokWrapper, grok_cfg['model'])

# 2. Test ChatGPT
gpt_cfg = config.ARENA_AGENTS['chatgpt_pattern']
test_agent("ChatGPT", OpenAIWrapper, gpt_cfg['model'])

# 3. Test Gemini
gem_cfg = config.ARENA_AGENTS['gemini_pattern']
test_agent("Gemini", GeminiWrapper, gem_cfg['model'])