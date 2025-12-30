import os
import google.generativeai as genai

# 1. Setup Key
api_key = os.environ.get("GEMINI_API_KEY")
if not api_key:
    print("❌ Error: GEMINI_API_KEY not found in secrets.")
else:
    # Configure the library
    genai.configure(api_key=api_key)
    print(f"✅ Key loaded: {api_key[:6]}... (verifying access...)")

    try:
        # 2. Ask Google for the list
        print("\n--- MODELS AVAILABLE TO YOUR KEY ---")
        found_3 = False
        for m in genai.list_models():
            if 'generateContent' in m.supported_generation_methods:
                print(f"ID: {m.name}")
                if "gemini-3" in m.name:
                    found_3 = True

        print("\n-----------------------------------")
        if found_3:
            print("🎉 SUCCESS: This key has access to Gemini 3!")
        else:
            print("⚠️ WARNING: No 'Gemini-3' models found. Check Billing?")

    except Exception as e:
        print(f"❌ API Error: {str(e)}")
        print("   (This usually means the Key is invalid or Billing is off)")