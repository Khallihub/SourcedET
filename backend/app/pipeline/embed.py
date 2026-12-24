"""Text similarity. Owned by Role 2.

BASELINE: character n-gram TF-IDF. Works on Ethiopic and Latin script with zero setup,
but it can NOT match an Amharic article to an English one (different scripts).

TODO(Role 2, hour 1): bake-off a multilingual embedding model and swap it in behind
`similarity_matrix`. Measure the gain with `python -m evals.eval_cluster` and write
the before/after numbers into docs/ai-log.md.
"""

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity


def similarity_matrix(texts: list[str]) -> np.ndarray:
    """Square matrix of pairwise similarities in [0, 1]."""
    if not texts:
        return np.zeros((0, 0))
    vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), min_df=1, sublinear_tf=True)
    matrix = vec.fit_transform(texts)
    return cosine_similarity(matrix)
