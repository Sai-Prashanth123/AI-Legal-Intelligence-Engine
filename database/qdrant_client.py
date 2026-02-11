from qdrant_client import QdrantClient
from qdrant_client.models import (
    Distance, VectorParams, PointStruct,
    Filter, FieldCondition, MatchValue, Range,
    PayloadSchemaType,
)
from config.settings import settings
from typing import Optional


class QdrantManager:
    _client = None

    @classmethod
    def get_client(cls) -> QdrantClient:
        if cls._client is None:
            cls._client = QdrantClient(
                url=settings.QDRANT_URL,
                api_key=settings.QDRANT_API_KEY,
                timeout=30,
            )
        return cls._client

    @classmethod
    def ensure_collection(cls):
        client = cls.get_client()
        collections = [c.name for c in client.get_collections().collections]
        if settings.QDRANT_COLLECTION not in collections:
            client.create_collection(
                collection_name=settings.QDRANT_COLLECTION,
                vectors_config=VectorParams(
                    size=settings.EMBEDDING_DIM,
                    distance=Distance.COSINE,
                ),
            )
            # Create payload indexes for filtering
            for field in ["jurisdiction", "injury_class", "negligence_regime",
                          "court_level", "chunk_type", "chunk_category"]:
                client.create_payload_index(
                    collection_name=settings.QDRANT_COLLECTION,
                    field_name=field,
                    field_schema=PayloadSchemaType.KEYWORD,
                )
            for field in ["authority_score", "case_year", "severity_score"]:
                client.create_payload_index(
                    collection_name=settings.QDRANT_COLLECTION,
                    field_name=field,
                    field_schema=PayloadSchemaType.FLOAT,
                )

    @classmethod
    def upsert_vectors(cls, points: list[PointStruct]):
        client = cls.get_client()
        cls.ensure_collection()
        batch_size = 100
        for i in range(0, len(points), batch_size):
            client.upsert(
                collection_name=settings.QDRANT_COLLECTION,
                points=points[i:i + batch_size],
            )

    @classmethod
    def search(cls, query_vector: list[float], limit: int = 20,
               filters: Optional[Filter] = None) -> list:
        client = cls.get_client()
        return client.search(
            collection_name=settings.QDRANT_COLLECTION,
            query_vector=query_vector,
            limit=limit,
            query_filter=filters,
            with_payload=True,
        )

    @classmethod
    def get_collection_info(cls) -> dict:
        client = cls.get_client()
        try:
            info = client.get_collection(settings.QDRANT_COLLECTION)
            return {
                "name": settings.QDRANT_COLLECTION,
                "vectors_count": info.vectors_count,
                "points_count": info.points_count,
                "status": info.status.value,
            }
        except Exception:
            return {"name": settings.QDRANT_COLLECTION, "vectors_count": 0, "status": "not_created"}

    @classmethod
    def test_connection(cls) -> bool:
        try:
            client = cls.get_client()
            client.get_collections()
            return True
        except Exception:
            return False
