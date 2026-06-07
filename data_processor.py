import os
import numpy as np
import pandas as pd

# --- הגדרות קבועות וגבולות בטיחות (גרסה 9.0) ---
MAX_CLUSTER_TIMESPAN_MINUTES = 120
MAX_CLUSTER_SPATIAL_DIAMETER_KM = 3.0

IMPUTATION_WEIGHTS = {
    "missing_location": 1.0,
    "bandwidth_imputed": 0.7,
    "duration_imputed": 0.7,
    "confidence_imputed": 0.5,
    "event_type_unknown": 0.3
}

DRIVER_PRIORITY_ORDER = [
    "GPS_L1_PROXIMITY",
    "DATA_INTEGRITY_ANOMALY",
    "HEAVY_IMPUTATION",
    "DENSE_PERSISTENT_ACTIVITY",
    "MULTI_SENSOR_ACTIVITY",
    "MULTI_TYPE_ACTIVITY",
    "STRONG_SIGNAL",
    "BLAST_LIKE_PATTERN"
]


def haversine_distance(lat1, lon1, lat2, lon2):
    """חישוב מרחק במקדם הקרנת המטריקה הגיאוגרפית (קילומטרים)"""
    R = 6371.0
    lat1_rad, lon1_rad = np.radians(lat1), np.radians(lon1)
    lat2_rad, lon2_rad = np.radians(lat2), np.radians(lon2)

    dlat = lat2_rad - lat1_rad
    dlon = lon2_rad - lon1_rad

    a = np.sin(dlat / 2) ** 2 + np.cos(lat1_rad) * np.cos(lat2_rad) * np.sin(dlon / 2) ** 2
    c = 2 * np.arcsin(np.sqrt(a))
    return R * c


