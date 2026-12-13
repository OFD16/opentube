from statistics import median


def measure(rows):
    for target in rows:
        age = target["age"] = (
            target["captured"] // 1000 - target["published"] if target["published"] else None
        )
        target.update(score=None, baseline=None, n=0)
        if not age or age < 0 or target["views"] is None:
            continue
        candidates = []
        for item in rows:
            if (
                item["id"] == target["id"]
                or item["format"] != target["format"]
                or not item["published"]
            ):
                continue
            choices = [
                (abs(t // 1000 - item["published"] - age), v)
                for t, v in item["points"]
                if v is not None
            ]
            if choices:
                delta, value = min(choices, key=lambda pair: pair[0])
                if delta <= age * 0.2:
                    candidates.append((delta, value))
        values = [v for _, v in sorted(candidates, key=lambda pair: pair[0])[:20]]
        target["n"] = len(values)
        if len(values) >= 5:
            base = target["baseline"] = median(values)
            if base:
                target["score"] = target["views"] / base
    return rows
