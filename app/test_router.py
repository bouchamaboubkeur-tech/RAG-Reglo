"""Tuning test suite for the embedding router.

Runs ~30 labeled messages, prints per-message pass/fail, overall accuracy,
and (optionally) a small grid search over floor × margin.

Usage:
    py app/test_router.py
    py app/test_router.py --grid
    py app/test_router.py --floor 0.60 --margin 0.08
"""

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.router import Router

# (message, has_history, expected_route)
TEST_CASES = [
    # chat
    ("bonjour", False, "chat"),
    ("salut", False, "chat"),
    ("coucou", False, "chat"),
    ("merci", False, "chat"),
    ("ok merci", False, "chat"),
    ("au revoir", False, "chat"),
    ("bjr", False, "chat"),
    ("ça va ?", False, "chat"),
    # meta
    ("tu peux répéter ?", True, "meta"),
    ("plus court", True, "meta"),
    ("en anglais", True, "meta"),
    ("reformule", True, "meta"),
    ("je n'ai pas compris", True, "meta"),
    ("donne-moi un exemple", True, "meta"),
    # follow_up
    ("et pour les master ?", True, "follow_up"),
    ("et les L3 ?", True, "follow_up"),
    ("celui-là aussi ?", True, "follow_up"),
    ("et sinon ?", True, "follow_up"),
    ("ça s'applique aux étrangers ?", True, "follow_up"),
    ("et en cas de maladie ?", True, "follow_up"),
    # follow_up with no history → demoted to research
    ("et pour les master ?", False, "research"),
    ("celui-là aussi ?", False, "research"),
    # research
    ("quelle est la date de soutenance ?", False, "research"),
    ("combien de crédits pour valider ?", False, "research"),
    ("quel est le règlement des absences ?", False, "research"),
    ("comment fonctionne le contrôle continu ?", False, "research"),
    ("quelles sont les sanctions en cas de fraude ?", False, "research"),
    ("bonjour, quelle est la date de soutenance ?", False, "research"),
    ("salut, combien de crédits pour valider ?", False, "research"),
    ("what is the thesis defense date ?", False, "research"),
    ("how many credits to pass the master ?", False, "research"),
]


def run_suite(router, verbose=True):
    passed = 0
    failures = []
    for msg, has_hist, expected in TEST_CASES:
        r = router.classify(msg, has_history=has_hist)
        ok = r["route"] == expected
        passed += int(ok)
        if verbose:
            status = "PASS" if ok else "FAIL"
            print(f"[{status}] {msg!r}  (has_history={has_hist})")
            print(f"        expected={expected}  got={r['route']}  "
                  f"score={r['score']:.3f}  margin={r['margin']:.3f}  "
                  f"fallback={r['fallback_used']}  demoted={r['demoted']}")
            if not ok:
                print(f"        top2={r['top2']}")
                failures.append((msg, has_hist, expected, r))
    acc = passed / len(TEST_CASES)
    if verbose:
        print(f"\n{passed}/{len(TEST_CASES)} passed ({100*acc:.1f}%)")
    return acc, failures


def grid_search(router):
    floors = [0.45, 0.50, 0.55, 0.60, 0.65, 0.70]
    margins = [0.02, 0.05, 0.08, 0.10, 0.12, 0.15]
    results = []
    for f in floors:
        for m in margins:
            router.floor = f
            router.margin = m
            acc, _ = run_suite(router, verbose=False)
            results.append((acc, f, m))
    results.sort(key=lambda x: (-x[0], x[1], x[2]))
    print("\nTop 10 (accuracy, floor, margin):")
    for acc, f, m in results[:10]:
        print(f"  acc={acc*100:5.1f}%  floor={f:.2f}  margin={m:.2f}")
    return results[0]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--floor", type=float, default=None)
    parser.add_argument("--margin", type=float, default=None)
    parser.add_argument("--grid", action="store_true")
    args = parser.parse_args()

    router = Router()
    if args.floor is not None:
        router.floor = args.floor
    if args.margin is not None:
        router.margin = args.margin

    print(f"Router: model={router.model_name}  "
          f"floor={router.floor}  margin={router.margin}\n")
    run_suite(router, verbose=True)

    if args.grid:
        grid_search(router)


if __name__ == "__main__":
    main()