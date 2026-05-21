import warnings
warnings.filterwarnings("ignore")
import google.generativeai as genai
import os, sys, asyncio

key = os.environ.get("GEMINI_API_KEY", "")
print(f"KEY present: {bool(key)}", flush=True)
genai.configure(api_key=key)
model = genai.GenerativeModel("gemma-4-31b-it")

async def test():
    try:
        print("Calling API...", flush=True)
        response = await model.generate_content_async(
            ["Hello, say 'hi' back in one word."],
            generation_config=genai.types.GenerationConfig(
                max_output_tokens=50,
                temperature=0.3,
            ),
        )
        print(f"OK: {response.text}", flush=True)
    except Exception as e:
        print(f"ERROR: {type(e).__name__}: {e}", flush=True)

asyncio.run(test())
print("Done", flush=True)
