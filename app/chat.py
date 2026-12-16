"""Option C chatbot: embedding router + query shaper + memory + RAG-with-history.

Usage:
    py app/chat.py            # normal
    py app/chat.py -v         # verbose: route, decision, chunks, tokens, checks
"""

import argparse
import sys
from datetime import datetime
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = APP_DIR.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.config import HISTORY_WINDOW_TURNS
from app.memory import Memory, Turn
from app.query_shaper import shape
from app.router import Router
from app.generate_v2 import answer_question_v2, reply_meta
from src.generate import load_resources, format_answer
from src.config import LLM_MODEL, TOP_K


BANNER = (
    "\n"
    "============================================================\n"
    "  Réglo — Assistant réglementation Université Paris-Saclay\n"
    "  (Option C: router + history)   /help   /quit\n"
    "============================================================\n"
)

HELP_TEXT = """
Commandes:
  /help              Afficher cette aide
  /quit, /exit, /q   Quitter
  /verbose           Activer/désactiver le mode verbose
  /history           Voir l'historique
  /reset             Effacer l'historique
"""

LANG_HINTS = {
    "fr": {
        "words": {
            "bonjour", "salut", "coucou", "bonsoir", "merci", "oui", "non",
            "au", "revoir", "à", "plus", "bonne", "journée", "soirée",
            "comment", "va", "très", "bien", "parfait", "accord",
            "ça", "ca", "svp", "stp",
        },
        "chars": "àâäéèêëîïôöùûüçœ",
    },
    "en": {
        "words": {
            "hello", "hi", "hey", "thanks", "thank", "you", "bye", "goodbye",
            "good", "day", "how", "are", "ok", "great", "welcome", "fine",
            "well", "what", "about", "ur", "your", "please", "u", "did",
            "pass", "nice", "right", "sure",
        },
        "chars": "",
    },
    "es": {
        "words": {
            "hola", "gracias", "buenos", "días", "buenas", "tardes", "noches",
            "adiós", "cómo", "estás", "bien", "qué", "tal", "por", "favor",
            "perfecto", "genial", "vale",
        },
        "chars": "ñ¿¡áéíóú",
    },
    "de": {
        "words": {
            "hallo", "danke", "tschüss", "guten", "morgen", "tag", "abend",
            "wie", "geht", "bitte", "auf", "wiedersehen", "toll",
        },
        "chars": "äöüß",
    },
    "it": {
        "words": {
            "ciao", "grazie", "buongiorno", "buonasera", "arrivederci",
            "come", "stai", "bene", "per", "favore", "perfetto",
        },
        "chars": "",
    },
}

CANNED = {
    "fr": {
        "greeting": "Bonjour ! Posez-moi une question sur la réglementation "
                    "de l'Université Paris-Saclay.",
        "thanks":   "Avec plaisir. Autre chose ?",
        "ok":       "Parfait. Autre chose ?",
        "bye":      "Au revoir et bonne journée !",
        "default":  "Posez-moi une question sur la réglementation de "
                    "l'Université Paris-Saclay.",
    },
    "en": {
        "greeting": "Hello! Ask me a question about Université Paris-Saclay "
                    "regulations.",
        "thanks":   "You're welcome. Anything else?",
        "ok":       "Great. Anything else?",
        "bye":      "Goodbye and have a good day!",
        "default":  "Ask me a question about Université Paris-Saclay regulations.",
    },
    "es": {
        "greeting": "¡Hola! Hazme una pregunta sobre la normativa de la "
                    "Université Paris-Saclay.",
        "thanks":   "De nada. ¿Algo más?",
        "ok":       "Perfecto. ¿Algo más?",
        "bye":      "¡Adiós y que tengas un buen día!",
        "default":  "Hazme una pregunta sobre la normativa de la "
                    "Université Paris-Saclay.",
    },
    "de": {
        "greeting": "Hallo! Stell mir eine Frage zur Regelung der "
                    "Université Paris-Saclay.",
        "thanks":   "Gern geschehen. Noch etwas?",
        "ok":       "Super. Noch etwas?",
        "bye":      "Auf Wiedersehen und einen schönen Tag!",
        "default":  "Stell mir eine Frage zur Regelung der Université Paris-Saclay.",
    },
    "it": {
        "greeting": "Ciao! Fammi una domanda sul regolamento dell'Université "
                    "Paris-Saclay.",
        "thanks":   "Prego. Altro?",
        "ok":       "Perfetto. Altro?",
        "bye":      "Arrivederci e buona giornata!",
        "default":  "Fammi una domanda sul regolamento dell'Université Paris-Saclay.",
    },
}

THANKS_WORDS = ("merci", "thanks", "thank you", "gracias", "danke", "grazie")
BYE_WORDS = ("au revoir", "à plus", "bye", "bonne journée", "goodbye",
             "adiós", "tschüss", "arrivederci", "auf wiedersehen")
OK_WORDS = ("ok", "d'accord", "parfait", "très bien", "great",
            "perfect", "perfecto", "perfetto")


def detect_language(text):
    """Best-effort language detection for short chat messages.
    Returns one of: fr, en, es, de, it. Defaults to 'fr' if no signal."""
    if not text:
        return "fr"
    t = text.lower().strip()
    words = set(
        t.replace("?", " ").replace("!", " ").replace(".", " ")
         .replace(",", " ").replace("'", " ").split()
    )
    scores = {}
    for lang, hints in LANG_HINTS.items():
        s = 2 * len(words & hints["words"])
        if hints["chars"]:
            for ch in hints["chars"]:
                if ch in t:
                    s += 1
        scores[lang] = s
    best = max(scores, key=scores.get)
    return best if scores[best] > 0 else "fr"


