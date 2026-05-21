import warnings
warnings.filterwarnings("ignore")
import google.generativeai as genai
import os, time, asyncio

key = os.environ.get("GEMINI_API_KEY", "")
genai.configure(api_key=key)

prompt = "한국 주식시장 KOSPI에서 반도체 섹터의 현재 상황을 3문장으로 분석해주세요."
model = genai.GenerativeModel("gemini-3.1-flash-lite-preview")

async def main():
    start = time.time()
    response = await model.generate_content_async(
        [prompt],
        generation_config=genai.types.GenerationConfig(
            max_output_tokens=300,
            temperature=0.5,
        ),
    )
    elapsed = time.time() - start
    print(f"Time: {elapsed:.1f}s")
    print(f"Response: {response.text}")

asyncio.run(main())
