import os
import pandas as pd
import streamlit as st

st.set_page_config(page_title="RF-Triage Dashboard", page_icon="📡", layout="wide")

st.title("📡 RF-Triage Tactical Dashboard")
st.markdown("Interactive analytics interface powered by the **RF-Triage Engine v9.0** pipeline.")

# בדיקה שקיימים קבצי פלט
if not os.path.exists("outputs/scored_clusters.csv") or not os.path.exists("outputs/clean_events.csv"):
    st.error("⚠️ Scored outputs not found. Please run the data pipeline first: `python main.py`")
else:
    # טעינת נתונים
    scored_clusters = pd.read_csv("outputs/scored_clusters.csv")
    clean_events = pd.read_csv("outputs/clean_events.csv")
    quarantine = pd.read_csv("outputs/quarantine.csv") if os.path.exists("outputs/quarantine.csv") else pd.DataFrame()

    # מדדי על בשורה העליונה
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Total Clean Events", len(clean_events))
    m2.metric("Total Quarantined Rows", len(quarantine))
    m3.metric("Total Generated Clusters", len(scored_clusters))
    if not scored_clusters.empty:
        m4.metric("Max Priority Score", f"{scored_clusters['total_priority_score'].max()} / 100")
    else:
        m4.metric("Max Priority Score", "N/A")

    st.write("---")

    # חלוקה לטבים: Top 5 וכלל האשכולות
    tab1, tab2, tab3 = st.tabs(["🔥 Top 5 High-Priority Clusters", "📂 All System Clusters", "🛡️ Quarantine Audit"])

    with tab1:
        st.subheader("Top 5 Critical Incidents")
        top5 = scored_clusters.head(5)

        if top5.empty:
            st.info("No clusters available to rank.")
        else:
            for _, row in top5.iterrows():
                with st.expander(
                        f"🔴 Score: {row['total_priority_score']} | Cluster {row['cluster_id']} ({row['cluster_type'].upper()}) - Driven by {row['primary_driver']}"):
                    c1, c2, c3 = st.columns(3)
                    c1.write(f"**Evidence Level:** `{row['evidence_level']}`")
                    c2.write(f"**Location Quality:** {row['location_quality']}")
                    c3.write(f"**RF Profile:** {row['rf_coherence']}")

                    st.info(f"**Engine Narrative:** {row['explanation']}")
                    st.write(f"**Active Reason Codes:** `{row['reason_codes']}`")

                    # הצגת מפה מוגנת קריסות לאשכול ספציפי
                    cluster_events = clean_events[clean_events["cluster_id"] == row["cluster_id"]]
                    if row["location_quality"] == "Complete":
                        st.map(cluster_events[["lat", "lon"]])
                    else:
                        st.warning("🗺️ Map unavailable: This cluster is unlocated (Missing accurate GPS metadata).")

    with tab2:
        st.subheader("All Scored System Clusters")
        st.dataframe(scored_clusters, use_container_width=True)

    with tab3:
        st.subheader("Quarantine Ledger")
        st.write("The following corrupted/malformed telemetry lines were isolated during Ingestion:")
        if not quarantine.empty:
            st.dataframe(quarantine, use_container_width=True)
        else:
            st.success("Perfect Ingestion Integrity: 0 records sent to Quarantine.")