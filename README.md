# NSW EV Charging Infrastructure Analysis

An end-to-end data analysis project that examines the availability and distribution of electric vehicle (EV) charging infrastructure across New South Wales, Australia.

The project combines public charging-station data from Open Charge Map with Australian vehicle-registration data to explore charger availability, charging speeds, operational status, EV adoption by postcode, and areas that may be underserved by public charging infrastructure. The processed data is analysed in Python and presented through Power BI dashboards.

## Project objectives

This project was created to answer practical questions for EV drivers, councils, and infrastructure planners, including:

- Where are public EV charging stations located across NSW?
- What connector types and charging speeds are available?
- Which charging stations are currently operational?
- How many connectors are available at each station?
- Which NSW postcodes have relatively high EV ownership but no recorded public chargers?
- Where could new charging infrastructure have the greatest value?

## Dashboard

The main Power BI report is available in two formats:

- `NSW Charging Infrastructure.pbix` — interactive Power BI report
- `NSW Charging Infrastructure.pdf` — exported dashboard for quick viewing

Additional Power BI development files are included as `03-Starter-Sales Analysis.pbix` and `04-Starter-Sales Analysis.pbix`.

## Data pipeline

```text
Open Charge Map API                 Australian vehicle registrations
          |                                      |
      extract.py                    data/raw/road_vehicles_australia.csv
          |                                      |
 Timestamped raw JSON                       EDA.ipynb
          |                                      |
       clean.py                                  |
          |                                      |
 stations.csv + connections.csv     ev_registrations_nsw.csv
          \____________________   ____________________/
                               \ /
                    coverage_gap_postcodes.csv
                               |
                         Power BI dashboard
```

## Current processed datasets

| Dataset | Rows | Description |
| --- | ---: | --- |
| `stations.csv` | 260 | One row per NSW charging station, including location, operator, status, connector count, maximum power, and data freshness. |
| `connections.csv` | 477 | One row per charging connection, including plug type, current type, power, quantity, status, and derived speed tier. |
| `ev_registrations_nsw.csv` | 567 | NSW EV counts, total passenger vehicles, and EV share by postcode. |
| `coverage_gap_postcodes.csv` | 15 | Highest-priority postcodes with more than 50 EVs and no charger represented in the station data. |

These counts reflect the processed files currently included in the project and will change when the source data is refreshed.

## Charging-speed classification

Connections are grouped by their rated power:

| Speed tier | Power |
| --- | ---: |
| Slow | Less than 22 kW |
| Fast | 22 to less than 50 kW |
| Rapid | 50 to less than 150 kW |
| Ultra-Rapid | 150 kW or greater |
| Unknown | Power value is missing or invalid |

## Project structure

```text
Project_0/
|-- data/
|   |-- raw/
|   |   |-- extraction_log.csv
|   |   |-- ocm_NSW_<timestamp>.json
|   |   `-- road_vehicles_australia.csv
|   `-- processed/
|       |-- stations.csv
|       |-- connections.csv
|       |-- ev_registrations_nsw.csv
|       `-- coverage_gap_postcodes.csv
|-- extract.py
|-- clean.py
|-- EDA.ipynb
|-- NSW Charging Infrastructure.pbix
|-- NSW Charging Infrastructure.pdf
|-- requirements.txt
|-- .env.example
`-- .gitignore
```

## Getting started

### Prerequisites

- Python 3.10 or later
- Power BI Desktop to open the `.pbix` files
- An Open Charge Map API key to refresh charging-station data

### 1. Create a virtual environment

Windows PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

macOS or Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 2. Install dependencies

```bash
pip install -r requirements.txt
```

### 3. Configure the API key

Copy `.env.example` to `.env` and replace the placeholder with your Open Charge Map API key:

```env
OCM_API_KEY=your_key_here
```

The `.env` file is excluded from Git and should not be committed.

### 4. Extract charging-station data

Run the extractor from the project root:

```bash
python extract.py
```

By default, the script requests up to 5,000 points of interest within the NSW bounding box. A different limit can be supplied if required:

```bash
python extract.py --maxresults 1000
```

The extractor:

- requests charging locations from the Open Charge Map API;
- retries failed requests with exponential backoff;
- filters the response to NSW records;
- saves a timestamped JSON file in `data/raw/`; and
- appends run details to `data/raw/extraction_log.csv`.

### 5. Clean and transform the data

To clean the latest extracted JSON file:

```bash
python clean.py
```

To process a specific extract:

```bash
python clean.py --input data/raw/ocm_NSW_YYYYMMDD_HHMMSS.json
```

The cleaning pipeline removes duplicate stations and records without coordinates, standardises NSW labels and categorical values, parses dates, calculates data staleness, separates stations from connections, and derives the charging-speed tier. It then writes `stations.csv` and `connections.csv` to `data/processed/`.

### 6. Run the exploratory analysis

Open `EDA.ipynb` in Jupyter Notebook, JupyterLab, or VS Code and run the cells in order. The notebook:

- inspects the station and connector datasets;
- aggregates NSW battery and fuel-cell EV registrations by postcode;
- calculates EV share of passenger vehicles; and
- identifies high-EV postcodes without a represented charging station.

### 7. Open the Power BI report

Open `NSW Charging Infrastructure.pbix` in Power BI Desktop. If the project has been moved, update the Power Query data-source paths so they point to the CSV files under `data/processed/`, then refresh the report.

## Data sources

- **Open Charge Map** — charging-station locations, operators, operational status, connector types, and power ratings.
- **Australian road-vehicle registration data** — passenger-vehicle and battery/fuel-cell electric-vehicle counts by NSW postcode.

Refer to the original providers for the applicable data licences, definitions, and update schedules.

## Data-quality notes

- Open Charge Map is community-maintained, so individual locations may be incomplete, duplicated, outdated, or missing power and status information.
- A station's presence in the source data does not guarantee current availability.
- `days_since_update` indicates the age of the last recorded status update, not necessarily the age of the physical charger.
- Coverage gaps are postcode-level indicators. A charger near a postcode boundary may serve residents even if no station is recorded inside that postcode.
- The coverage-gap output is filtered to postcodes with more than 50 registered EVs and currently retains the 15 highest-EV results.
- EV registration totals and charging-station records may represent different reporting dates.
- The analysis supports infrastructure screening and prioritisation; it is not a substitute for site-level demand modelling, grid-capacity assessment, land-use review, or field verification.

## Technologies used

- Python
- pandas
- Requests
- python-dotenv
- Jupyter Notebook
- Power BI
- Open Charge Map API

## Future improvements

- Automate EV-registration processing in a standalone script.
- Add geospatial distance analysis instead of relying only on postcode matching.
- Include population, traffic volume, road-corridor, dwelling, tourism, and grid-capacity data.
- Track infrastructure changes across multiple extraction dates.
- Add automated data-validation tests and pipeline checks.
- Replace local Power BI file paths with parameters for easier reuse.

## Author

Created as a portfolio project focused on EV adoption, charging accessibility, data engineering, and infrastructure planning in New South Wales.
