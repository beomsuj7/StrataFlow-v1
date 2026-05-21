import google.generativeai as genai
import os

genai.configure(api_key=os.environ.get("GEMINI_API_KEY", ""))
for m in genai.list_models():
    methods = m.supported_generation_methods
    if "generateContent" in methods:
        dn = getattr(m, "display_name", "")
        print(f"{m.name:50s}  {dn}")
