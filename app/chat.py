"""chat.py — Interactive terminal chatbot for Réglo.

Usage:
    py chat.py                  # default: with follow-up rewriting
    py chat.py --no-rewrite     # stateless (faster, no rewrite LLM call)
    py chat.py -v               # show retrieved chunks + checks on each turn
"""

import argparse
import json
import sys
import urllib.request
from datetime import datetime

from src.generate import (
    TOP_K,
    MODEL,
    URL,
    load_resources,
    answer_question,
    format_answer,
)


BANNER = (
    "\n"
    "============================================================\n"
    "  Réglo — Assistant réglementation Université Paris-Saclay\n"
    "  Tapez votre question. /help pour l'aide, /quit pour quitter.\n"
    "============================================================\n"
)

HELP_TEXT = """
Commandes disponibles:
  /help              Afficher cette aide
  /quit, /exit, /q   Quitter
  /verbose           Activer/désactiver l'affichage des chunks récupérés
  /rewrite [on|off]  Activer/désactiver la réécriture des questions de suivi
  /history           Voir l'historique des échanges
  /reset             Effacer l'historique
"""

FOLLOWUP_STARTERS = ("et ", "and ", "pour ", "for ", "et pour ", "and for ",
                     "mais ", "but ", "sinon ", "otherwise ")
REFERENCE_WORDS = {"it", "this", "that", "they", "them", "there",
                   "ça", "cela", "celui", "celle", "ceux", "celles",
                   "celle-ci", "celui-ci", "ceux-ci"}
FOLLOWUP_MAX_WORDS = 8

REWRITE_SYSTEM = """You convert a follow-up question from a conversation into a single standalone question for a RAG system.

Rules:
1. Preserve the language of the follow-up question.
2. Preserve all named entities, dates, components, and constraints from the history.
3. Never invent information not present in the history.
4. If the follow-up is already standalone, return it unchanged.
5. Return ONLY the standalone question — no explanation, no quotes, no JSON."""


def looks_like_followup(question, history):
    if not history:
        return False
    q = question.lower().strip()
    if any(q.startswith(s) for s in FOLLOWUP_STARTERS):
        return True
    if len(q.split()) <= FOLLOWUP_MAX_WORDS:
        return True
    if any(w in q.split() for w in REFERENCE_WORDS):
        return True
    return False


def rewrite_query(question, history):
    """Use the LLM to rewrite a follow-up as a standalone question."""
    history_text = "\n".join(
        f"Q: {h['question']}\nA: {h['answer_preview']}"
        for h in history[-3:]
    )
    prompt = (
        f"Conversation:\n{history_text}\n\n"
        f"Follow-up question: {question}\n\n"
        "Standalone question:"
    )
    body = {
        "model": MODEL,
        "messages": [
            {"role": "system", "content": REWRITE_SYSTEM},
            {"role": "user", "content": prompt},
        ],
        "think": False,
        "stream": False,
        "options": {"num_ctx": 2048, "temperature": 0},
    }
    req = urllib.request.Request(
        URL,
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=120) as resp:
        data = json.load(resp)
    raw = data["message"]["content"].strip()
    line = raw.splitlines()[0].strip() if raw else ""
    return line or question


class Chatbot:
    def __init__(self, verbose=False, rewrite=True):
        self.res = load_resources()
        self.verbose = verbose
        self.rewrite_enabled = rewrite
        self.history = []

    def handle_command(self, line):
        parts = line.strip().split(maxsplit=1)
        name = parts[0].lower()
        arg = parts[1].strip().lower() if len(parts) > 1 else ""

        if name in ("/quit", "/exit", "/q"):
            return False
        if name == "/help":
            print(HELP_TEXT)
        elif name == "/verbose":
            self.verbose = not self.verbose
            print(f"Verbose: {'ON' if self.verbose else 'OFF'}")
        elif name == "/rewrite":
            if arg in ("on", "true", "1"):
                self.rewrite_enabled = True
            elif arg in ("off", "false", "0"):
                self.rewrite_enabled = False
            else:
                self.rewrite_enabled = not self.rewrite_enabled
            print(f"Réécriture des questions de suivi: "
                  f"{'ON' if self.rewrite_enabled else 'OFF'}")
        elif name == "/history":
            self.print_history()
        elif name == "/reset":
            self.history.clear()
            print("Historique effacé.")
        else:
            print(f"Commande inconnue: {name}. Tapez /help.")
        return True

    def print_history(self):
        if not self.history:
            print("(historique vide)")
            return
        for i, h in enumerate(self.history, 1):
            print(f"{i}. [{h['timestamp']}] {h['question']}")
            print(f"   → {h['answer_preview']}")
            if h["rewritten_from"]:
                print(f"   (réécrit depuis: {h['rewritten_from']})")

    def ask(self, question):
        original = question
        rewritten_from = None
        if self.rewrite_enabled and looks_like_followup(question, self.history):
            try:
                standalone = rewrite_query(question, self.history)
                if standalone and standalone != question:
                    question = standalone
                    rewritten_from = original
            except Exception as e:
                print(f"(avertissement: réécriture impossible: {e})", file=sys.stderr)
        record = answer_question(question, self.res)
        return record, question, rewritten_from

    def run(self):
        print(BANNER)
        print(f"Modèle: {MODEL}  |  Top-{TOP_K} passages  |  "
              f"Verbose: {'ON' if self.verbose else 'OFF'}  |  "
              f"Réécriture: {'ON' if self.rewrite_enabled else 'OFF'}")
        print("Tapez /help pour l'aide.\n")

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
                record, used_q, rewritten_from = self.ask(line)
            except KeyboardInterrupt:
                print("\n(interrompu)")
                continue
            except Exception as e:
                print(f"Erreur: {e}", file=sys.stderr)
                continue

            print()
            if rewritten_from:
                print(f"  ↳ question reformulée: {used_q}")
            print(format_answer(record, self.res))

            if self.verbose:
                print()
                print("Chunks récupérés:")
                for c in record["candidates"][:TOP_K]:
                    print(f"  {c['rank']}. {c['chunk_id']} ({c['score']:.2f})")
                print(f"Tokens: {record['tokens']}   Latence: {record['latency_s']} s")
                print(f"Checks: {record['checks']}")
            print()

            answer_text = record["parsed"]["answer"]
            preview = answer_text[:150] + ("..." if len(answer_text) > 150 else "")
            self.history.append({
                "question": used_q,
                "rewritten_from": rewritten_from,
                "answer_preview": preview,
                "record": record,
                "timestamp": datetime.now().strftime("%H:%M:%S"),
            })


def main():
    parser = argparse.ArgumentParser(description="Réglo terminal chatbot")
    parser.add_argument("-v", "--verbose", action="store_true",
                        help="Show retrieved chunks and checks on each turn")
    parser.add_argument("--no-rewrite", action="store_true",
                        help="Disable follow-up rewriting (default: on)")
    args = parser.parse_args()
    Chatbot(verbose=args.verbose, rewrite=not args.no_rewrite).run()


if __name__ == "__main__":
    main()