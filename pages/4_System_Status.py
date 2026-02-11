"""Page 4: System Status - Monitor database connections and system health."""

import sys
import os
import streamlit as st

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from database.postgres_client import PostgresClient
from database.qdrant_client import QdrantManager
from database.neo4j_client import Neo4jClient
from config.settings import settings

st.set_page_config(page_title="System Status", page_icon="🔧", layout="wide")
st.title("System Status")
st.markdown("Monitor database connections and system health.")

# Database Connections
st.subheader("Database Connections")

col1, col2, col3 = st.columns(3)

with col1:
    st.markdown("#### PostgreSQL")
    try:
        pg_ok = PostgresClient.test_connection()
        if pg_ok:
            st.success("Connected")
            st.caption(f"Host: {settings.POSTGRES_HOST}")
            st.caption(f"Database: {settings.POSTGRES_DB}")

            # Table counts
            try:
                from database.schema import create_tables
                create_tables()
                for table in ["documents", "legal_metadata", "chunks", "cases", "demand_drafts"]:
                    result = PostgresClient.execute(f"SELECT COUNT(*) as cnt FROM {table}")
                    count = result[0]["cnt"] if result else 0
                    st.text(f"  {table}: {count} rows")
            except Exception as e:
                st.caption(f"Tables: {str(e)}")
        else:
            st.error("Connection failed")
    except Exception as e:
        st.error(f"Error: {str(e)}")

with col2:
    st.markdown("#### Qdrant (Vector DB)")
    try:
        qdrant_ok = QdrantManager.test_connection()
        if qdrant_ok:
            st.success("Connected")
            st.caption(f"URL: {settings.QDRANT_URL[:50]}...")

            info = QdrantManager.get_collection_info()
            st.text(f"  Collection: {info['name']}")
            st.text(f"  Vectors: {info.get('vectors_count', 0)}")
            st.text(f"  Status: {info.get('status', 'unknown')}")
        else:
            st.error("Connection failed")
    except Exception as e:
        st.error(f"Error: {str(e)}")

with col3:
    st.markdown("#### Neo4j (Graph DB)")
    try:
        neo4j_ok = Neo4jClient.test_connection()
        if neo4j_ok:
            st.success("Connected")
            st.caption(f"URI: {settings.NEO4J_URI}")

            stats = Neo4jClient.get_stats()
            st.text(f"  Documents: {stats.get('docs', 0)}")
            st.text(f"  Statutes: {stats.get('statutes', 0)}")
        else:
            st.error("Connection failed")
    except Exception as e:
        st.error(f"Error: {str(e)}")

# Configuration
st.markdown("---")
st.subheader("Configuration")

col1, col2 = st.columns(2)
with col1:
    st.markdown("**LLM Settings**")
    st.text(f"Provider: Groq")
    st.text(f"Model: {settings.GROQ_MODEL}")
    st.text(f"API Key: {'***' + settings.GROQ_API_KEY[-4:] if settings.GROQ_API_KEY else 'Not set'}")

with col2:
    st.markdown("**Embedding Settings**")
    st.text(f"Model: {settings.EMBEDDING_MODEL}")
    st.text(f"Dimensions: {settings.EMBEDDING_DIM}")
    st.text(f"Storage: {settings.STORAGE_PATH}")

# Initialize Schema button
st.markdown("---")
if st.button("Initialize/Reset Database Schema"):
    try:
        from database.schema import create_tables
        create_tables()
        st.success("Database schema initialized successfully!")
    except Exception as e:
        st.error(f"Schema initialization failed: {str(e)}")
