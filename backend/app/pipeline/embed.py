"""Turn text into vectors, so the same event can be found across Amharic and English.

"onnx"  multilingual-e5-small run locally with onnxruntime: no GPU, no API cost.
        Raw vectors of two Amharic items look alike just because both are Amharic, which hid
        real Amharic-English matches. We subtract each language's average vector ("centre"),
        measured once by evals/build_centres.py, so what remains is the subject.
"hash"  character n-grams. No download, but it cannot link Amharic to English.
        Used by the tests, and as the baseline in evals.
"""

import logging
from functools import cached_property, lru_cache
from pathlib import Path

import numpy as np

from app.config import get_settings
from app.db import session

log = logging.getLogger("zena.embed")
MAX_TOKENS = 256
CENTRES = Path(__file__).with_name("centres.npz")


def _unit(vectors: np.ndarray) -> np.ndarray:
    return (vectors / np.linalg.norm(vectors, axis=1, keepdims=True)).astype(np.float32)


class HashEmbedder:
    name = "hash-512"

    def __init__(self) -> None:
        from sklearn.feature_extraction.text import HashingVectorizer

        self.vec = HashingVectorizer(
            analyzer="char_wb", ngram_range=(3, 5), n_features=512, alternate_sign=False
        )

    def embed(self, texts: list[str], langs: list[str]) -> np.ndarray:
        return self.vec.transform(texts).toarray().astype(np.float32)


class E5Embedder:
    name = "e5-small-centred-1"  # change this when the centres change: items get re-embedded

    def __init__(self, folder: Path) -> None:
        import onnxruntime as ort
        from tokenizers import Tokenizer

        self.tokenizer = Tokenizer.from_file(str(folder / "tokenizer.json"))
        self.tokenizer.enable_truncation(MAX_TOKENS)
        self.tokenizer.enable_padding()
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 2  # leave CPU for the API in the same container
        self.model = ort.InferenceSession(str(folder / "onnx" / "model_int8.onnx"), opts)
        self.inputs = {i.name for i in self.model.get_inputs()}

    @cached_property
    def centres(self) -> dict[str, np.ndarray]:
        saved = np.load(CENTRES)
        am, en = saved["am"], saved["en"]
        return {"am": am, "en": en, "mixed": (am + en) / 2}

    def embed(self, texts: list[str], langs: list[str]) -> np.ndarray:
        raw = self.raw(texts)
        return _unit(raw - np.stack([self.centres[lang] for lang in langs]))

    def raw(self, texts: list[str], batch: int = 16) -> np.ndarray:
        out = []
        for start in range(0, len(texts), batch):
            enc = self.tokenizer.encode_batch(
                ["query: " + t for t in texts[start : start + batch]]
            )
            ids = np.array([e.ids for e in enc], dtype=np.int64)
            mask = np.array([e.attention_mask for e in enc], dtype=np.int64)
            feed = {
                "input_ids": ids,
                "attention_mask": mask,
                "token_type_ids": np.zeros_like(ids),
            }
            hidden = self.model.run(
                ["last_hidden_state"], {k: v for k, v in feed.items() if k in self.inputs}
            )[0]
            m = mask[..., None]
            out.append(_unit((hidden * m).sum(1) / m.sum(1)))
        return np.vstack(out)


@lru_cache
def get_embedder() -> HashEmbedder | E5Embedder:
    s = get_settings()
    if s.embedder == "hash":
        return HashEmbedder()
    return E5Embedder(Path(s.embed_model_dir).expanduser())


def item_text(row: dict) -> str:
    return f"{row['title']} {row['excerpt']}"


def embed_new_items(limit: int = 500) -> int:
    """Embed items that have no vector yet, or one from a different model."""
    emb = get_embedder()
    with session() as conn:
        rows = conn.execute(
            """SELECT id, title, excerpt, lang FROM items
               WHERE embedding_model IS DISTINCT FROM %s ORDER BY published_at DESC LIMIT %s""",
            (emb.name, limit),
        ).fetchall()
    if not rows:
        return 0
    vectors = emb.embed([item_text(r) for r in rows], [r["lang"] for r in rows])
    with session() as conn, conn.cursor() as cur:
        cur.executemany(
            "UPDATE items SET embedding=%s, embedding_model=%s WHERE id=%s",
            [(v, emb.name, r["id"]) for v, r in zip(vectors, rows, strict=True)],
        )
    log.info("embedded %d items with %s", len(rows), emb.name)
    return len(rows)
