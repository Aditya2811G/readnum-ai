"""
Review the draft questions one at a time. Usage: python -m evaluation.review

Each item shows the question, the answer and the passage it is labelled with.
Progress is saved after every keypress, so you can stop and continue later.
"""

import textwrap

from evaluation.corpus_loader import load_chunks
from evaluation.dataset_loader import is_relevant, load_questions, save_questions

HELP = "[a]ccept  [e]dit question  [r]eject  [s]kip  [q]uit"


def main() -> None:
    chunks = load_chunks()
    items = load_questions()
    drafts = [q for q in items if q["status"] == "draft"]
    print(f"{len(items) - len(drafts)} of {len(items)} already reviewed.")

    for position, item in enumerate(drafts, start=1):
        passage = next(
            c["text"]
            for c in chunks[item["doc"]]
            if c["page"] == item["page"] and is_relevant(c["text"], item["evidence"])
        )
        print("\n" + "=" * 78)
        print(f"{position}/{len(drafts)}  {item['id']}  ({item['style']})")
        print(f"Source:   {item['doc']}, page {item['page']}")
        print("\n" + textwrap.fill(passage, 78))
        print(f"\nQuestion: {item['question']}")
        print(f"Answer:   {item['answer']}")
        print("Evidence: " + " | ".join(item["evidence"]))
        print("\nIs the question clear, and does the passage really answer it?")

        choice = ""
        while choice not in ("a", "e", "r", "s", "q"):
            choice = input(f"{HELP} > ").strip().lower()[:1]
        if choice == "q":
            break
        if choice == "s":
            continue
        if choice == "e":
            new_text = input("New question: ").strip()
            if not new_text:
                print("Nothing typed, left as a draft.")
                continue
            item["question"] = new_text
        item["status"] = "rejected" if choice == "r" else "accepted"
        save_questions(items)

    left = sum(q["status"] == "draft" for q in items)
    print(f"\n{left} drafts left. Run the evaluation again to refresh the results.")


if __name__ == "__main__":
    main()
