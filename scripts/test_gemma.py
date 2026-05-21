import google.generativeai as genai
import os
import asyncio

genai.configure(api_key=os.environ.get("GEMINI_API_KEY", ""))
model = genai.GenerativeModel("gemma-4-31b-it")

async def test():
    response = await model.generate_content_async(
        ["한국 주식시장에 대해 한 문장으로 설명해줘."],
        generation_config=genai.types.GenerationConfig(
            max_output_tokens=100,
            temperature=0.7,
        ),
    )
    print("OK:", response.text[:200])

asyncio.run(test())
