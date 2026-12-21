def run(payload):
    samples = [r["value"] for r in payload["samples"] if r["quality"] == "good" and r["value"] is not None]
    return {
        "count": len(samples),
        "mean": sum(samples) / len(samples) if samples else None,
        "maximum": max(samples) if samples else None,
    }
