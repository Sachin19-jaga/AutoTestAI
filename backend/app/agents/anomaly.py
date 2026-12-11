import json

import numpy as np

EULER = 0.5772156649


def _c(n):
    """Average path length of an unsuccessful search in a binary search tree."""
    if n <= 1:
        return 0.0
    if n == 2:
        return 1.0
    return 2.0 * (np.log(n - 1) + EULER) - 2.0 * (n - 1) / n


class _Tree:
    def __init__(self, X, rng, max_depth):
        self.root = self._build(X, rng, 0, max_depth)

    def _build(self, X, rng, depth, max_depth):
        n = len(X)
        if depth >= max_depth or n <= 1:
            return ("leaf", n)
        cols = np.flatnonzero(X.max(axis=0) - X.min(axis=0) > 0)
        if len(cols) == 0:
            return ("leaf", n)
        f = int(rng.choice(cols))
        split = rng.uniform(X[:, f].min(), X[:, f].max())
        mask = X[:, f] < split
        return ("node", f, split,
                self._build(X[mask], rng, depth + 1, max_depth),
                self._build(X[~mask], rng, depth + 1, max_depth))

    def path_length(self, x):
        node, depth = self.root, 0
        while node[0] == "node":
            _, f, split, left, right = node
            node = left if x[f] < split else right
            depth += 1
        return depth + _c(node[1])


class IsolationForest:
    def __init__(self, n_estimators=200, max_samples=256,
                 contamination=0.05, random_state=42):
        self.n_estimators = n_estimators
        self.max_samples = max_samples
        self.contamination = contamination
        self.random_state = random_state

    def fit(self, X):
        X = np.asarray(X, dtype=float)
        rng = np.random.default_rng(self.random_state)
        self.psi = min(self.max_samples, len(X))
        max_depth = int(np.ceil(np.log2(max(self.psi, 2))))
        self.trees = [
            _Tree(X[rng.choice(len(X), self.psi, replace=False)], rng, max_depth)
            for _ in range(self.n_estimators)]
        self.threshold = np.quantile(self.score_samples(X), 1 - self.contamination)
        return self

    def score_samples(self, X):
        """Anomaly score in (0, 1); higher means more anomalous."""
        X = np.asarray(X, dtype=float)
        norm = _c(self.psi)
        return np.array([
            2.0 ** (-np.mean([t.path_length(x) for t in self.trees]) / norm)
            for x in X])

    def predict(self, X):
        return np.where(self.score_samples(X) > self.threshold, -1, 1)


def rows(r):
    body = r.response_body
    size = len(json.dumps(body, default=str))
    keys = len(body) if isinstance(body, (dict, list)) else 0
    status = (r.actual_status or 0) // 100
    return [[t, size, keys, status] for t in (r.timings_ms or [r.response_time_ms])]


def train(baseline, contamination=0.05):
    data = {}
    for r in baseline:
        data.setdefault(r.endpoint, []).extend(rows(r))
    return {ep: IsolationForest(n_estimators=200, contamination=contamination,
                                random_state=42).fit(np.array(X))
            for ep, X in data.items() if len(X) >= 20}


def score(models, results):
    flagged = {}
    for r in results:
        m = models.get(r.endpoint)
        if not m or r.error:
            continue
        X = np.array(rows(r))
        if (m.predict(X) == -1).any():
            flagged[r.test_id] = round(float(m.score_samples(X).max()), 3)
    return flagged