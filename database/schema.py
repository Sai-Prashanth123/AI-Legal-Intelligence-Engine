from database.postgres_client import PostgresClient


def create_tables():
    PostgresClient.execute("""
        CREATE TABLE IF NOT EXISTS documents (
            id SERIAL PRIMARY KEY,
            document_id UUID UNIQUE NOT NULL DEFAULT gen_random_uuid(),
            filename VARCHAR(500) NOT NULL,
            source VARCHAR(500),
            version INTEGER DEFAULT 1,
            ingestion_date TIMESTAMP DEFAULT NOW(),
            file_path VARCHAR(1000),
            page_count INTEGER,
            ocr_confidence FLOAT,
            status VARCHAR(50) DEFAULT 'ingested'
        );
    """)

    PostgresClient.execute("""
        CREATE TABLE IF NOT EXISTS legal_metadata (
            id SERIAL PRIMARY KEY,
            document_id UUID REFERENCES documents(document_id),
            jurisdiction VARCHAR(100),
            court_level VARCHAR(100),
            case_year INTEGER,
            injury_class VARCHAR(200),
            negligence_regime VARCHAR(100),
            statutes_cited TEXT[],
            settlement_amount NUMERIC(15,2),
            precedent_status VARCHAR(50),
            authority_score FLOAT,
            fault_percentage FLOAT,
            defense_patterns TEXT[],
            severity_score FLOAT,
            created_at TIMESTAMP DEFAULT NOW()
        );
    """)

    PostgresClient.execute("""
        CREATE TABLE IF NOT EXISTS chunks (
            id SERIAL PRIMARY KEY,
            chunk_id UUID UNIQUE NOT NULL DEFAULT gen_random_uuid(),
            document_id UUID REFERENCES documents(document_id),
            chunk_type VARCHAR(50),
            chunk_category VARCHAR(50),
            chunk_text TEXT,
            chunk_index INTEGER,
            page_number INTEGER,
            created_at TIMESTAMP DEFAULT NOW()
        );
    """)

    PostgresClient.execute("""
        CREATE TABLE IF NOT EXISTS cases (
            id SERIAL PRIMARY KEY,
            case_id UUID UNIQUE NOT NULL DEFAULT gen_random_uuid(),
            filename VARCHAR(500),
            jurisdiction VARCHAR(100),
            injury_class VARCHAR(200),
            severity_score FLOAT,
            negligence_type VARCHAR(100),
            fault_percentage FLOAT,
            medical_total NUMERIC(15,2),
            wage_loss NUMERIC(15,2),
            policy_limit NUMERIC(15,2),
            defense_patterns TEXT[],
            raw_text TEXT,
            created_at TIMESTAMP DEFAULT NOW()
        );
    """)

    PostgresClient.execute("""
        CREATE TABLE IF NOT EXISTS demand_drafts (
            id SERIAL PRIMARY KEY,
            draft_id UUID UNIQUE NOT NULL DEFAULT gen_random_uuid(),
            case_id UUID REFERENCES cases(case_id),
            draft_content TEXT,
            demand_amount NUMERIC(15,2),
            confidence_score FLOAT,
            precedents_used TEXT[],
            statutes_cited TEXT[],
            conflicts_found TEXT,
            created_at TIMESTAMP DEFAULT NOW()
        );
    """)


def drop_tables():
    for table in ["demand_drafts", "chunks", "legal_metadata", "cases", "documents"]:
        PostgresClient.execute(f"DROP TABLE IF EXISTS {table} CASCADE;")
