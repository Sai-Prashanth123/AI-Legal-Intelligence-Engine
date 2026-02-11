from neo4j import GraphDatabase
from config.settings import settings
from typing import Optional


class Neo4jClient:
    _driver = None

    @classmethod
    def get_driver(cls):
        if cls._driver is None:
            cls._driver = GraphDatabase.driver(
                settings.NEO4J_URI,
                auth=(settings.NEO4J_USERNAME, settings.NEO4J_PASSWORD),
            )
        return cls._driver

    @classmethod
    def run_query(cls, query: str, params: Optional[dict] = None) -> list:
        driver = cls.get_driver()
        records, _, _ = driver.execute_query(
            query,
            parameters_=params or {},
            database_=settings.NEO4J_DATABASE,
        )
        return [dict(r) for r in records]

    @classmethod
    def create_document_node(cls, document_id: str, title: str,
                              jurisdiction: str, court_level: str,
                              year: int, authority_score: float):
        cls.run_query(
            """
            MERGE (d:Document {document_id: $document_id})
            SET d.title = $title,
                d.jurisdiction = $jurisdiction,
                d.court_level = $court_level,
                d.year = $year,
                d.authority_score = $authority_score
            """,
            {
                "document_id": document_id,
                "title": title,
                "jurisdiction": jurisdiction,
                "court_level": court_level,
                "year": year,
                "authority_score": authority_score,
            },
        )

    @classmethod
    def create_statute_node(cls, statute_id: str, title: str,
                             jurisdiction: str):
        cls.run_query(
            """
            MERGE (s:Statute {statute_id: $statute_id})
            SET s.title = $title, s.jurisdiction = $jurisdiction
            """,
            {"statute_id": statute_id, "title": title, "jurisdiction": jurisdiction},
        )

    @classmethod
    def create_cites_relationship(cls, document_id: str, statute_id: str):
        cls.run_query(
            """
            MATCH (d:Document {document_id: $document_id})
            MATCH (s:Statute {statute_id: $statute_id})
            MERGE (d)-[:CITES]->(s)
            """,
            {"document_id": document_id, "statute_id": statute_id},
        )

    @classmethod
    def create_case_relationship(cls, from_doc: str, to_doc: str,
                                  rel_type: str = "CITES_CASE"):
        cls.run_query(
            f"""
            MATCH (a:Document {{document_id: $from_doc}})
            MATCH (b:Document {{document_id: $to_doc}})
            MERGE (a)-[:{rel_type}]->(b)
            """,
            {"from_doc": from_doc, "to_doc": to_doc},
        )

    @classmethod
    def find_conflicts(cls, document_id: str) -> list:
        return cls.run_query(
            """
            MATCH (d:Document {document_id: $document_id})-[:CITES]->(s:Statute)
            OPTIONAL MATCH (other:Document)-[:CITES]->(s)
            WHERE other.document_id <> $document_id
            OPTIONAL MATCH (d)-[:CONFLICTS_WITH]-(conflict:Document)
            OPTIONAL MATCH (d)<-[:OVERRULES]-(overruler:Document)
            RETURN s.statute_id AS statute,
                   collect(DISTINCT other.document_id) AS citing_docs,
                   collect(DISTINCT conflict.document_id) AS conflicts,
                   collect(DISTINCT overruler.document_id) AS overruled_by
            """,
            {"document_id": document_id},
        )

    @classmethod
    def get_citation_network(cls, document_id: str) -> list:
        return cls.run_query(
            """
            MATCH (d:Document {document_id: $document_id})-[r]->(target)
            RETURN type(r) AS relationship, labels(target) AS target_type,
                   target.document_id AS target_doc_id,
                   target.statute_id AS target_statute_id,
                   target.title AS target_title
            """,
            {"document_id": document_id},
        )

    @classmethod
    def get_stats(cls) -> dict:
        # Use label-agnostic query to avoid "label does not exist" warnings when DB is empty
        result = cls.run_query(
            """
            MATCH (n) WHERE size(labels(n)) > 0
            WITH collect(n) AS nodes
            RETURN
              size([x IN nodes WHERE 'Document' IN labels(x)]) AS docs,
              size([x IN nodes WHERE 'Statute' IN labels(x)]) AS statutes
            """
        )
        if result:
            return {"docs": result[0].get("docs", 0), "statutes": result[0].get("statutes", 0)}
        return {"docs": 0, "statutes": 0}

    @classmethod
    def test_connection(cls) -> bool:
        try:
            cls.run_query("RETURN 1 AS ok")
            return True
        except Exception:
            return False

    @classmethod
    def close(cls):
        if cls._driver:
            cls._driver.close()
            cls._driver = None
