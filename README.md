# World Cup 2026 End-to-End Data Engineering & BI Pipeline

An end-to-end Data Engineering project that implements a production-style ETL pipeline. The system extracts World Cup match data from a REST API, processes and cleans it using Python, loads it into a PostgreSQL relational database, and visualizes key performance metrics via a Power BI Dashboard.

---

## Project Architecture (Data Flow)

The pipeline follows a simple 3-step ETL process:

```
[API / JSON Files]
         │
         ▼
    1. EXTRACT   --> Gets data from the API (or from local files if the API errors out)
         │
         ▼
    2. TRANSFORM --> Cleans and structures the data using Pandas
         │
         ▼
    3. LOAD      --> Saves the clean data into PostgreSQL using SQLAlchemy
         │
         ▼
[Power BI Dashboard]
```

### How it works:

1. **Extract**: The script fetches tournament data from a football REST API. If the API faces connectivity issues, a local fallback system automatically reads stored JSON files so the script doesn't crash.
2. **Transform**: I use `pandas` to flatten the nested JSON data, handle missing values, and organize everything into clean tables.
3. **Load**: The final data is automatically inserted into a **PostgreSQL** database via `SQLAlchemy`. From there, the database connects directly to **Power BI** for visualization.

## Dashboard Preview
![Dashboard Preview](dashboard.png)

---

## Architecture & Tech Stack
* **Language:** Python 3.x
* **Data Manipulation:** Pandas
* **Database & ORM:** PostgreSQL / SQLAlchemy
* **Cloud Database:** Supabase (managed PostgreSQL, IPv4 Session Pooler)
* **Orchestration:** Apache Airflow (Docker) — automated daily scheduling, retries, and execution history
* **Testing:** pytest (data quality checks)
* **Visualization:** Power BI Desktop (Dark Mode, Containerized Layout)
* **Environment & Security:** `python-dotenv` for isolating API credentials

---

## ETL Flow & Data Pipeline

### 1. Extract
* Designed to connect to a commercial football REST API (`football-data.org`) to fetch raw match schedules and results in JSON format.
* **Hybrid/Mock Implementation:** Since live Cup data is locked behind premium API tiers, the pipeline includes a fallback mechanism that loads local raw JSON snapshots from the `data_raw/` directory, so it can keep running with the last known data if the live API is unavailable.

### 2. Transform (Feature Engineering)
* Cleans data types and standardizes naming conventions using **Pandas**.
* Filters out matches that haven't been played yet (status other than `FINISHED`), so only real results are analyzed.
* Computes business metrics such as **Attack Efficiency** (`eficienta_atac`), which tracks team goals scored.
* Implements conditional logic to flag knockout-stage matches that went into extra time or penalties (`meci_cu_prelungiri`). The current dataset only contains finished group-stage matches (the tournament's knockout stage hasn't been played yet), so this logic is built and tested but hasn't been exercised on real knockout data yet — it will apply automatically once those matches are marked `FINISHED`.

### 3. Load
* Connects securely to a PostgreSQL database using `SQLAlchemy` (originally a local instance, now migrated to a managed cloud instance — see **Cloud Database Migration** below).
* Uses SQLAlchemy's connection pooling for efficient database writes.

---

## Database Schema & Analytical Queries
Once loaded, the data is structured to allow deep SQL analysis. Example queries:

### 1. Top 5 most spectacular matches (by total goals scored)
```sql
SELECT 
    m.id_meci,
    m.faza_competitie,
    eg.nume_echipa AS echipa_gazda,
    eo.nume_echipa AS echipa_oaspete,
    m.eficienta_atac AS total_goluri
FROM meciuri_world_cup m
INNER JOIN echipe eg ON m.id_echipa_gazda = eg.id_echipa
INNER JOIN echipe eo ON m.id_echipa_oaspete = eo.id_echipa
ORDER BY m.eficienta_atac DESC
LIMIT 5;
```

### 2. Average goals scored by competition phase
```sql
SELECT  
    faza_competitie,
    COUNT(*) AS numar_meciuri,
    ROUND(AVG(eficienta_atac), 2) AS medie_goluri_pe_meci
FROM meciuri_world_cup
GROUP BY faza_competitie;
```

### 3. Home teams that scored above the overall tournament average
```sql
SELECT 
    eg.nume_echipa AS echipa_gazda,
    SUM(m.goluri_gazda) AS total_goluri_acasa,
    COUNT(*) AS meciuri_jucate_acasa
FROM meciuri_world_cup m
INNER JOIN echipe eg ON m.id_echipa_gazda = eg.id_echipa
GROUP BY eg.nume_echipa
HAVING AVG(m.goluri_gazda) > (SELECT AVG(goluri_gazda) FROM meciuri_world_cup)
ORDER BY total_goluri_acasa DESC;
```

