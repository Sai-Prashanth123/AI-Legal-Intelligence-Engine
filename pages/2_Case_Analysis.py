"""Page 2: Case Analysis - Upload case PDF, run full pipeline (Engines 2-7)."""

import sys
import os
import tempfile
import streamlit as st

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from orchestrator.pipeline import analyze_case

st.set_page_config(page_title="Case Analysis", page_icon="🔍", layout="wide")
st.title("Case Analysis")
st.markdown("Upload a case PDF to run the full analysis pipeline: extraction, retrieval, rules, damages, conflicts, and demand draft generation.")

uploaded_file = st.file_uploader("Upload a Case PDF", type=["pdf"])

if uploaded_file:
    st.info(f"File: **{uploaded_file.name}** ({uploaded_file.size / 1024:.1f} KB)")

    if st.button("Analyze Case", type="primary"):
        with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as tmp:
            tmp.write(uploaded_file.read())
            tmp_path = tmp.name

        with st.spinner("Running full analysis pipeline (Engines 2-7)..."):
            try:
                result = analyze_case(tmp_path)

                if result.get("errors"):
                    st.warning("Pipeline completed with warnings:")
                    for err in result["errors"]:
                        st.caption(f"- {err}")

                # Case Details (Engine 2)
                case = result.get("case")
                if case:
                    st.subheader("Case Details (Engine 2)")
                    col1, col2, col3, col4 = st.columns(4)
                    col1.metric("Jurisdiction", case.jurisdiction or "N/A")
                    col2.metric("Injury Class", case.injury_class or "N/A")
                    col3.metric("Negligence", case.negligence_type or "N/A")
                    col4.metric("Fault %", f"{case.fault_percentage or 0}%")

                    col1, col2, col3 = st.columns(3)
                    col1.metric("Medical Total", f"${case.medical_total or 0:,.2f}")
                    col2.metric("Wage Loss", f"${case.wage_loss or 0:,.2f}")
                    col3.metric("Policy Limit", f"${case.policy_limit or 0:,.2f}")

                    st.text(f"Case ID: {case.case_id}")

                # Retrieved Precedents (Engine 3)
                retrieved = result.get("retrieved", [])
                if retrieved:
                    st.subheader(f"Retrieved Precedents (Engine 3) - {len(retrieved)} results")
                    for i, r in enumerate(retrieved[:5]):
                        with st.expander(f"Result {i+1} (score: {r.score:.3f}) - {r.court_level or 'Unknown'} {r.case_year or ''}"):
                            st.write(r.chunk_text[:500] if r.chunk_text else "No text")
                            st.caption(f"Doc: {r.document_id[:12]}... | Jurisdiction: {r.jurisdiction or 'N/A'}")
                            if r.statutes_cited:
                                st.caption(f"Statutes: {', '.join(r.statutes_cited)}")

                # Rule Engine (Engine 4)
                rule_result = result.get("rule_result")
                if rule_result:
                    st.subheader("Rule Engine Analysis (Engine 4)")
                    col1, col2, col3 = st.columns(3)
                    col1.metric("Eligible", "Yes" if rule_result.eligible else "No")
                    col2.metric("Fault Reduction", f"{rule_result.fault_reduction:.2f}")
                    col3.metric("Multiplier", f"{rule_result.multiplier:.1f}x")

                    if rule_result.adjusted_damages:
                        st.metric("Adjusted Damages", f"${rule_result.adjusted_damages:,.2f}")
                    for note in rule_result.notes:
                        st.caption(f"- {note}")

                # Damage Estimation (Engine 5)
                damages = result.get("damages")
                if damages:
                    st.subheader("Damage Estimation (Engine 5)")
                    col1, col2, col3, col4 = st.columns(4)
                    col1.metric("Comparables", damages.comparable_count)
                    col2.metric("25th %ile", f"${damages.percentile_25 or 0:,.0f}")
                    col3.metric("Median", f"${damages.percentile_50 or 0:,.0f}")
                    col4.metric("75th %ile", f"${damages.percentile_75 or 0:,.0f}")

                    col1, col2, col3 = st.columns(3)
                    col1.metric("Severity-Adjusted", f"${damages.severity_adjusted or 0:,.0f}")
                    col2.metric("Recommended Demand", f"${damages.recommended_demand or 0:,.0f}")
                    col3.metric("Confidence", f"{damages.confidence:.0%}")

                # Conflict Resolution (Engine 6)
                conflicts = result.get("conflicts")
                if conflicts:
                    st.subheader("Conflict Resolution (Engine 6)")
                    st.metric("Confidence", f"{conflicts.confidence:.0%}")
                    st.write(f"**Resolution:** {conflicts.hierarchy_resolution or 'None'}")
                    if conflicts.majority_position:
                        st.caption(f"Majority: {conflicts.majority_position}")
                    for note in conflicts.notes:
                        st.caption(f"- {note}")

                # Demand Draft (Engine 7)
                draft = result.get("draft")
                if draft:
                    st.subheader("Demand Draft (Engine 7)")
                    col1, col2 = st.columns(2)
                    col1.metric("Demand Amount", f"${draft.demand_amount or 0:,.2f}")
                    col2.metric("Confidence", f"{draft.confidence_score:.0%}")

                    st.markdown("---")
                    st.markdown(draft.draft_content)

                    st.download_button(
                        label="Download Draft",
                        data=draft.draft_content,
                        file_name=f"demand_draft_{draft.draft_id[:8]}.md",
                        mime="text/markdown",
                    )
            except Exception as e:
                st.error(f"Analysis error: {str(e)}")
            finally:
                os.unlink(tmp_path)
