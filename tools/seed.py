"""Print deterministic synthetic NDJSON or a count summary."""

from app.data import events
import collections, json, sys

if __name__ == "__main__":
    if "--jsonl" in sys.argv:
        keys = [
            "cohort",
            "ref",
            "city",
            "station",
            "channel",
            "kind",
            "at_ms",
            "amount",
            "gap",
        ]
        for sample in events():
            print(json.dumps(dict(zip(keys, sample)), ensure_ascii=False, default=str))
    else:
        counter = collections.Counter(e[5] for e in events())
        print(dict(counter))
        print("Total", sum(counter.values()))