### 4. Phase-Isolated Goal Rankings (Tracks and ranks the most explosive matches isolated inside each individual tournament phase, filtering out everything except the Top 2 matches per stage.)
```sql
WITH meciuri_rankate AS (
    SELECT 
        m.faza_competitie,
        eg.nume_echipa AS echipa_gazda,
        eo.nume_echipa AS echipa_oaspete,
        m.eficienta_atac AS total_goluri,
        DENSE_RANK() OVER (
            PARTITION BY m.faza_competitie 
            ORDER BY m.eficienta_atac DESC
        ) AS pozitie_top
    FROM meciuri_world_cup m
    INNER JOIN echipe eg ON m.id_echipa_gazda = eg.id_echipa
    INNER JOIN echipe eo ON m.id_echipa_oaspete = eo.id_echipa
)
SELECT * FROM meciuri_rankate 
WHERE pozitie_top <= 2;
```

### 5. Cumulative Team Performance Ledger (Aggregates and merges separate metrics for home and away profiles into a unified database leaderboard, demonstrating dataset blending without data loss.)
```sql
WITH goluri_acasa AS (
    SELECT id_echipa_gazda AS id_echipa, SUM(goluri_gazda) AS goluri FROM meciuri_world_cup GROUP BY id_echipa_gazda
),
goluri_deplasare AS (
    SELECT id_echipa_oaspete AS id_echipa, SUM(goluri_oaspete) AS goluri FROM meciuri_world_cup GROUP BY id_echipa_oaspete
)
SELECT 
    e.nume_echipa,
    COALESCE(ga.goluri, 0) + COALESCE(gd.goluri, 0) AS total_goluri_marcate
FROM echipe e
LEFT JOIN goluri_acasa ga ON e.id_echipa = ga.id_echipa
LEFT JOIN goluri_deplasare gd ON e.id_echipa = gd.id_echipa
ORDER BY total_goluri_marcate DESC;
```

### UPGRADE
To implement industry best practices and ensure data integrity, the PostgreSQL database has been upgraded from a flat table structure to a **Normalized Relational Schema** (Star Schema approach).

### Schema Overview
- **Dimension Table (`echipe`):** Stores unique participating countries to eliminate data redundancy and prevent text-spelling duplication.
- **Fact Table (`meciuri_world_cup`):** Stores analytical metrics and match events, utilizing numeric `FOREIGN KEY` constraints pointing to the teams table.

### Relational Database Diagram
```
+-----------------------------------+
    |             ECHIPE                |  <----+
    +-----------------------------------+       |
    | PK | id_echipa (SERIAL)           |       | 
    |    | nume_echipa (VARCHAR)        |       | For Echipa Gazdă
    +-----------------------------------+       |
                                                |
                                                |
    +-----------------------------------+       |
    |        MECIURI_WORLD_CUP          |       |
    +-----------------------------------+       |
    | PK | id_meci (INT)                |       |
    |    | data_meci (DATE)             |       |
    |    | faza_competitie (VARCHAR)    |       |
    |    | status (VARCHAR)             |       |
    | FK | id_echipa_gazda (INT) -------+-------+
    | FK | id_echipa_oaspete (INT) -------------+ 
    |    | goluri_gazda (INT)                   | For Echipa Oaspete
    |    | goluri_oaspete (INT)                 |
    |    | eficienta_atac (INT)                 |
    |    | meci_cu_prelungiri (BOOLEAN)         |
    |    | scor_final_detaliat (VARCHAR)        |
    +-----------------------------------+
```

### Core Technical Advantages:
1. **Storage Optimization:** Numeric IDs (`INT`) consume significantly less disk space compared to repeated long text strings (`VARCHAR`).
2. **Query Performance:** PostgreSQL indexes and filters numerical keys much faster than text matching.
3. **Data Integrity:** Strict database constraints prevent any accidental data corruption or inconsistent entries.

---

## Power BI Business Insights & Analytics

The interactive dashboard turns raw match data into sports analytics, focusing on team performance and tournament dynamics:

* **Top Performing Teams & Attack Efficiency:** Evaluates which countries dominated the tournament by aggregating goals scored (`eficienta_atac`) per match.
* **Match Intensity & Extra-Time Detection:** Flags matches that went to extra time or penalties (`meci_cu_prelungiri`). This currently applies to knockout-stage matches, which haven't been played yet in the tournament — the current dashboard reflects group-stage data only.
* **Home vs. Away Performance Matrix:** Compares team statistics based on their stadium designation (`echipa_gazda` vs. `echipa_oaspete`), revealing scoring patterns and tournament advantages.
* **Dynamic Tournament Slicers:** Lets users interactively filter by team or match type.