def pick_canned_reply(message):
    lang = detect_language(message)
    bucket = CANNED.get(lang, CANNED["fr"])
    q = message.lower().strip()
    if any(w in q for w in BYE_WORDS):
        return bucket["bye"]
    if any(w in q for w in THANKS_WORDS):
        return bucket["thanks"]
    if any(w in q for w in OK_WORDS):
        return bucket["ok"]
    return bucket["greeting"]


class Chatbot:
    def __init__(self, verbose=False, res=None):
        self.res = res if res is not None else load_resources()
        self.router = Router(embedder=self.res["embedder"])
        self.memory = Memory(window=HISTORY_WINDOW_TURNS)
        self.verbose = verbose

    def _rag_history(self):
        """Only turns that were real RAG answers — chat/meta turns are noise
        for the answer prompt and for follow-up gluing."""
        return self.memory.rag_history()

    def handle_command(self, line):
        parts = line.strip().split(maxsplit=1)
        name = parts[0].lower()
        if name in ("/quit", "/exit", "/q"):
            return False
        if name == "/help":
            print(HELP_TEXT)
        elif name == "/verbose":
            self.verbose = not self.verbose
            print(f"Verbose: {'ON' if self.verbose else 'OFF'}")
        elif name == "/history":
            self.print_history()
        elif name == "/reset":
            self.memory.clear()
            print("Historique effacé.")
        else:
            print(f"Commande inconnue: {name}. Tapez /help.")
        return True

    def print_history(self):
        if not self.memory.turns:
            print("(historique vide)")
            return
        for i, t in enumerate(self.memory.turns, 1):
            print(f"{i}. [{t.timestamp}] route={t.route}  {t.question}")
            preview = t.answer[:150] + ("..." if len(t.answer) > 150 else "")
            print(f"   → {preview}")
            if t.shaped_query and t.shaped_query != t.question:
                print(f"   (shaped_query: {t.shaped_query})")
            if t.cited_chunk_ids:
                print(f"   chunks: {', '.join(t.cited_chunk_ids)}")

    def ask(self, message):
        rag_hist = self._rag_history()
        r = self.router.classify(message, has_history=bool(rag_hist))
        route = r["route"]
        decision = shape(route, message, rag_hist)

        result = {
            "message": message,
            "router": r,
            "route": route,
            "decision": decision,
        }

        if decision.action == "chat_reply":
            result["kind"] = "chat"
            result["reply"] = pick_canned_reply(message)
            return result

        if decision.action == "meta_reply":
            if not rag_hist:
                # No previous RAG answer to refer to — behave like chat
                result["kind"] = "chat"
                result["reply"] = CANNED["default"]
                return result
            result["kind"] = "meta"
            print("  (reformulation…)", flush=True)
            result["reply"] = reply_meta(message, rag_hist)
            return result

        # retrieve_and_answer
        result["kind"] = "rag"
        print("  (recherche dans les documents…)", flush=True)
        result["record"] = answer_question_v2(
            retrieval_query=decision.shaped_query,
            message=message,
            res=self.res,
            history=rag_hist,
        )
        return result

    def print_result(self, result):
        r = result["router"]
        print()
        if self.verbose:
            print(
                f"  [route={result['route']}  score={r['score']:.3f}  "
                f"margin={r['margin']:.3f}  fallback={r['fallback_used']}  "
                f"demoted={r['demoted']}]"
            )
            d = result["decision"]
            if d.shaped_query and d.shaped_query != result["message"]:
                print(f"  [shaped_query={d.shaped_query!r}]")
            print()

        kind = result["kind"]
        if kind == "chat":
            print(result["reply"])
        elif kind == "meta":
            print(result["reply"]["answer"])
            if self.verbose:
                print(f"  (meta latency: {result['reply']['latency_s']} s)")
        else:
            record = result["record"]
            print(format_answer(record, self.res))
            if self.verbose:
                print()
                print("Chunks récupérés:")
                for c in record["candidates"][:TOP_K]:
                    print(f"  {c['rank']}. {c['chunk_id']} ({c['score']:.2f})")
                print(f"Tokens: {record['tokens']}   Latence: {record['latency_s']} s")
                print(f"Checks: {record['checks']}")

    def record_turn(self, result):
        kind = result["kind"]
        if kind == "chat":
            answer = result["reply"]
            cited = []
        elif kind == "meta":
            answer = result["reply"]["answer"]
            cited = []
        else:
            parsed = result["record"]["parsed"]
            answer = parsed["answer"]
            cited = [parsed["chunk_id"]] if parsed["chunk_id"] else []

        self.memory.append(Turn(
            question=result["message"],
            route=result["route"],
            shaped_query=result["decision"].shaped_query or "",
            answer=answer,
            cited_chunk_ids=cited,
            timestamp=datetime.now().strftime("%H:%M:%S"),
        ))

    def run(self):
        print(BANNER)
        print(f"Modèle: {LLM_MODEL}  |  Top-{TOP_K} passages  |  "
              f"Verbose: {'ON' if self.verbose else 'OFF'}")
        print("Tapez /help.\n")

        while True:
            try:
                line = input("Vous > ").strip()
            except (EOFError, KeyboardInterrupt):
                print("\nAu revoir.")
                break
            if not line:
                continue
            if line.startswith("/"):
                if not self.handle_command(line):
                    print("Au revoir.")
                    break
                continue

            try:
                result = self.ask(line)
            except KeyboardInterrupt:
                print("\n(interrompu)")
                continue
            except Exception as e:
                print(f"Erreur: {e}", file=sys.stderr)
                continue

            self.print_result(result)
            self.record_turn(result)
            print()


def main():
    parser = argparse.ArgumentParser(description="Réglo Option C chatbot")
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args()
    Chatbot(verbose=args.verbose).run()


if __name__ == "__main__":
    main()