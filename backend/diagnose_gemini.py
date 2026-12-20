"""
Run from the project root (venv active):   python diagnose_gemini.py
Tells you EXACTLY why Gemini is failing.
"""
import os, sys, json
from dotenv import load_dotenv
load_dotenv(".env")

import httpx

KEY = os.getenv("GEMINI_API_KEY", "")
LLM = os.getenv("LLM_MODEL", "gemini-flash-latest")
EMB = os.getenv("EMBEDDING_MODEL", "models/gemini-embedding-001")
DIM = int(os.getenv("EMBEDDING_DIMENSIONS", "768"))
BASE = "https://generativelanguage.googleapis.com/v1beta"

def hint(status, body):
    b = body.lower()
    if status == 400 and "api key" in b: return "API key INVALID. aistudio.google.com/apikey se nayi key banao."
    if status == 403 and ("leaked" in b): return "Key LEAKED report hui hai -> Google ne disable kar di. Nayi key banao (aur kabhi GitHub/chat me mat daalo)."
    if status == 403: return "Key blocked / Generative Language API enabled nahi / region restriction. Nayi key AI Studio se banao."
    if status == 404: return "Model naam galat ya retire ho gaya. Neeche 'available models' list se naam lo."
    if status == 429: return "QUOTA / rate limit (free tier). 1-2 min ruko, ya LLM_MODEL=gemini-2.5-flash-lite try karo, ya billing enable karo."
    if status >= 500: return "Google side temporary issue. Thodi der baad retry."
    return ""

def call(name, fn):
    print(f"\n=== {name} ===")
    try:
        fn(); print("OK")
        return True
    except httpx.HTTPStatusError as e:
        r = e.response
        print(f"FAIL  HTTP {r.status_code}\n{r.text[:600]}")
        h = hint(r.status_code, r.text)
        if h: print("FIX ->", h)
    except Exception as e:
        print(f"FAIL  {type(e).__name__}: {e}")
        print("FIX -> Network/proxy/VPN/firewall issue ho sakta hai (generativelanguage.googleapis.com reachable hai?)")
    return False

if not KEY:
    sys.exit("GEMINI_API_KEY .env me nahi mila (ya .env project root me nahi hai).")
print("Key loaded:", KEY[:6] + "..." + KEY[-4:], f"(len={len(KEY)})")

models = {}
def list_models():
    r = httpx.get(f"{BASE}/models", params={"key": KEY, "pageSize": 200}, timeout=30)
    r.raise_for_status()
    for m in r.json().get("models", []):
        models[m["name"]] = m.get("supportedGenerationMethods", [])
    print("generateContent models:", [n for n,v in models.items() if "generateContent" in v and "flash" in n][:12])
    print("embedContent models   :", [n for n,v in models.items() if "embedContent" in v])
ok_key = call("1. API key + list models", list_models)

def llm_test():
    name = LLM if LLM.startswith("models/") else f"models/{LLM}"
    r = httpx.post(f"{BASE}/{name}:generateContent", params={"key": KEY}, timeout=60,
                   json={"contents":[{"parts":[{"text":"Say hi in one word"}]}]})
    r.raise_for_status()
    print("reply:", r.json()["candidates"][0]["content"]["parts"][0].get("text"))
call(f"2. LLM raw REST ({LLM})", llm_test)

def emb_test():
    name = EMB if EMB.startswith("models/") else f"models/{EMB}"
    r = httpx.post(f"{BASE}/{name}:embedContent", params={"key": KEY}, timeout=60,
                   json={"content":{"parts":[{"text":"hello"}]}, "outputDimensionality": DIM})
    r.raise_for_status()
    print("embedding dim:", len(r.json()["embedding"]["values"]))
call(f"3. Embeddings raw REST ({EMB})", emb_test)

def lc_test():
    from langchain_google_genai import ChatGoogleGenerativeAI, GoogleGenerativeAIEmbeddings
    llm = ChatGoogleGenerativeAI(model=LLM, google_api_key=KEY, transport="rest", max_retries=1)
    out = llm.invoke("Say hi in one word")
    print("content type:", type(out.content).__name__, "->", repr(out.content)[:150])
    e = GoogleGenerativeAIEmbeddings(model=EMB, google_api_key=KEY, transport="rest")
    v = e.embed_query("hello", output_dimensionality=DIM)
    print("langchain embedding dim:", len(v))
call("4. Through LangChain (same as your app)", lc_test)

def pc_test():
    from pinecone import Pinecone
    pc = Pinecone(api_key=os.getenv("PINECONE_API_KEY"))
    name = os.getenv("PINECONE_INDEX_NAME")
    d = pc.describe_index(name)
    print("index:", name, "dimension:", d.dimension, "metric:", d.metric)
    if d.dimension != DIM:
        print(f"MISMATCH -> index {d.dimension} vs EMBEDDING_DIMENSIONS {DIM}")
call("5. Pinecone index dimension", pc_test)