---

## How to Run the Project Locally

1. **Clone the repository:**
```bash
git clone https://github.com/tomarobert-tech/world.cup-etl-pipeline.git
cd world.cup-etl-pipeline
```

2. **Install dependencies:**
```bash
pip install -r requirements.txt
```

3. **Configure your Database:**

Create a `.env` file in the root folder with your PostgreSQL credentials:
```env
DB_USER=your_user
DB_PASSWORD=your_password
DB_HOST=localhost
DB_PORT=5432
DB_DATABASE=your_db_name
```

> **Note:** These are generic instructions for a local PostgreSQL setup. The project is currently configured to run against a cloud-hosted database (Supabase) — see the **Cloud Database Migration** section below for the credentials format actually in use.

4. **Execute the pipeline:**
```bash
python main.py
```

---

## Orchestration

Building on the local setup above, the pipeline now runs automated and orchestrated via Apache Airflow (Docker), instead of being triggered manually via `python main.py`.

- **Schedule:** runs automatically once every 24 hours (`@daily`)
- **Tasks:** Extract → Transform → Load, each isolated with its own retry logic and execution history, visible in the Airflow UI
- **Resilience:** if the extract step fails (e.g., live API access is limited), the pipeline continues automatically using the last valid local snapshot, instead of stopping the whole process
- **Manual runs:** can also be triggered on-demand from the Airflow UI at any time, independent of the daily schedule

Run locally with:
```bash
docker compose up airflow-init
docker compose up -d
```
Then visit `localhost:8080` to view, activate, and trigger the DAG (`world_cup_etl_pipeline`).

---

## Cloud Database Migration

Alongside orchestration, the PostgreSQL database itself has been migrated from a local instance to a managed cloud instance on **Supabase**, making the pipeline fully deployable and accessible from anywhere, not just the local machine it was built on.

- **Connection method:** Session Pooler (IPv4-compatible), instead of Supabase's default direct connection, which is IPv6-only and can fail on networks without IPv6 support.
- **Impact on orchestration:** Removes the need for local-network workarounds (e.g., `host.docker.internal`) previously required for the Airflow containers to reach a locally-hosted database — the cloud endpoint is reachable identically from any environment.
- **Schema:** The same normalized Star Schema (`echipe`, `meciuri_world_cup`) was recreated on the cloud instance via Supabase's SQL Editor, using the existing `upgrade_baza_date.sql` script — no changes to the data model itself.

Update your `.env` (and, if running via Airflow, the `docker-compose.yaml` environment variables) with your own Supabase Session Pooler credentials:

```env
DB_USER=postgres.<your-project-ref>
DB_PASSWORD=<your-database-password>
DB_HOST=aws-0-<region>.pooler.supabase.com
DB_PORT=5432
DB_DATABASE=postgres
```

---

## Testing & Data Quality

The pipeline includes an automated pytest suite (`test_pipeline.py`) that checks data quality after each transform run — schema shape, null checks on critical columns, numeric type validation, and duplicate detection.

Writing these tests surfaced a real data issue: scheduled/future matches (status `TIMED`) were being processed alongside finished matches, producing `NULL` scores and nonsensical computed fields (e.g., `scor_final_detaliat` showing "None-None"). Fixed by filtering to `status == 'FINISHED'` early in `transform.py`, before any downstream calculations.

Run the tests with:
```bash
pip install pytest
pytest test_pipeline.py -v
```

## Idempotent Loading

The load phase uses a full-refresh-then-upsert strategy inside a single database transaction: existing match rows are cleared and reloaded from the current transform output on every run, rather than relying on upsert alone.

This matters because `transform.py` always produces the complete current snapshot (not incremental changes) — a plain `INSERT ... ON CONFLICT` would avoid duplicates, but could never remove rows that no longer belong (e.g., matches later excluded by the `FINISHED` filter above), leaving stale data behind indefinitely. Team records (`echipe`) are handled with a simpler upsert (`ON CONFLICT DO NOTHING`), since teams don't need to be removed between runs.


## Transformation layer (dbt)

The Python ETL loads raw match and team data into PostgreSQL; dbt handles the
transformations on top (ELT):

- **Staging models** (`stg_meciuri`, `stg_echipe`): clean, typed views over the raw tables
- **Mart model** (`mart_clasament_echipe`): team standings with points, goal difference and goals ranking
- **15 schema tests**: uniqueness, nulls, referential integrity (match → team) and accepted match status

![dbt lineage](docs_lineage.png)

Run: `dbt run && dbt test`