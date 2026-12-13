import re


def similarity(text, chunks, n=5):
    def tokens(value):
        return re.findall(r"\w+", value.casefold())
    def grams(words):
        return {tuple(words[i:i+n]) for i in range(max(0, len(words)-n+1))}
    words = tokens(text)
    target = grams(words)
    matches = []
    covered = set()
    for chunk in chunks:
        overlap = target & grams(tokens(chunk.text))
        if overlap:
            covered.update(overlap)
            matches.append({"evidence_id": chunk.id, "locator": chunk.locator,
                            "matched_ngrams": len(overlap), "sample": " ".join(sorted(overlap)[0])})
    return {"method": f"{n}-gram", "ratio": len(covered) / len(target) if target else 0,
            "matches": matches, "scope": "Hanya dibandingkan dengan dokumen unggahan; bukan skor plagiarisme internet."}
