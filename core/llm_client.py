import requests

OLLAMA_URL = "http://localhost:11434/api/generate"
MODEL = "llama3.1:8b"

def call_llm(prompt: str, max_tokens: int = 500, timeout: int = 120) -> str:
    try:
        res = requests.post(OLLAMA_URL, json={
            "model": MODEL,
            "prompt": prompt,
            "stream": False,
            "options": {
                "temperature": 0.1,
                "num_predict": max_tokens
            }
        }, timeout=120)

        res.raise_for_status()
        return res.json().get("response", "").strip()

    except requests.exceptions.Timeout:
        return "ERREUR: Le modèle LLM a mis trop de temps à répondre."
    except Exception as e:
        return f"ERREUR LLM: {str(e)}"