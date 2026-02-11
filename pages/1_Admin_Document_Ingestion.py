"""Page 1: Document Ingestion - Upload and process legal PDFs."""

import sys
import os
import tempfile
import streamlit as st

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from orchestrator.pipeline import ingest_document
from database.postgres_client import PostgresClient

st.set_page_config(page_title="Document Ingestion", page_icon="📄", layout="wide")
st.title("Document Ingestion")
st.markdown("Upload legal PDF documents for processing, metadata extraction, and embedding.")

# Upload section
uploaded_file = st.file_uploader("Upload a Legal PDF", type=["pdf"])

if uploaded_file:
    st.info(f"File: **{uploaded_file.name}** ({uploaded_file.size / 1024:.1f} KB)")

    if st.button("Process Document", type="primary"):
        with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as tmp:
            tmp.write(uploaded_file.read())
            tmp_path = tmp.name

        progress_bar = st.progress(0)
        status_text = st.empty()

        stages = [
            "Checking for duplicates...",
            "Extracting text from PDF...",
            "Extracting legal metadata...",
            "Validating metadata...",
            "Enhancing metadata quality...",
            "Chunking document...",
            "Generating embeddings...",
            "Storing to databases...",
            "Done!",
        ]

        status_text.text(stages[0])
        progress_bar.progress(0.1)

        try:
            result = ingest_document(tmp_path, source=uploaded_file.name)
            progress_bar.progress(1.0)

            if result["status"] == "duplicate":
                st.warning(f"Document '{uploaded_file.name}' already exists in the knowledge base.")
            elif result["status"] == "failed":
                st.error("Processing failed:")
                for err in result.get("errors", []):
                    st.error(f"  - {err}")
            else:
                status_text.text("Done!")
                st.success("Document processed successfully!")

                col1, col2, col3 = st.columns(3)
                doc = result.get("document")
                col1.metric("Pages", doc.page_count if doc else 0)
                col2.metric("Chunks", result.get("chunks_count", 0))
                col3.metric("OCR Confidence", f"{(doc.ocr_confidence or 0):.0%}" if doc else "N/A")

                if doc:
                    st.text(f"Document ID: {doc.document_id}")

                if result.get("errors"):
                    st.warning("Completed with warnings:")
                    for e in result["errors"]:
                        st.caption(f"  - {e}")
        except Exception as e:
            st.error(f"Error: {str(e)}")
        finally:
            os.unlink(tmp_path)

# Show existing documents
st.markdown("---")
st.subheader("Processed Documents")

try:
    rows = PostgresClient.execute("""
        SELECT CAST(d.document_id AS TEXT) AS document_id,
               d.filename, d.status, d.page_count, d.ocr_confidence,
               d.ingestion_date, d.source
        FROM documents d
        ORDER BY d.ingestion_date DESC
        LIMIT 20
    """)
    if rows:
        for row in rows:
            with st.expander(f"{row['filename']} ({row['status']})"):
                st.json({
                    "document_id": row["document_id"],
                    "source": row.get("source"),
                    "pages": row["page_count"],
                    "confidence": row["ocr_confidence"],
                    "status": row["status"],
                    "ingested": str(row.get("ingestion_date", "")),
                })
    else:
        st.info("No documents processed yet. Upload a PDF above to get started.")
except Exception as e:
    st.warning(f"Could not load documents: {str(e)}")
