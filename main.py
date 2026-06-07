import os
import argparse
import time
import pandas as pd
from data_processor import RFTriagePipeline


def main():
    parser = argparse.ArgumentParser(description="📡 RF-Triage Engine - Data Processing Pipeline")
    parser.add_argument(
        "--input",
        type=str,
        default="data/events.csv",
        help="Path to the raw input CSV file (default: data/events.csv)"
    )

    args = parser.parse_args()
    input_path = args.input

    print(f"[*] Initializing RF-Triage Pipeline (v9.0)")
    if not os.path.exists(input_path):
        print(f"[!] Error: Input file '{input_path}' not found.")
        print("[i] Please ensure the file exists at data/events.csv or provide a path via --input")
        return

    start_time = time.time()

    try:
        print(f"[*] Loading data and applying Hard Quarantine from: {input_path}")
        pipeline = RFTriagePipeline(input_path)
        pipeline.load_and_quarantine()

        print(f"    -> Clean events: {len(pipeline.clean_df)}")
        print(f"    -> Quarantined events: {len(pipeline.quarantine_df)}")

        print("[*] Calculating global data thresholds...")
        pipeline.calculate_global_thresholds()

        print("[*] Running bounded spatial-temporal clustering...")
        pipeline.run_bounded_clustering()

        clusters_count = pipeline.clean_df["cluster_id"].nunique() if not pipeline.clean_df.empty else 0
        print(f"    -> Formed {clusters_count} robust clusters.")

        print("[*] Applying dual-axis scoring model and extracting Reason Codes...")
        scored_df = pipeline.score_clusters()

        print("[*] Generating static output files and HTML report...")
        pipeline.save_outputs(scored_df)

        elapsed_time = time.time() - start_time
        print(f"\n✅ [SUCCESS] Pipeline completed gracefully in {elapsed_time:.2f} seconds.")
        print(f"📁 Check the 'outputs/' folder for results and 'top5_report.html'.")

    except Exception as e:
        print(f"\n❌ [CRITICAL ERROR] Pipeline crashed: {e}")


if __name__ == "__main__":
    main()