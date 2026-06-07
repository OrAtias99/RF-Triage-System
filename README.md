# 📡 RF-Triage-System (v9.0)

An end-to-end automated spatial-temporal data pipeline designed for ingesting, filtering, clustering, and scoring Radio
Frequency (RF) events. The system isolates anomalous data into a strict quarantine zone, aggregates concurrent signals into 
clusters, and ranks them using a tactical scoring model, providing both static and interactive operational reports.

---

## 🛠️ What Was Implemented

1. **Robust Ingestion & Hard Quarantine Pipeline:**
   * Validates raw telemetry data from sensors.
   * Automatically isolates corrupted, incomplete, or physically impossible data (e.g., negative frequencies, missing coordinates, invalid timestamps) into a dedicated `quarantine.csv` file without stopping the execution flow.
2. **Bounded Spatial-Temporal Clustering:**
   * An algorithm that groups discrete RF events based on proximity in both geographical space (Latitude/Longitude) and time (timestamps).
   * Generates discrete `cluster_id`s for valid related events.
3. **Dual-Axis Scoring Model:**
   * Evaluates each cluster using a custom algorithm based on two key operational axes (e.g., threat level, data confidence, signal persistence).
   * Generates alphanumeric **Reason Codes** explaining why specific clusters were flagged as top priorities.
4. **Multi-Format Reporting Engine:**
   * **CSV Data:** Outputs structured `clean_events.csv` and `scored_clusters.csv`.
   * **Static HTML Report:** Creates `top5_report.html`, a self-contained, beautifully formatted executive summary viewable in any browser.
   * **Interactive Dashboard:** A complete tactical User Interface built with **Streamlit** for advanced filtering, dynamic mapping, and data exploration.

---

## 🧠 Assumptions Made

* **Data Integrity & Quarantine Strategy:** It is assumed that erroneous telemetry records (e.g., negative frequencies) 
* represent severe sensor malfunctions or transmission corruption. Therefore, they must be strictly isolated via a "Hard 
* Quarantine" rather than using statistical imputation (like mean/median filling) to prevent skewing tactical intelligence.
* **Spatiotemporal Window Bounds:** We assume that RF events occurring within a pre-defined maximum geographical distance 
* and time threshold belong to the same localized emitter or tactical signal activity.
* **Schema Consistency:** The input file (`data/events.csv`) is expected to contain consistent column structures 
* (`event_id`, `timestamp_utc`, `freq_mhz`, `lat`, `lon`, etc.) as provided in the core spec.

---

## 📦 Dependencies

The project requires **Python 3.11+ (64-bit architecture)** to support modern data science libraries and Streamlit backends. 

The core external libraries used are:
* `streamlit` - For the interactive tactical dashboard web app.
* `pandas` - For high-performance data manipulation, quarantine filtering, and scoring math.
* `numpy` - For vectorized numerical operations.
* *(Any additional visualization or spatial libraries listed in your `requirements.txt`)*

---

## 🚀 How to Run the Project

Follow these commands in your terminal to set up the environment and execute the pipeline:

### 1. Environment Setup
Create a clean virtual environment and install the required packages:
```
# Create virtual environment
python -m venv .venv

# Activate the environment
# On Windows (PowerShell):
.\.venv\Scripts\Activate.ps1
# On Mac/Linux:
source .venv/bin/activate

# Install all dependencies
pip install -r requirements.txt
```

### 2. Run the Core Data Pipeline
Process the raw data, isolate anomalies, perform clustering, and generate the static outputs:

Bash
python main.py
This will read data/events.csv and populate the outputs/ directory with clean data, quarantine logs, scores, and the HTML executive report.

3. Launch the Tactical Streamlit Dashboard
Run the interactive interface to visualize maps, reason codes, and filter the top clusters:

Bash
python -m streamlit run app.py
Your default web browser will open automatically displaying the interface.

⏳ Future Improvements (With an Additional 3–5 Hours)
If given an extra 3 to 5 hours to further refine the system, I would implement the following high-value enhancements:

Expanded Input Validation & Edge-Case Testing: Due to the strict project timeline, the system was validated against a single primary input dataset. I would broaden testing to ingest multiple varied datasets, evaluating how the pipeline handles extreme edge cases, diverse sensor distributions, and noisy environments.

Dynamic Clustering Adjustments in UI: Allow operators to interactively tweak the spatial (distance) and temporal (time gap) thresholds directly from the Streamlit sidebar using sliders, automatically re-running the clustering engine in real-time.

Performance Optimization (Spatial Indexing): Implement a KD-Tree or H3 Spatial Indexing mechanism for the clustering algorithm to ensure the pipeline scales efficiently when dealing with millions of live sensor rows instead of hundreds.

Comprehensive Unit Testing & CI/CD: Write a robust testing suite using pytest to strictly validate edge-case filtering in the Data Ingestion pipeline and ensure the mathematical scoring logic never suffers from regression.

Advanced Geospatial Animations: Enhance the Streamlit UI map with a time-slider playback/scrubber feature, allowing tactical users to visualize exactly how an RF cluster expanded, moved, or faded over time.

Dockerization: Containerize the entire application using Docker to guarantee seamless "plug-and-play" deployment across any target machine without manual Python architecture configuration