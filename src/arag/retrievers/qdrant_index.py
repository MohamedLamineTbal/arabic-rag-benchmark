"""Dense search in a Qdrant collection, with the same ranking as exact numpy search.

Needs the optional `qdrant` extra (`make install-qdrant`). Three things keep the
ranking identical to `NumpyIndex` (docs/decisions/011):

- the collection uses the dot product on the already normalized embeddings, so
  Qdrant does not re-normalize them;
- every query asks for exact search, never the approximate HNSW graph;
- `top_k_from_backend` breaks ties in corpus order, as `top_k_hits` does.
"""

import logging
import warnings
from functools import cache

from qdrant_client import QdrantClient, models

from arag.config import QdrantConfig
from arag.retrievers.base import Hit
from arag.retrievers.vector_store import Vectors, top_k_from_backend

logger = logging.getLogger(__name__)

# Local mode always searches exactly and warns that search parameters are ignored.
_LOCAL_MODE_WARNING = "Local mode performs exact"


@cache
def open_client(params: QdrantConfig) -> QdrantClient:
    """Return one shared client per location.

    Local mode on disk locks its folder, so every retriever of a run must share one
    client; an in-memory client is shared so its collections are built only once.

    Args:
        params: a server url, a local folder, or neither for an in-memory store.

    Returns:
        A connected client.
    """
    if params.url is not None:
        return QdrantClient(url=params.url, timeout=params.timeout_s)
    if params.path is not None:
        params.path.mkdir(parents=True, exist_ok=True)
        return QdrantClient(path=str(params.path))
    return QdrantClient(location=":memory:")


class QdrantIndex:
    """Exact inner-product search over vectors stored in a Qdrant collection."""

    def __init__(
        self,
        client: QdrantClient,
        collection: str,
        ids: list[str],
        vectors: Vectors,
        upload_batch_size: int,
    ) -> None:
        """Fill the collection, or reuse it when it already holds these vectors.

        Args:
            client: a connected Qdrant client.
            collection: the collection name; it must identify the vectors (model and
                texts), since a collection with this name and size is reused as is.
            ids: passage ids, aligned with `vectors`; point i is passage ids[i].
            vectors: L2-normalized embeddings, one row per passage.
            upload_batch_size: points sent per upload request.
        """
        if len(ids) != len(vectors):
            raise ValueError(f"{len(ids)} ids but {len(vectors)} vectors")
        self._client = client
        self._collection = collection
        self._ids = ids
        if self._holds(len(ids), int(vectors.shape[1])):
            logger.info("Reusing Qdrant collection %s", collection)
            return
        self._upload(vectors, upload_batch_size)

    def _holds(self, count: int, size: int) -> bool:
        """True when the collection exists with `count` points of dimension `size`."""
        if not self._client.collection_exists(self._collection):
            return False
        info = self._client.get_collection(self._collection)
        params = info.config.params.vectors
        same_size = isinstance(params, models.VectorParams) and params.size == size
        stored = self._client.count(self._collection, exact=True).count
        return same_size and stored == count

    def _upload(self, vectors: Vectors, batch_size: int) -> None:
        """(Re)create the collection and store every vector under its corpus position."""
        logger.info("Creating Qdrant collection %s (%d points)", self._collection, len(vectors))
        if self._client.collection_exists(self._collection):
            self._client.delete_collection(self._collection)
        self._client.create_collection(
            self._collection,
            vectors_config=models.VectorParams(
                size=int(vectors.shape[1]), distance=models.Distance.DOT
            ),
        )
        self._client.upload_collection(
            self._collection,
            vectors=vectors,
            ids=list(range(len(vectors))),
            batch_size=batch_size,
            wait=True,
        )
        stored = self._client.count(self._collection, exact=True).count
        if stored != len(vectors):
            raise RuntimeError(
                f"Qdrant collection {self._collection} holds {stored} of {len(vectors)} points"
            )

    def _query(self, vector: Vectors, limit: int) -> list[tuple[int, float]]:
        """Return the `limit` best (corpus position, score) pairs by exact search."""
        with warnings.catch_warnings():
            warnings.filterwarnings("ignore", message=_LOCAL_MODE_WARNING)
            response = self._client.query_points(
                self._collection,
                query=vector.tolist(),
                limit=limit,
                search_params=models.SearchParams(exact=True),
                with_payload=False,
                with_vectors=False,
            )
        return [(int(point.id), float(point.score)) for point in response.points]

    def search(self, vector: Vectors, k: int) -> list[Hit]:
        """Return the `k` passages with the highest inner product; ties keep corpus order."""
        return top_k_from_backend(self._ids, k, lambda limit: self._query(vector, limit))
