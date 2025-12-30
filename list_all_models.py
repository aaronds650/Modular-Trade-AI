import os
from openai import OpenAI

def list_openai_models():
    print("\n--- OPENAI MODELS (Available to your Key) ---")
    try:
        client = OpenAI(api_key=os.environ.get("OPENAI_API_KEY"))
        models = client.models.list()

        # Filter for relevant models to keep list clean
        found_gpt5 = False
        for m in models:
            if "gpt" in m.id or "o1" in m.id or "o3" in m.id:
                print(f"- {m.id}")
                if "gpt-5" in m.id: found_gpt5 = True

        if found_gpt5:
            print("🎉 CONFIRMED: GPT-5 access detected.")
        else:
            print("⚠️ WARNING: No GPT-5 models found. You might be on a legacy tier.")

    except Exception as e:
        print(f"❌ OpenAI Error: {str(e)}")

def list_grok_models():
    print("\n--- GROK / xAI MODELS ---")
    try:
        # xAI uses the OpenAI SDK but with a different Base URL
        client = OpenAI(
            api_key=os.environ.get("GROK_API_KEY"),
            base_url="https://api.x.ai/v1"
        )
        models = client.models.list()

        found_grok4 = False
        for m in models:
            if "grok" in m.id:
                print(f"- {m.id}")
                if "grok-4" in m.id: found_grok4 = True

        if found_grok4:
            print("🎉 CONFIRMED: Grok 4 access detected.")

    except Exception as e:
        print(f"❌ Grok Error: {str(e)}")

if __name__ == "__main__":
    list_openai_models()
    list_grok_models()