from __future__ import annotations

import threading
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from sentence_transformers import SentenceTransformer

MODEL_NAME = "all-MiniLM-L6-v2"
EMBEDDING_DIM = 384


class EmbeddingModel:
    """Lazy-loading, thread-safe singleton wrapper around a SentenceTransformer model."""

    _instance: EmbeddingModel | None = None
    _lock: threading.Lock = threading.Lock()

    def __new__(cls) -> EmbeddingModel:
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._model: SentenceTransformer | None = None
                    cls._instance._model_lock = threading.Lock()
        return cls._instance

    def _load(self) -> SentenceTransformer:
        if self._model is None:
            with self._model_lock:
                if self._model is None:
                    from sentence_transformers import SentenceTransformer
                    self._model = SentenceTransformer(MODEL_NAME)
        return self._model

    def embed(self, text: str) -> list[float]:
        """Embed a single string and return a plain float list.

        Args:
            text (str): Input text to embed.

        Returns:
            list[float]: Embedding vector of length 384.
        """
        model = self._load()
        return model.encode(text, convert_to_numpy=True).tolist()

    def embed_batch(self, texts: list[str]) -> list[list[float]]:
        """Embed a list of strings and return a list of plain float lists.

        Args:
            texts (list[str]): Input texts to embed.

        Returns:
            list[list[float]]: List of embedding vectors, each of length 384.
        """
        model = self._load()
        return model.encode(texts, convert_to_numpy=True).tolist()


def get_model() -> EmbeddingModel:
    """Return the singleton EmbeddingModel instance.

    Returns:
        EmbeddingModel: The shared model instance.
    """
    return EmbeddingModel()


def embed(text: str) -> list[float]:
    """Embed a single string using the singleton model.

    Args:
        text (str): Input text to embed.

    Returns:
        list[float]: Embedding vector of length 384.
    """
    return get_model().embed(text)


def embed_batch(texts: list[str]) -> list[list[float]]:
    """Embed multiple strings using the singleton model.

    Args:
        texts (list[str]): Input texts to embed.

    Returns:
        list[list[float]]: List of embedding vectors, each of length 384.
    """
    return get_model().embed_batch(texts)
