import warnings
warnings.filterwarnings("ignore")
import google.generativeai as genai
import os, time, asyncio

key = os.environ.get("GEMINI_API_KEY", "")
genai.configure(api_key=key)

prompt = "한국 주식시장 KOSPI에서 반도체 섹터의 현재 상황을 3문장으로 분석해주세요."

async def test_model(model_name):
    model = genai.GenerativeModel(model_name)
    start = time.time()
    try:
        response = await model.generate_content_async(
            [prompt],
            generation_config=genai.types.GenerationConfig(
                max_output_tokens=200,
                temperature=0.5,
            ),
        )
        elapsed = time.time() - start
        text = response.text[:150] if response.text else "(empty)"
        print(f"{model_name:35s}  {elapsed:.1f}s  {text}")
    except Exception as e:
        elapsed = time.time() - start
        print(f"{model_name:35s}  {elapsed:.1f}s  ERROR: {e}")

async def main():
    for m in ["gemma-4-31b-it", "gemini-2.5-flash", "gemini-2.0-flash-lite", "gemini-3.1-flash-lite-preview"]:
        await test_model(m)

asyncio.run(main())
