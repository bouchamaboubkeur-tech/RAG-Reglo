"""Step 1: check that Qwen3 8B runs locally through Ollama."""
import json
import urllib.request

MODEL = "qwen3:8b"
URL = "http://localhost:11434/api/chat"
# Invented passage, only for this test. Not a real Paris-Saclay rule.
PASSAGE = "Article X : L'étudiant absent doit fournir un justificatif sous 5 jours."
QUESTIONS = [
    "Sous combien de jours dois-je justifier une absence ?",  # answer is in the passage
    "Combien coûte une réinscription ?",                      # answer is not there
]

for question in QUESTIONS:
    prompt = (f"Réponds uniquement à partir du passage. Si la réponse n'y est pas, "
              f"écris NON TROUVÉ.\n\nPassage : {PASSAGE}\n\nQuestion : {question}")
    body = {
        "model": MODEL,
        "messages": [{"role": "user", "content": prompt}],
        "think": False,
        "stream": False,
        "options": {"num_ctx": 8192, "temperature": 0},
    }
    request = urllib.request.Request(URL, data=json.dumps(body).encode("utf-8"),
                                     headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=600) as response:
        data = json.load(response)

    message = data["message"]
    speed = data["eval_count"] / (data["eval_duration"] / 1e9)
    print("Q:", question)
    print("A:", message["content"])
    print("thinking returned:", bool(message.get("thinking")) or "<think>" in message["content"])
    print(f"speed: {speed:.1f} tokens/s\n")
