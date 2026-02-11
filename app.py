"""AI Legal Intelligence Engine - Streamlit Application."""

import streamlit as st

st.set_page_config(
    page_title="AI Legal Intelligence Engine",
    page_icon="<law>",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.title("AI Legal Intelligence Engine")

st.markdown("""
Welcome to the **AI Legal Intelligence Engine** - a comprehensive platform for legal document
analysis, case research, and document generation.

### Available Modules

- **Document Ingestion** - Upload and process legal PDFs with OCR, entity extraction, and embedding
- **Case Analysis** - Search the knowledge base, run legal rule checks, and estimate damages
- **Draft Generation** - Generate legal documents (memos, briefs, demand letters, complaints)
- **System Status** - Monitor database connections and system health

Use the sidebar to navigate between modules.
""")

st.sidebar.success("Select a page above.")