class RFTriagePipeline:
    def __init__(self, input_path):
        self.input_path = input_path
        self.df = None
        self.quarantine_df = None
        self.clean_df = None

        # ספים גלובליים ל-Blast
        self.high_bandwidth_threshold = None
        self.short_duration_threshold = None
        self.enable_blast = False

    def load_and_quarantine(self):
        """שלב 1: קליטה ובידוד קשיח דטרמיניסטי (Hard Quarantine)"""
        df = pd.read_csv(self.input_path)

        # שמירת עותק מקורי לטובת Traceability ב-Quarantine
        df["raw_timestamp_utc"] = df["timestamp_utc"]
        df["raw_freq_mhz"] = df["freq_mhz"]

        # ולידציה ו-Parsing מוגן
        df["timestamp_utc"] = pd.to_datetime(df["timestamp_utc"], errors='coerce')
        df["freq_mhz"] = pd.to_numeric(df["freq_mhz"], errors='coerce')
        df["lat"] = pd.to_numeric(df["lat"], errors='coerce')
        df["lon"] = pd.to_numeric(df["lon"], errors='coerce')

        # תנאי ולידציה וקטוריים
        valid_timestamp = df["timestamp_utc"].notna()
        valid_freq = df["freq_mhz"].notna() & (df["freq_mhz"] > 0)
        valid_lat = df["lat"].notna() & df["lat"].between(-90, 90)
        valid_lon = df["lon"].notna() & df["lon"].between(-180, 180)
        has_location = valid_lat & valid_lon

        sensor_str = df["sensor_id"].astype(str).str.strip().str.lower()
        has_sensor = df["sensor_id"].notna() & (sensor_str != "") & (~sensor_str.isin(["nan", "none", "unknown"]))

        # נוסחת הפסילה הקשיחה
        hard_quarantine_mask = ~valid_timestamp | ~valid_freq | (~has_location & ~has_sensor)

        self.quarantine_df = df[hard_quarantine_mask].copy()
        self.clean_df = df[~hard_quarantine_mask].copy()

        # סימון איכות מיקום אשכולית עתידית
        self.clean_df["location_missing_flag"] = ~(valid_lat & valid_lon)

        # השלמת נתונים חסרים (Imputation Tracking)
        self._apply_imputations()

    def _apply_imputations(self):
        """ניהול השלמות וחישוב חומרת השלמה פר-אירוע"""
        df = self.clean_df
        if df.empty:
            return

        # הגדרת דגלי השלמה
        df["bandwidth_imputed"] = df["bandwidth_khz"].isna() | (df["bandwidth_khz"] <= 0)
        df["duration_imputed"] = df["duration_ms"].isna() | (df["duration_ms"] <= 0)
        df["confidence_imputed"] = df["confidence"].isna()
        df["event_type_unknown"] = df["event_type"].isna() | (
                    df["event_type"].astype(str).str.strip().str.lower() == "unknown")

        # ביצוע ההשלמות בפועל לערכי חציון/דיפולט למניעת קריסות
        df["bandwidth_khz"] = df["bandwidth_khz"].fillna(
            df["bandwidth_khz"].median() if df["bandwidth_khz"].median() > 0 else 100)
        df["duration_ms"] = df["duration_ms"].fillna(
            df["duration_ms"].median() if df["duration_ms"].median() > 0 else 50)
        df["confidence"] = df["confidence"].fillna(0.5)
        df["event_type"] = df["event_type"].fillna("unknown")

        # חישוב חומרת השלמה משוקללת לכל שורה (נחסם ב-1.0)
        severity_score = (
                df["location_missing_flag"].astype(float) * IMPUTATION_WEIGHTS["missing_location"] +
                df["bandwidth_imputed"].astype(float) * IMPUTATION_WEIGHTS["bandwidth_imputed"] +
                df["duration_imputed"].astype(float) * IMPUTATION_WEIGHTS["duration_imputed"] +
                df["confidence_imputed"].astype(float) * IMPUTATION_WEIGHTS["confidence_imputed"] +
                df["event_type_unknown"].astype(float) * IMPUTATION_WEIGHTS["event_type_unknown"]
        )
        df["per_event_imputation_severity"] = severity_score.clip(upper=1.0)

    def calculate_global_thresholds(self):
        """חישוב ספים גלובליים על בסיס מידע נקי ומקורי בלבד"""
        if self.clean_df.empty:
            self.enable_blast = False
            return

        valid_bw_dur = (
                self.clean_df["bandwidth_khz"].notna() &
                self.clean_df["duration_ms"].notna() &
                (~self.clean_df["bandwidth_imputed"]) &
                (~self.clean_df["duration_imputed"]) &
                (self.clean_df["bandwidth_khz"] > 0) &
                (self.clean_df["duration_ms"] > 0)
        )

        if valid_bw_dur.sum() >= 5:
            self.high_bandwidth_threshold = self.clean_df.loc[valid_bw_dur, "bandwidth_khz"].quantile(0.8)
            self.short_duration_threshold = self.clean_df.loc[valid_bw_dur, "duration_ms"].quantile(0.2)
            self.enable_blast = True
        else:
            self.enable_blast = False

    def run_bounded_clustering(self):
        """שלב 2: Bounded Greedy Clustering למניעת Chain Effect (דטרמיניסטי)"""
        if self.clean_df.empty:
            return

        # מיון משולש קשיח לקיבוע הדטרמיניזם
        df = self.clean_df.sort_values(["timestamp_utc", "sensor_id", "event_id"]).reset_index(drop=True)
        df["cluster_id"] = -1
        df["cluster_type"] = "unlocated"
        df.loc[~df["location_missing_flag"], "cluster_type"] = "located"

        next_cluster_id = 0
        clusters_data = {}  # שומר מטא-דאטה של אשכולות לבדיקת גבולות מהירה

        for idx, row in df.iterrows():
            is_loc = row["cluster_type"] == "located"
            assigned = False

            # סריקת אשכולות קיימים להתאמה (אופטימיזציה: סריקה מהסוף להתחלה)
            for c_id in sorted(clusters_data.keys(), reverse=True):
                c_info = clusters_data[c_id]

                # תנאי סף ראשוני: סוג אשכול זהה
                if c_info["type"] != row["cluster_type"]:
                    continue

                # חלון זמן מהיר: הפרש מהאירוע האחרון באשכול חייב להיות < 10 דקות
                time_diff_last = (row["timestamp_utc"] - c_info["last_time"]).total_seconds() / 60.0
                if time_diff_last > 10.0:
                    continue

                # בדיקת גבול בטיחות מתוכנן: משך האשכול כולו לא יעלה על 120 דקות
                potential_timespan = (row["timestamp_utc"] - c_info["first_time"]).total_seconds() / 60.0
                if potential_timespan > MAX_CLUSTER_TIMESPAN_MINUTES:
                    continue

                if is_loc:
                    # אשכול גיאוגרפי: מרחק מ*כל* האירועים באשכול חייב להיות < 1 ק"מ
                    member_events = df[df["cluster_id"] == c_id]
                    distances = haversine_distance(row["lat"], row["lon"], member_events["lat"], member_events["lon"])
                    if np.any(distances >= 1.0):
                        continue

                    # בדיקת גבול בטיחות מתוכנן: קוטר מרחבי מקסימלי לא יעלה על 3 ק"מ
                    all_lats = np.append(member_events["lat"].values, row["lat"])
                    all_lons = np.append(member_events["lon"].values, row["lon"])
                    spatial_diameter = haversine_distance(all_lats.min(), all_lons.min(), all_lats.max(),
                                                          all_lons.max())
                    if spatial_diameter > MAX_CLUSTER_SPATIAL_DIAMETER_KM:
                        continue
                else:
                    # אשכול חסר מיקום: חייב לענות על אותו sensor_id בדיוק
                    if c_info["sensor_id"] != row["sensor_id"]:
                        continue

                # אם עבר את כל התנאים - שיוך לאשכול הקיים
                df.at[idx, "cluster_id"] = c_id
                c_info["last_time"] = row["timestamp_utc"]
                assigned = True
                break

            if not assigned:
                # פתיחת אשכול חדש
                df.at[idx, "cluster_id"] = next_cluster_id
                clusters_data[next_cluster_id] = {
                    "type": row["cluster_type"],
                    "first_time": row["timestamp_utc"],
                    "last_time": row["timestamp_utc"],
                    "sensor_id": row["sensor_id"] if not is_loc else None
                }
                next_cluster_id += 1

        self.clean_df = df

    def score_clusters(self):
        """שלב 3+4: מודל הניקוד הדו-ציר ובחירת Primary Driver משוכללת"""
        if self.clean_df.empty or "cluster_id" not in self.clean_df.columns:
            return pd.DataFrame()

        cluster_groups = self.clean_df.groupby("cluster_id")
        scored_records = []

        # חישוב מקדים של חציוני RSSI עבור ה-Percentile Rank הכללי
        all_medians = cluster_groups["rssi_dbm"].median()
        has_multiple_clusters = len(all_medians) >= 2

        for c_id, cluster in cluster_groups:
            if c_id == -1:
                continue
            events_count = len(cluster)
            loc_quality = "Missing" if cluster["location_missing_flag"].iloc[0] else "Complete"
            c_type = cluster["cluster_type"].iloc[0]

            # זמנים והתמדה
            t_min, t_max = cluster["timestamp_utc"].min(), cluster["timestamp_utc"].max()
            time_span_mins = (t_max - t_min).total_seconds() / 60.0

            # --- חישוב רכיבי ציר א': RF Suspicion (עד 70 נק') ---
            # 1. Event Density / Persistence (Max 15)
            score_density = 10.0 * min(events_count, 20) / 20.0 + 5.0 * min(time_span_mins, 60) / 60.0

            # 2. Critical Band GPS L1 Proximity (Max 15)
            gps_events = cluster[(cluster["freq_mhz"].between(1573.42, 1577.42)) & (~cluster["location_missing_flag"])]
            gps_event_count = len(gps_events)
            gps_sensor_count = gps_events["sensor_id"].nunique()
            score_gps = 7.5 * min(gps_event_count, 5) / 5.0 + 7.5 * min(gps_sensor_count, 3) / 3.0

            # 3. Sensor Diversity (Max 15)
            unique_sensors = cluster["sensor_id"].nunique()
            score_sensors = 15.0 * min(unique_sensors, 3) / 3.0

            # 4. Multi-Type Diversity (Max 10)
            valid_types_df = cluster[(~cluster["event_type_unknown"]) & (cluster["event_type"].notna()) & (
                        cluster["event_type"].astype(str).str.lower() != "unknown")]
            valid_type_count = valid_types_df["event_type"].nunique()
            score_multi_type = 10.0 * max(0.0, min(valid_type_count - 1, 3)) / 3.0

            # 5. Median RSSI Strength (Max 10)
            c_median_rssi = cluster["rssi_dbm"].median()
            if has_multiple_clusters and not pd.isna(c_median_rssi):
                score_rssi = 10.0 * (all_medians <= c_median_rssi).mean()
            else:
                score_rssi = 0.0

            # 6. Blast-like Pattern Ratio (Max 5)
            if self.enable_blast:
                valid_rows_for_blast = cluster[
                    (cluster["bandwidth_khz"] > 0) & (cluster["duration_ms"] > 0) & (~cluster["bandwidth_imputed"]) & (
                        ~cluster["duration_imputed"])]
                blast_events = valid_rows_for_blast[
                    (valid_rows_for_blast["bandwidth_khz"] >= self.high_bandwidth_threshold) &
                    (valid_rows_for_blast["duration_ms"] <= self.short_duration_threshold)
                    ]
                score_blast = 5.0 * len(blast_events) / max(1, len(valid_rows_for_blast))
            else:
                score_blast = 0.0

            rf_suspicion_score = score_density + score_gps + score_sensors + score_multi_type + score_rssi + score_blast

            # --- חישוב רכיבי ציר ב': Data Quality (עד 30 נק') ---
            # 1. Confidence Anomaly Ratio (Max 15)
            conf_anomalies = cluster[(cluster["confidence"] < 0.0) | (cluster["confidence"] > 1.0)]
            conf_anomaly_ratio = len(conf_anomalies) / events_count
            score_confidence = 15.0 * min(1.0, conf_anomaly_ratio * 3.0)

            # 2. Weighted Imputation Score (Max 15)
            cluster_weighted_imputation_ratio = cluster["per_event_imputation_severity"].mean()
            score_imputation = 15.0 * cluster_weighted_imputation_ratio

            data_quality_score = score_confidence + score_imputation
            total_priority_score = rf_suspicion_score + data_quality_score

            # --- שלב 4: מנגנון בחירת Primary Driver לפי Ratio ושבירת שוויון קשיחה ---
            components = {
                "GPS_L1_PROXIMITY": (score_gps, 15.0),
                "DATA_INTEGRITY_ANOMALY": (score_confidence, 15.0),
                "HEAVY_IMPUTATION": (score_imputation, 15.0),
                "DENSE_PERSISTENT_ACTIVITY": (score_density, 15.0),
                "MULTI_SENSOR_ACTIVITY": (score_sensors, 15.0),
                "MULTI_TYPE_ACTIVITY": (score_multi_type, 10.0),
                "STRONG_SIGNAL": (score_rssi, 10.0),
                "BLAST_LIKE_PATTERN": (score_blast, 5.0)
            }

            if total_priority_score == 0:
                primary_driver = "LOW_PRIORITY_CLUSTER"
                reason_codes = [primary_driver]
            else:
                ratios = {k: v[0] / v[1] for k, v in components.items()}
                sorted_drivers = sorted(
                    ratios.keys(),
                    key=lambda k: (-ratios[k], DRIVER_PRIORITY_ORDER.index(k) if k in DRIVER_PRIORITY_ORDER else 99)
                )
                primary_driver = sorted_drivers[0]

                if primary_driver == "HEAVY_IMPUTATION" and loc_quality == "Missing":
                    primary_driver = "MISSING_LOCATION_CLUSTER"

                reason_codes = [k for k, r in ratios.items() if r >= 0.6]
                if primary_driver not in reason_codes and primary_driver != "MISSING_LOCATION_CLUSTER":
                    reason_codes.insert(0, primary_driver)
                elif primary_driver == "MISSING_LOCATION_CLUSTER" and "HEAVY_IMPUTATION" not in reason_codes:
                    reason_codes.insert(0, "HEAVY_IMPUTATION")

            # --- חישוב מדד עוצמת הראיות (Evidence Level) ---
            is_high_evidence = (
                    unique_sensors >= 3 and
                    events_count >= 10 and
                    loc_quality == "Complete" and
                    cluster_weighted_imputation_ratio < 0.2 and
                    conf_anomaly_ratio < 0.2
            )

            is_medium_evidence = (
                    (unique_sensors >= 2 or events_count >= 5) and
                    cluster_weighted_imputation_ratio < 0.5 and
                    conf_anomaly_ratio < 0.5
            )

            if is_high_evidence:
                evidence_level = "High"
            elif is_medium_evidence:
                evidence_level = "Medium"
            else:
                evidence_level = "Low"

            # קוהרנטיות תדרים
            f_min, f_max = cluster["freq_mhz"].min(), cluster["freq_mhz"].max()
            f_span = f_max - f_min
            distinct_buckets = (cluster["freq_mhz"] / 5.0).round() * 5.0
            bucket_count = distinct_buckets.nunique()

            if f_span <= 5.0:
                coherence_desc = f"Narrow, {bucket_count} frequency bucket(s)"
            elif f_span <= 25.0:
                coherence_desc = f"Moderate, {bucket_count} frequency bucket(s)"
            else:
                coherence_desc = f"Broad/Mixed, {bucket_count} frequency bucket(s)"

            if primary_driver in ["MISSING_LOCATION_CLUSTER", "HEAVY_IMPUTATION", "DATA_INTEGRITY_ANOMALY"]:
                explanation = f"This cluster is prioritized mainly due to data-quality issues ({primary_driver.replace('_', ' ').title()})."
            elif primary_driver == "GPS_L1_PROXIMITY":
                explanation = f"Activity near GPS L1 detected; prioritized for review, not classified as jamming/spoofing. Persisted for {time_span_mins:.1f} mins."
            else:
                explanation = f"Cluster persisted for {time_span_mins:.1f} minutes with {coherence_desc} RF profile. Promoted by {primary_driver}."

            scored_records.append({
                "cluster_id": c_id,
                "cluster_type": c_type,
                "event_count": events_count,
                "time_span_minutes": round(time_span_mins, 2),
                "location_quality": loc_quality,
                "rf_suspicion_score": round(rf_suspicion_score, 2),
                "data_quality_score": round(data_quality_score, 2),
                "total_priority_score": round(total_priority_score, 2),
                "primary_driver": primary_driver,
                "reason_codes": ", ".join(reason_codes),
                "evidence_level": evidence_level,
                "rf_coherence": coherence_desc,
                "explanation": explanation
            })

        if not scored_records:
            return pd.DataFrame()
        return pd.DataFrame(scored_records).sort_values("total_priority_score", ascending=False)

    def save_outputs(self, scored_clusters_df):
        """שלב 5: כתיבת קבצי הפלט הפיזיים הקשיחים לדיסק לטובת שרידות ההגשה"""
        os.makedirs("outputs", exist_ok=True)

        self.clean_df.to_csv("outputs/clean_events.csv", index=False)
        self.quarantine_df.to_csv("outputs/quarantine.csv", index=False)
        scored_clusters_df.to_csv("outputs/scored_clusters.csv", index=False)

        top5 = scored_clusters_df.head(5)
        self._generate_html_report(top5)
        print("🚀 [Pipeline Complete] All output files generated successfully in /outputs")

    def _generate_html_report(self, top5_df):
        """מחולל דו"ח HTML עצמאי ומעוצב עבור הבוחן"""
        html_content = f"""
        <html>
        <head>
            <title>RF-Triage Engine - Top 5 Priority Report</title>
            <style>
                body {{ font-family: Arial, sans-serif; margin: 30px; background-color: #f4f6f9; }}
                h1 {{ color: #1e293b; border-bottom: 2px solid #3b82f6; padding-bottom: 10px; }}
                .card {{ background: white; border-radius: 8px; padding: 20px; margin-bottom: 15px; box-shadow: 0 4px 6px rgba(0,0,0,0.05); }}
                .badge {{ padding: 5px 10px; border-radius: 4px; font-weight: bold; font-size: 12px; display: inline-block; }}
                .high {{ background-color: #ef4444; color: white; }}
                .med {{ background-color: #f59e0b; color: white; }}
                .low {{ background-color: #10b981; color: white; }}
                .driver {{ font-family: monospace; background: #e2e8f0; padding: 2px 6px; border-radius: 4px; }}
                .score {{ font-size: 24px; font-weight: bold; color: #2563eb; float: right; }}
            </style>
        </head>
        <body>
            <h1>📡 Top 5 RF Priority Triage Report</h1>
            <p>Generated automatically by RF-Triage Engine Pipeline.</p>
        """
        for _, row in top5_df.iterrows():
            badge_class = "high" if row['evidence_level'] == "High" else (
                "med" if row['evidence_level'] == "Medium" else "low")
            html_content += f"""
            <div class="card">
                <div class="score">{row['total_priority_score']} / 100</div>
                <h3>Cluster {row['cluster_id']} ({row['cluster_type'].upper()})</h3>
                <p><b>Primary Driver:</b> <span class="driver">{row['primary_driver']}</span></p>
                <p><b>Reason Codes:</b> <i>{row['reason_codes']}</i></p>
                <p><b>Evidence Level:</b> <span class="badge {badge_class}">{row['evidence_level']}</span> | <b>Location Quality:</b> {row['location_quality']}</p>
                <p><b>Metrics:</b> {row['event_count']} events over {row['time_span_minutes']} minutes | {row['rf_coherence']}</p>
                <p style="color:#475569; font-style: italic;">{row['explanation']}</p>
            </div>
            """
        html_content += "</body></html>"

        with open("outputs/top5_report.html", "w", encoding="utf-8") as f:
            f.write(html_content)