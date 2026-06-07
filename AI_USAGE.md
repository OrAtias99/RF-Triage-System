# 🤖 AI Usage in Development

This document outlines the AI development tools used during the creation of the RF-Triage-System, including specific use cases, benefits, and limitations encountered during the process.

## 🛠️ AI Tools Used
* **Large Language Models (LLMs):** Google Gemini / ChatGPT  / Claude (used for architecture brainstorming, generating synthetic test data, and structuring modular code).

---

## 💡 Concrete Examples of AI Usage

During the development lifecycle, AI was utilized strategically to accelerate non-core tasks, frame architecture, and align the implementation with industry best practices:

1. **Synthetic Data Generation for Edge-Case Testing:**
   To test the "Hard Quarantine" logic without exposing real data, I used the AI to generate a synthetic `events.csv` file. I specifically prompted the AI to inject edge cases such as missing timestamps, negative frequencies (`-10.0 MHz`), and invalid coordinates to ensure the data ingestion pipeline correctly isolated these rows into `quarantine.csv`.

2. **Iterative Architectural Evolution (9 Development Versions):**
   The system underwent **9 distinct architectural versions** before reaching its final production state. Throughout this iterative process, I used the AI to review intermediate outputs, identify system bottlenecks, and refine the architecture as new feature ideas emerged. For example, instead of a single monolithic script, the AI helped restructure the project into a modular pipeline separating Ingestion, Spatiotemporal Clustering, and Scoring. It also assisted in migrating from simple sorting to a mature dual-axis operational prioritization matrix utilizing traceable alphanumeric **Reason Codes** for tactical triage.

3. **Translating Operational Logic into Mathematical Formulas:**
   I utilized the AI to bridge the gap between abstract operational requirements and concrete Python code. I described how the system needed to weigh the "confidence" of an RF cluster based on the number of reporting sensors and the total duration of the signal. The AI helped formulate the normalized, weighted equations and translated them into clean vectorized `numpy` mathematical operations.

4. **Refactoring, Code Optimization & Inline Documentation:**
   Once the core algorithms were functioning, I used the AI to perform a code-review and optimization pass. It identified areas where the spatiotemporal loops could be optimized using `pandas` vectorized grouping instead of inefficient row-by-row iterations (`iterrows`). Additionally, the AI generated standardized Sphinx-style docstrings and clear inline comments for complex code blocks to ensure future maintainability.

5. **Streamlit Boilerplate & UI Layout:**
   I used the AI to generate the initial structural boilerplate for the Streamlit dashboard (e.g., configuring page layout to "wide", setting up sidebars, and structuring the Folium map integration). This allowed me to focus my time on writing the core mathematical scoring and clustering logic rather than UI syntax.

---

## ⚠️ AI Shortcoming & Correction

While helpful, the AI was not infallible and occasionally produced code or data that broke the pipeline. 

**The Incorrect Suggestion:**
When generating the synthetic `events.csv` test file, I asked the AI to simulate rows with missing GPS coordinates (`lat` and `lon`). The AI generated the rows using four consecutive commas (e.g., `E006,2026-05-25,S4,2400.00,,,,150,100,unknown,-80`). 

**How I Detected It:**
When I ran `main.py`, the pipeline instantly crashed during the `pandas.read_csv()` ingestion phase. The terminal threw a critical error: 
`[CRITICAL ERROR] Pipeline crashed: Error tokenizing data. C error: Expected 11 fields in line 7, saw 12`.

**How I Corrected It:**
I analyzed the pandas traceback and realized the AI's string manipulation was flawed. The header had 11 columns, but four consecutive commas (`,,,,`) created empty fields that pushed the column count to 12. I manually opened the CSV, removed the extra commas to match the correct schema (using `,,,` instead), saved the file, and re-ran the pipeline. The ingestion worked perfectly thereafter, proving the importance of manually auditing AI-generated data structures.