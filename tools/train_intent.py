"""Rebuild the bundled bilingual model on a CPU. No download, random seed or server."""
from pathlib import Path
from operator import mul
import argparse
from collections import Counter
import json
import math
import os
import sys

ROOT = Path(__file__).resolve().parents[1]
if not __package__:
    sys.path.insert(0, str(ROOT))

from pinwitness import intent as m


def dataset():
    rows = m.samples()
    if (len(set(x[0] for x in rows)) != len(rows)
            or set(t for _, t, _ in rows) != set(m.LABELS)
            or len(set(Counter((t, lang) for _, t, lang in rows).values())) != 1):
        raise ValueError("Require distinct and balanced examples")
    for text, _, language in rows:
        if (m.validate(text) != text or bool(m.HAN.search(text)) != (language == "zh")
                or " -> " in text):
            raise ValueError(f"Check training sample {text!r}")
    keys = [m.concepts(m.focus(text)) for text, _, _ in rows]
    vectors = [m.features(text, t) for (text, _, _), t in zip(rows, keys)]
    return rows, keys, vectors


def gram(vectors):
    n = len(vectors)
    matrix = [[0.] * n for _ in vectors]
    for i, a in enumerate(vectors):
        for j in range(i+1):
            matrix[i][j] = matrix[j][i] = m.kernel(a, vectors[j])
    return matrix


def dot(x, y):
    return sum(map(mul, x, y))


def conjugate_gradient(matrix, labels):
    """Solve the regularized positive definite system for one centered target."""
    answer = [0.] * len(labels)
    residual = direction = labels
    rr = dot(residual, residual)
    for _ in range(300):
        update = [dot(row, direction) + m.RIDGE * d for row, d in zip(matrix, direction)]
        alpha = rr / dot(direction, update)
        answer = [x + alpha * d for x, d in zip(answer, direction)]
        residual = [r - alpha * u for r, u in zip(residual, update)]
        new = dot(residual, residual)
        if new < 1e-22:
            return answer
        direction = [r + (new/rr) * d for r, d in zip(residual, direction)]
        rr = new
    raise ArithmeticError("Solver did not converge")


def train(data, matrix, accelerated=False):
    targets = [[(topic == label) - 1/len(m.LABELS) for topic in m.LABELS] for _, label, _ in data]
    if accelerated:
        # Optional training acceleration. Deployed inference never imports numpy.
        import numpy as np
        result = np.linalg.solve(np.asarray(matrix) + m.RIDGE * np.eye(len(data)), targets).tolist()
    else:
        result = zip(*(conjugate_gradient(matrix, list(y)) for y in zip(*targets)))
    return [[round(v*m.SCALE) for v in row] for row in result]


def crosscheck(rows, matrix):
    # Hold bilingual pairs together. Evaluate on training material separately from blind runs.
    counts = Counter()
    for fold in range(8):
        train_ids = [i for i in range(len(rows)) if i // 2 % 8 != fold]
        valid_ids = [i for i in range(len(rows)) if i // 2 % 8 == fold]
        reduced = [[matrix[i][j] for j in train_ids] for i in train_ids]
        weights = train([rows[i] for i in train_ids], reduced, True)
        for i in valid_ids:
            sims = [matrix[i][j] for j in train_ids]
            scores = [dot(sims, w)/m.SCALE for w in zip(*weights)]
            text = rows[i][0]
            chosen, _, _ = m.resolve(text, m.features(text)[0], scores)
            counts[rows[i][1]] += chosen == rows[i][1]
    print("Paired eight-fold development check", sum(counts.values()), "/", len(rows), dict(counts))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, help="Write new model to an unused JSON path. Default: verify only")
    p.add_argument("--numpy", action="store_true", help="Use optional numpy for faster fitting")
    p.add_argument("--folds", action="store_true", help="Also check eight folds using numpy")
    args = p.parse_args()
    if args.out and (args.out.exists() or args.out.suffix != ".json"):
        p.error("Use a new file ending in .json")
    for k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "VECLIB_MAXIMUM_THREADS", "MKL_NUM_THREADS"):
        os.environ[k] = "1"
    rows, keys, vecs = dataset()
    matrix = gram(vecs)
    weights = train(rows, matrix, args.numpy)
    for i, row in enumerate(matrix):
        for topic, w in zip(m.LABELS, zip(*weights)):
            target = (rows[i][1] == topic) - 1/len(m.LABELS)
            approx = (dot(row, w) + m.RIDGE*w[i]) / m.SCALE
            if not math.isclose(target, approx, abs_tol=0.0001):
                raise ValueError(f"Poor fit of the linear system at {i}/{topic}")
    doc = dict(labels=m.LABELS, scale=m.SCALE, inputs=m.source_hashes(), features=keys,
               conditions=m.example_conditions(rows), focused=m.focused_examples(rows), weights=weights)
    payload = (json.dumps(doc, separators=(",", ":"), ensure_ascii=False) + "\n").encode("utf-8")
    if args.out:
        with args.out.open("xb") as f:
            f.write(payload)
    elif m.read("intent.json") != payload:
        raise ValueError("Refitted model differs from the bundled model")
    print(len(rows), "examples,", len(m.LABELS), "classes,", "new file" if args.out else "byte-exact refit")
    if args.folds:
        crosscheck(rows, matrix)


if __name__ == "__main__":
    main()
