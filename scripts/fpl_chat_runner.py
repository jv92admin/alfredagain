"""
Non-interactive FPL conversation runner for UX testing.

Usage:
    python scripts/fpl_chat_runner.py

Runs predefined multi-turn conversations against live Supabase,
logs prompts, and prints results for inspection.
"""

import asyncio
import sys
import os
import time

# Enable prompt logging
os.environ["ALFRED_LOG_PROMPTS"] = "1"

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import alfred_fpl  # noqa: F401 — triggers domain registration

from alfred.graph.workflow import run_alfred
from alfred.memory.conversation import initialize_conversation


TEST_CONVERSATIONS = {
    "test1_squad": {
        "name": "Test 1: Quick Squad View",
        "turns": [
            "show my squad",
        ],
    },
    "test2_scout_watchlist": {
        "name": "Test 2: Scout + Watchlist",
        "turns": [
            "show me midfielders under 8m",
            "watch the top 3",
        ],
    },
    "test3_captain": {
        "name": "Test 3: Captain Data View",
        "turns": [
            "who should I consider for captain this week?",
            "show me Haaland vs Salah stats",
        ],
    },
    "test4_transfers": {
        "name": "Test 4: Transfer Planning",
        "turns": [
            "show my squad",
            "who are the cheapest performing forwards?",
            "plan a transfer: sell my worst forward, buy the best option",
        ],
    },
    "test5_league": {
        "name": "Test 5: League Rivalry",
        "turns": [
            "show my league standings",
            "compare my squad with the league leader",
        ],
    },
}


async def run_conversation(test_id: str, test: dict, user_id: str) -> dict:
    """Run a single multi-turn conversation and return results."""
    print(f"\n{'='*60}")
    print(f"  {test['name']}")
    print(f"{'='*60}")

    conversation = initialize_conversation()
    results = []

    for i, message in enumerate(test["turns"], 1):
        print(f"\n  [Turn {i}] You: {message}")
        start = time.time()

        try:
            response, conversation = await run_alfred(
                user_message=message,
                user_id=user_id,
                conversation=conversation,
            )
            elapsed = time.time() - start

            # Truncate for display
            display = response[:500] + "..." if len(response) > 500 else response
            print(f"  [Turn {i}] Alfred ({elapsed:.1f}s): {display}")

            results.append({
                "turn": i,
                "message": message,
                "response": response,
                "elapsed": elapsed,
                "error": None,
            })

        except Exception as e:
            elapsed = time.time() - start
            print(f"  [Turn {i}] ERROR ({elapsed:.1f}s): {e}")
            import traceback
            traceback.print_exc()
            results.append({
                "turn": i,
                "message": message,
                "response": None,
                "elapsed": elapsed,
                "error": str(e),
            })

    return {"test_id": test_id, "name": test["name"], "results": results}


async def main():
    from alfred_fpl.config import fpl_settings
    user_id = fpl_settings.fpl_dev_user_id

    # Select which tests to run
    if len(sys.argv) > 1:
        test_ids = sys.argv[1:]
    else:
        test_ids = list(TEST_CONVERSATIONS.keys())

    print(f"FPL Chat Runner — {len(test_ids)} conversation(s)")
    print(f"User: {user_id[:8]}...")
    print(f"Prompt logs: prompt_logs/")

    all_results = []
    for test_id in test_ids:
        if test_id not in TEST_CONVERSATIONS:
            print(f"\nUnknown test: {test_id}")
            continue
        result = await run_conversation(test_id, TEST_CONVERSATIONS[test_id], user_id)
        all_results.append(result)

    # Summary
    print(f"\n{'='*60}")
    print(f"  SUMMARY")
    print(f"{'='*60}")
    for r in all_results:
        turns = r["results"]
        errors = sum(1 for t in turns if t["error"])
        total_time = sum(t["elapsed"] for t in turns)
        status = "PASS" if errors == 0 else f"FAIL ({errors} errors)"
        print(f"  {r['name']}: {status} ({total_time:.1f}s)")

    print(f"\nCheck prompt_logs/ for detailed LLM traces.")


if __name__ == "__main__":
    asyncio.run(main())
