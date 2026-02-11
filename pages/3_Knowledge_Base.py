"""Page 3: Knowledge Base - Browse documents, view metadata, search."""

import sys
import os
import streamlit as st

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from database.postgres_client import PostgresClient

st.set_page_config(page_title="Knowledge Base", page_icon="📚", layout="wide")
st.title("Knowledge Base")
st.markdown("Browse and search the legal document knowledge base.")

# Search
search_query = st.text_input("Search documents by keyword", placeholder="e.g., negligence, California, settlement")

if search_query:
    try:
        rows = PostgresClient.execute(
            """
            SELECT CAST(d.document_id AS TEXT) AS document_id,
                   d.filename, d.status, d.page_count,
                   lm.jurisdiction, lm.court_level, lm.case_year,
                   lm.injury_class, lm.settlement_amount, lm.severity_score
            FROM documents d
            LEFT JOIN legal_metadata lm ON d.document_id = lm.document_id
            WHERE d.filename ILIKE %s
               OR lm.jurisdiction ILIKE %s
               OR lm.injury_class ILIKE %s
            ORDER BY d.ingestion_date DESC
            LIMIT 50
            """,
            (f"%{search_query}%", f"%{search_query}%", f"%{search_query}%"),
        )
        if rows:
            st.success(f"Found {len(rows)} result(s)")
            for row in rows:
                with st.expander(f"{row['filename']} - {row.get('jurisdiction', 'N/A')} ({row.get('case_year', 'N/A')})"):
                    col1, col2, col3 = st.columns(3)
                    col1.write(f"**Court:** {row.get('court_level', 'N/A')}")
                    col2.write(f"**Injury:** {row.get('injury_class', 'N/A')}")
                    col3.write(f"**Settlement:** ${row.get('settlement_amount', 0) or 0:,.2f}")
                    st.caption(f"Document ID: {row['document_id']}")
        else:
            st.info("No matching documents found.")
    except Exception as e:
        st.warning(f"Search error: {str(e)}")

# Browse all documents
st.markdown("---")
st.subheader("All Documents")

try:
    rows = PostgresClient.execute("""
        SELECT CAST(d.document_id AS TEXT) AS document_id,
               d.filename, d.status, d.page_count, d.ocr_confidence,
               d.ingestion_date,
               lm.jurisdiction, lm.court_level, lm.case_year,
               lm.injury_class, lm.negligence_regime,
               lm.settlement_amount, lm.severity_score, lm.authority_score
        FROM documents d
        LEFT JOIN legal_metadata lm ON d.document_id = lm.document_id
        ORDER BY d.ingestion_date DESC
        LIMIT 50
    """)
    if rows:
        for row in rows:
            with st.expander(f"{row['filename']} ({row['status']}) - {row.get('jurisdiction', 'N/A')}"):
                col1, col2 = st.columns(2)
                with col1:
                    st.markdown("**Document Info**")
                    st.text(f"ID: {row['document_id']}")
                    st.text(f"Pages: {row.get('page_count', 'N/A')}")
                    st.text(f"OCR Confidence: {row.get('ocr_confidence', 'N/A')}")
                    st.text(f"Ingested: {row.get('ingestion_date', 'N/A')}")
                with col2:
                    st.markdown("**Legal Metadata**")
                    st.text(f"Jurisdiction: {row.get('jurisdiction', 'N/A')}")
                    st.text(f"Court: {row.get('court_level', 'N/A')}")
                    st.text(f"Year: {row.get('case_year', 'N/A')}")
                    st.text(f"Injury: {row.get('injury_class', 'N/A')}")
                    st.text(f"Negligence: {row.get('negligence_regime', 'N/A')}")
                    st.text(f"Settlement: ${row.get('settlement_amount', 0) or 0:,.2f}")
                    st.text(f"Severity: {row.get('severity_score', 'N/A')}")
                    st.text(f"Authority: {row.get('authority_score', 'N/A')}")
    else:
        st.info("No documents in the knowledge base yet. Use the Document Ingestion page to add documents.")
except Exception as e:
    st.warning(f"Could not load documents: {str(e)}")

# Statistics
st.markdown("---")
st.subheader("Statistics")

try:
    stats = {}
    for table in ["documents", "legal_metadata", "chunks", "cases", "demand_drafts"]:
        result = PostgresClient.execute(f"SELECT COUNT(*) as cnt FROM {table}")
        stats[table] = result[0]["cnt"] if result else 0

    col1, col2, col3, col4, col5 = st.columns(5)
    col1.metric("Documents", stats.get("documents", 0))
    col2.metric("Metadata", stats.get("legal_metadata", 0))
    col3.metric("Chunks", stats.get("chunks", 0))
    col4.metric("Cases", stats.get("cases", 0))
    col5.metric("Drafts", stats.get("demand_drafts", 0))
except Exception as e:
    st.warning(f"Could not load statistics: {str(e)}")
