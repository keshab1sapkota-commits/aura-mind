import re

from ...core.vault import notes


def graph(corpus=None):
    if corpus is None:
        corpus = dict(notes())
    edges = []
    for path, body in corpus.items():
        for line, value in enumerate(body.splitlines(), 1):
            for target in re.findall(r"\[\[([^#|\]]+)", value):
                hits = [
                    p
                    for p in corpus
                    if p[:-3] == target or p.split("/")[-1][:-3] == target
                ]
                edges.append(
                    {
                        "source": path,
                        "line": line,
                        "target": hits[0] if len(hits) == 1 else None,
                    }
                )
    return edges
