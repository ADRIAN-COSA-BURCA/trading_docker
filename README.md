# Stock Market Analytics Trading Application

## Design and Implementation of a Stock Market Analytics Web Application

**
Design and Implementation of a Stock Market Analytics Web Application Combining free yFinance Data Retrieval, 
Multi-Timeframe Technical Analysis Scoring, and AI-Generated Stock Trend Insights.
Built using Python, Dash, JavaScript, and SQLite, the platform is fully containerised with Docker,
providing a portable and self-contained environment for analysing stock behaviour, identifying candlestick patterns, 
and delivering AI-driven insights to support investment decision-making.
**


## Project Overview
**The application is a large, multi-module trading research platform rather than a simple stock viewer. 
It combines market data retrieval, technical analysis, financial analysis, valuation, correlation analytics, news aggregation, favourites management,
 UK/US market handling, chart rendering, caching, and database persistence into a unified analytics dashboard.

## Development Philosophy
From the beginning of development, several software engineering principles guided the implementation of the system:
- Modular architecture
- Clean and maintainable code
- Scalability
- Responsive user interface
- Reusable components
PLEASE ADD MORE: ...............


### Important: Core Principles
- **Modularity** — every component separated into small, clean files.
- **Scalability** — architecture ready to grow without rewriting.
- **Adaptability** — easy to extend with new features later.
- **Simplicity** — minimum implementation needed to make it work.
- **OOP principles** — controllers, models, inheritance, clean structure.
- **Consistent UI/UX** — same layout, same colors, same components everywhere.
- **Responsive design** — works on all screen sizes.



Your platform must scale properly on:
- small mobile
- regular mobile
- large mobile
- tablets
- laptops
- desktops
- ultra-wide monitors


1. Overall Architecture
Your project is a single-page Dash web application that:
Uses Dash + Dash Bootstrap Components to define the UI and interactive callbacks.
Uses yfinance and custom data fetcher modules to pull market and company data.
Performs technical, correlation, and financial analysis via dedicated analysis modules.
Persists data to a SQLite database through db.py and db_favorites.py.
Separates layout/visualization logic into ui_layouts.py, ui_components.py, charts.py, tab_layouts.py.
Uses modular callbacks to keep business logic (analysis, DB writes) apart from layout definitions.

Main Backend Controllers
These are the modules that function as the “controllers” in your app, orchestrating data flows and business logic.
main_code.py – Central Application Controller
Role:
This is the main entry point and primary “controller” for the Dash app.
Key responsibilities:
App initialization
Creates the dash.Dash app.
Initializes the database (init_db()) and favorites tables (init_favorites_tables()).
Sets app.layout = create_main_layout() via ui_layouts.py.
Registers global callbacks for UI behavior across all tabs.


Top-level routing of tab content
Callback update_tab_content_from_store(...):
Watches main-tabs and analysis-data-store.
Chooses which tab renderer to call from tab_layouts.py:
render_summary_tab
render_financials_tab
render_analysis_tab
render_charts_tab_optimized
render_candlestick_tab
render_correlation_tab
render_news_tab
For tabs that require analysis data, reconstructs Pandas DataFrames and figures from analysis-data-store



Ticker & news controllers
update_ticker(...): fetches or updates market ticker data via ticker_manager / market_ticker.
update_news_feed(...): fetches news via news_feed.fetch_headlines().
Summary-chart controller
update_summary_chart_lazy(...): fetches time-series data from yfinance depending on selected period buttons and updates the summary price chart.
Favorites controller
Modal and form logic for:
Adding a stock to favorites
Creating/deleting favorite lists
Updating favorites data periodically and on-demand
Rendering favorites table with enriched metrics (price, volume, fundamentals) from both yfinance and DB (db.py, db_favorites.py).



Financials controller
Stores active financial period (annual/quarterly/TTM) in financial-period-store.
Fetches financial data (fetch_financial_data) and stores in financial-data-store.
Calls create_financial_cards_section and create_full_financial_chart to render/update financial cards and modal charts.


Lazy-load controllers
A suite of callbacks that lazy-load computationally expensive content:
Technical charts (load_specific_chart)
Correlation charts (load_specific_correlation_chart)
Candlestick patterns table (load_candlestick_table)
Analysis tables (load_specific_analysis_table)
Summary chart (load_summary_chart)
Intrinsic value card (load_intrinsic_value_analysis)
Financial health analysis (load_financial_health_analysis)
Correlation “key interpretations” cards
Each is wired to a set of -load-btn, -minimize-btn, -close-btn controls in the UI, so the data and figures are only built when needed


analysis_callbacks.py – Analysis Trigger Controller
Role:
Defines the main user-triggered analysis workflow.
Key callback:
register_analysis_callbacks(app) sets up:
handle_analysis_trigger(...)
Inputs:
analyze-button click
stock-symbol value
period-dropdown value
Outputs:
analysis-data-store (core analysis data payload)
company-info UI content (header, error card, etc.)
main-tabs active_tab (e.g., jump to summary-tab)
Workflow:
Validates input and symbol, detects whether it’s a UK stock via uk_stock_utils.is_uk_stock.
Calls perform_analysis(symbol, period) from analysis_controller.py.
If perform_analysis returns an error structure:
Builds a styled Dash error alert/component.
Stores empty {} in analysis-data-store.
On success:
Unpacks the full analysis result: price data, indicators, summary, explanations, company info, candlesticks, RSI figure, etc.
Applies UK-specific price conversion where needed.
Fetches fundamental financial data (fetch_financial_data).
Runs multi-timeframe analysis via multi_timeframe_analysis(...).
Runs correlation / macro risk analysis pipeline:
fetch_correlation_assets
calculate_correlation_matrix
get_macro_risk_gauge_enhanced
generate_correlation_insights
Packages everything into a large dictionary store_data with:
Normalized price and indicators as JSON-serializable dicts + index lists.
Chart figures serialized via .to_json().
Correlation and macro risk metrics and insights.
Writes the results into the DB:
db.upsert_stock
db.bulk_insert_price_series
db.bulk_insert_indicators
db.insert_analysis_result
Builds a company info header (company_info_header) summarizing:
Company name + flag (UK/US)
Current price and daily change %
Final analysis score and recommendation text
Returns:
analysis-data-store: used later by all tab renderers and chart loaders.
company-info: placed in the summary tab layout.
Active tab = "summary-tab".
This module is the main glue between user input, analysis engine, DB, and the rest of the UI.




analysis_controller.py – Analysis Orchestration
Role:
Performs the full technical analysis pipeline and error handling. It is a backend “service” used by analysis_callbacks.py.
Key functions:
perform_analysis(symbol, period)
Validates the symbol (basic format checks).
Uses yfinance.Ticker(symbol) to:
Retrieve basic info to validate existence.
Fetch historical data via fetch_data(symbol, period) (in data_fetchers.py).
Fetch intraday data (ticker.history(period='1d', interval='5m')).
Runs cleaning and validation:
ensure_float_columns, calculate_price_change.
Checks for required columns and sufficient length.
Calculates technical indicators via calculate_all_indicators.
Runs a series of analysis functions from analysis_engine.py:
Golden/Death Cross, EMA, Ichimoku, Bollinger, RSI, MACD, Price Trend, Aroon, MFI, Stochastic, Support/Resistance, ATR, Choppiness.
Detects RSI divergences via detect_all_divergences and merges into scoring.
Aggregates scores with weighted scoring + adaptive weights (adaptive_scoring_with_chop).
Applies bull/bear “flags” amplification to total score.
Builds:
summary_data (tabular breakdown of indicator scores, weights, contributions).
explanations_data (per-indicator text explanations plus Fibonacci levels from get_fibonacci_table_row).
Performs candlestick pattern analysis:
identify_candlestick_patterns and generate_enhanced_pattern_table.
Creates RSI chart via create_rsi_chart.
Returns a tuple with all analysis outputs.
multi_timeframe_analysis(symbol)
Calls perform_analysis for multiple periods (Daily/Weekly/Monthly as 1mo/6mo/2y).
Extracts summary scores and folds them into a compact structure for the analysis tab’s multi-timeframe table.
Error handling helpers:
create_analysis_error_response(...): Builds a uniform, styled Dash error component and wraps it in a standardized list format so analysis_callbacks can recognize it.
get_symbol_suggestions(...): Provides user-friendly suggestions for invalid ticker symbols.
This module is pure backend logic: no direct Dash callbacks, no layout; it just returns data structures.



tab_layouts.py – Tab-Level “Controllers”
Role:
Defines functions that, given already-fetched/processed data, return Dash layouts for each tab. These are used by main_code.update_tab_content_from_store.
Key renderers:
render_summary_tab(company_info_dict, data, period, symbol)
render_analysis_tab(mtfa_data, summary_data, explanations_data)
render_charts_tab_optimized(data, indicators, rsi_fig)
render_candlestick_tab(candlestick_data)
render_news_tab()
render_correlation_tab(stored_data, symbol)
render_financials_tab(stored_data, symbol, info)


Frontend Entry Points
In Dash, the “frontend entry points” are:
The main Dash layout function used by app.layout
Component IDs that define callback inputs/outputs (the interactive surface)
From the shared code:
app.layout = create_main_layout() in main_code.py
Defined in ui_layouts.py (not fully shown here), this is the root component tree.
It includes:
Global nav/header (likely includes ticker, search field, etc.).
main-tabs (dcc.Tabs) with tab IDs:
"summary-tab"
"financials-tab"
"analysis-tab"
"charts-tab"
"candlestick-tab"
"correlation-tab"
"favorites-tab"
"news-tab"
"currency-tab"
Various dcc.Store components:
analysis-data-store
summary-chart-data-store
charts-data-store
candlestick-data-store
correlation-charts-data-store
analysis-tables-data-store
financial-data-store
financial-health-data-store
intrinsic-value-data-store
active-tab-store
favorites-refresh, etc.
Cards, controls, and sections for ticker, favorites, financials, news, etc.


# User Interface Architecture

The application exposes the following top-level tabs:

* Market Summary
* Financials
* Analysis Scorecard
* Technical Charts
* Candlestick Patterns
* Correlation Analysis
* News
* Currency
* Favourite Stocks

---

# Evolution of the Platform

The platform was developed incrementally through several stages:

1. Technical Analysis Dashboard
2. Financial Analysis Extension
3. Correlation and Macro-Risk Analytics
4. Favourites and Database Persistence
5. News Aggregation and Caching
6. UK Market Support
7. Performance Optimisations

   * Lazy Rendering
   * Data Caching
   * Reduced Callback Overhead
   

Technical Analysis Dashboard Core: Established foundational yFinance data ingestion pipelines, indicator calculators, and basic interactive visualization layouts.

Financial Analysis Extension: Integrated company financial reporting cards, growth metrics, and calculation frameworks for fundamental values (such as intrinsic value modeling).

Correlation and Macro-Risk Analytics: Added multi-asset comparison engines, rolling correlation charts, macro-risk gauge visualizers, and automated mathematical matrix insights.

Favorites & Persistence Architecture: Introduced an SQLite database subsystem (trading_data.db) managed via Write-Ahead Logging (WAL) to capture watchlists, portfolio assets, and historical run tracking.

Caching Layers & Prewarm Subsystem: Optimized performance by introducing file-based pickle caching, LRU memory caches, and a background multi-threaded prewarm pipeline (prewarm.py) running on startup to minimize real-time API latency.

This iterative development approach reflects continual refactoring and expansion based on real-world usage requirements.

---

## Phase 1 – Project Conception

The project began by identifying a dissertation topic that combined practical value with technical complexity.

Several possible ideas were evaluated before:
- Web development
- Database systems
- Artificial Intelligence
- Cloud computing
- Software Engineering
- DevOps



## Phase 2 – Development Environment Setup

Before implementing any functionality, the complete development environment was prepared.


The initial technology stack consisted of:
- PYTHON
 - DASH
- HTML5
- CSS3
- JavaScript
- SQLite DB 


YOU CAN ADD  MORE PHASES HERE.....





### DOCKER SET UP AND GITHUB SET UP

#### GitHub
GitHub is used as the central version-control and DevOps platform for this project. All source code, Docker configuration files, database schema are stored in a structured GitHub repository, enabling professional development practices such as branching, issue tracking, and collaborative workflows. By combining GitHub with Docker, the entire application becomes portable and reproducible, allowing examiners to run the system on any machine with a single command. This integration demonstrates modern software engineering principles and significantly enhances the maintainability, transparency, and professional quality of the project.

**GitHub Implemented (Project Timeline)**

**Stage 1 — Start of Development**
- Create GitHub repository
- Push initial folder structure

https://github.com/ADRIAN-COSA-BURCA/trading_docker.git

commands:
git remote add origin https://github.com/ADRIAN-COSA-BURCA/trading_docker.git
git branch -M main
git push -u origin main


Whenever we do changes to the project run these commands:
git add .
git commit -m "describe your change here"
git push



## final project structure:

C:.
|   .dockerignore
|   .env
|   .gitignore
|   ai_engine.py
|   analysis_callbacks.py
|   analysis_controller.py
|   analysis_engine.py
|   candlestick_logic.py
|   charts.py
|   correlation_analysis.py
|   data_fetchers.py
|   data_processors.py
|   db.py
|   db_favorites.py
|   divergence.py
|   docker-compose.yml
|   Dockerfile
|   main_code.py
|   market_ticker.py
|   news_feed.py
|   requirements.txt
|   start.bat
|   stop.bat
|   tab_layouts.py
|   ui_components.py
|   ui_layouts.py
|   uk_stock_utils.py
|
+---.git
|   |   COMMIT_EDITMSG
|   |   config
|   |   description
|   |   HEAD
|   |   index
|   |
|
+---assets
|       styles.css
|       worldnews.png
|
+---data
|       trading_data.db
|
\---news_cache
    \---feeds




## Application Connections and Dependency Graph
main_code.py links the layout templates to background calculations via client-side reactive storage pipelines (dcc.Store objects).

┌───────────────────────┐
                  │      main_code.py     │
                  │  (Super-Orchestrator) │
                  └───────────┬───────────┘
            ┌─────────────────┼─────────────────┐
            ▼                 ▼                 ▼
     ┌─────────────┐   ┌─────────────┐   ┌─────────────────────────┐
     │ui_layouts.py│   │tab_layouts.py  │  analysis_callbacks.py  │
     └──────┬──────┘   └──────┬──────┘   └──────────┬──────────────┘
            │                 │                     │
            ▼                 ▼                     ▼
   [Global Frame]    [Dynamic Views]      [Explicit Button Triggers]
            │                 │                     │
            └─────────────────┼─────────────────────┘
                              ▼
               ┌─────────────────────────────┐
               │ data_fetchers / engines / db│
               └─────────────────────────────┘



## Folder / Module Structure
At project root trading1 you effectively have a single Dash app plus supporting modules:
App entry / orchestration
main_code.py – creates the Dash app, sets layout, and contains most callbacks.
analysis_callbacks.py – registers the main “Analyze” callback on the app.
Analysis pipeline
analysis_controller.py – orchestrates technical analysis, validation, error responses.
analysis_engine.py – individual indicator analysis and scoring helpers (imported where needed).
candlestick_logic.py – candlestick detection + table data building.
divergence.py – RSI divergence detection.
ai_engine.py – presumably additional AI logic (not shown in context).
Data access / processing
data_fetchers.py – calls to yfinance and possibly other APIs; marketing index constants like MARKET_INDICES.
data_processors.py – indicator calculation, data cleaning, Fibonacci, etc.
correlation_analysis.py – correlation matrices, macro risk gauge, multi-asset comparison.
news_feed.py – fetches headlines.
market_ticker.py – ticker-specific data and UI helpers, uses data_fetchers.
Persistence
db.py – main SQLite interface (stock metadata, price series, indicators, analysis snapshots).
db_favorites.py – favorites lists and associated utilities.
trading_data.db – SQLite database file.
UI layout / components
ui_layouts.py – top-level layouts (e.g., create_main_layout, summary layout, intrinsic value, etc.).
ui_components.py – reusable UI pieces (cards, modals, charts for financials, news, etc.).
tab_layouts.py – per-tab renderers that compose layouts from ui_layouts, ui_components, charts, and others.
Other
uk_stock_utils.py – helpers for detecting/formatting UK stocks.
assets/ – static assets (CSS, JS) used by Dash.
news_cache/ – cached news.
.env – secrets/config.
.venv/ – virtual environment.
requirements.txt – Python dependencies.
The code uses flat modules instead of packages, but the logical layering is still quite clear.
 
2. High-Level Dependency Graph
Textually:
UI entry / controllers
main_code.py
imports and calls:
ui_layouts.create_main_layout, create_stats_card_grid
tab_layouts render functions
analysis_callbacks.register_analysis_callbacks
charts, correlation_analysis, data_fetchers, data_processors, market_ticker, db, db_favorites, news_feed, uk_stock_utils, etc.
analysis_callbacks.py
imports:
analysis_controller.perform_analysis, analysis_controller.multi_timeframe_analysis
correlation_analysis.fetch_correlation_assets, calculate_correlation_matrix, get_macro_risk_gauge_enhanced, generate_correlation_insights
data_fetchers.fetch_financial_data
uk_stock_utils
db
tab_layouts.py
imports:
ui_layouts (summary layout, intrinsic value, financial health, etc.)
ui_components (cards, news tab content)
charts (various chart builders)
analysis_engine (star import – for potential advanced tab logic)
candlestick_logic
correlation_analysis (fetching/macro analysis)
data_processors
data_fetchers
news_feed
uk_stock_utils
Backend / data pipeline
analysis_controller.py
imports:
divergence, candlestick_logic
charts.create_rsi_chart
data_fetchers.fetch_data, data_fetchers.calculate_price_change
data_processors (ensure floats, all indicators, Fibonacci)
analysis_engine (detailed indicator analysis and scoring)
yfinance, pandas, plotly.graph_objects
market_ticker.py
imports:
data_fetchers.MARKET_INDICES, data_fetchers.get_market_status
yfinance
dash.html
data_fetchers.py / data_processors.py / correlation_analysis.py / news_feed.py
use yfinance, pandas, numpy, scipy, sklearn, etc.
Database
db.py, db_favorites.py
imported by:
main_code.py
analysis_callbacks.py
anywhere else that persists/reads.


### Perfect Modular Architecture
Your structure shows:   DESCRIBE HERE WHY.................

##
SQLITE DATABASE INCLUDED; 
DASH APLICATION; 
Favorites tables WITH FAVORITES STOCKS; 


##
WHEN WE START APPLICATION WE HAVE THIS: 

Starting Trading Analysis Platform...
✅ SQLite DB initialized at: C:\trading\trading1\trading_data.db
✅ Ticker data refreshed at 18:43:42
✅ Initial ticker data loaded
✅ Favorites tables initialized
🌐 Starting Dash application...


##  Dash is running on http://127.0.0.1:8050/




## ui_layouts.py: Page/tab-level layout assemblers ; Functions that assemble full layouts from components
## ui_components.py: Reusable UI building blocksCards, gauges, charts, indicators — individual pieces




# Core Functional Capabilities

## Price and Volume Analysis

Provides historical price analysis, volume analysis, and summary visualisations.

**Module:**

* `charts.py`

---

## Technical Indicator Analysis

Supports a broad range of technical indicators, including:

* RSI (Relative Strength Index)
* MACD
* Bollinger Bands
* Stochastic Oscillator
* Aroon Indicator
* Money Flow Index (MFI)
* Exponential Moving Averages (EMA)
* Ichimoku Cloud
* Average True Range (ATR)
* Choppiness Index

**Module:**

* `analysis_engine.py`

---

## Candlestick Pattern Recognition

Provides candlestick pattern detection and validation workflows.

**Module:**

* `candlestick_logic.py`

---

## Multi-Timeframe Analysis

Supports:

* Multi-timeframe scoring
* Indicator interpretation
* Analysis explanation tables

**Module:**

* `tab_layouts.py`

---

## Financial Analysis and Valuation

Provides:

* Financial statement analysis
* Financial health scoring
* Intrinsic value estimation workflows

**Module:**

* `data_fetchers.py`

---

## Correlation and Diversification Analytics

Supports:

* Asset correlation analysis
* Rolling correlation calculations
* Macro-risk assessment
* Diversification analysis
* Multi-asset comparison
* UK-specific market comparison logic

**Module:**

* `correlation_analysis.py`

---

The Ingestion Sequence: data_fetchers.py pulls market information from yFinance and interacts with uk_stock_utils.py to check for exchange modifications if the ticker represents a UK asset.

The Calculation Sequence: analysis_controller.py ingests this clean data stream, calling individual mathematical formulas in analysis_engine.py to evaluate patterns (RSI, Ichimoku, Bollinger Bands).

The Reactive Layer: analysis_callbacks.py coordinates these evaluations, commits historical records to db.py, caches payloads, and populates dcc.Store targets.

The Render Subsystem: tab_layouts.py acts as a sub-controller for presentation, mapping active states to the physical view grids defined inside ui_layouts.py







## News Aggregation

Aggregates financial news from multiple RSS feeds with caching support.

**Module:**

* `news_feed.py`

---

## Favourites Management

Provides:

* Favourite stock watchlists
* Periodic refresh mechanisms
* Database-backed persistence

---

# Software Architecture

The application follows a semi-layered modular architecture.

## Main Components

### Application Orchestration

**Module:**

* `main_code.py`

Responsibilities:

* Coordinates application workflows
* Handles callback registration
* Integrates analysis results
* Acts as the central orchestration layer

---

### User Interface Layer

**Modules:**

* `ui_layouts.py`
* `tab_layouts.py`

Responsibilities:

* Layout generation
* Tab rendering
* Lazy-loaded content panels
* User interaction components

---

### news about tech and economy - news fetcher

* `news_feed.py`


### News Cache

**Directory:**

* `news_cache/`

Provides file-based RSS caching to improve performance and reduce network requests.

---


### Chart Rendering Layer

**Module:**

* `charts.py`

Responsibilities:

* Plotly chart generation
* Technical indicator visualisation
* Market data rendering

---

### Data Acquisition Layer

**Module:**

* `data_fetchers.py`

Responsibilities:

* Market data retrieval
* Financial data retrieval
* Intraday data collection
* External API integration

---

### Analysis Layer

**Module:**

* `analysis_engine.py`

Responsibilities:

* Indicator calculations
* Scoring logic
* Technical analysis interpretation

---

### Pattern Recognition Layer

**Module:**

* `candlestick_logic.py`

Responsibilities:

* Candlestick pattern detection
* Validation workflows

---

### Relationship Analytics Layer

**Module:**

* `correlation_analysis.py`

Responsibilities:

* Correlation analysis
* Diversification metrics
* Macro-risk interpretation

---

# Persistence and Operational Support

## Database Layer

### Analysis and Storage

**Modules:**

* `db.py`
* `db_favorites.py`

Responsibilities:

* Analysis storage
* Favourites persistence
* Historical data management

---

### Local Database

**Database:**

* `trading_data.db`

Provides local SQLite persistence.

---

### News Cache

**Directory:**

* `news_cache/`

Provides file-based RSS caching to improve performance and reduce network requests.

---

### Front-End Styling

**Assets:**

* `assets/styles.css`

Provides custom styling beyond standard Dash and Bootstrap components.

---

# Technology Stack

The application is built using:

* Python
* Dash
* Plotly
* yFinance
* Pandas
* SQLite 
* Bootstrap Components
* HTML
* JavaScript

### Runtime Workflow

1. Retrieve market, financial, and news data.
2. Process data into Pandas DataFrames.
3. Compute indicators and analysis scores.
4. Store intermediate results in `dcc.Store`.
5. Render content through modular tab components.
6. Persist selected information into the database.

---


candlestick_logic.py: is a focused domain module: 
it detects single-, double-, and triple-candle patterns, applies simple volume gating, 
and transforms results into a UI-friendly validation table that also includes an interpretation of the latest candle.


charts.py: is your visual rendering library for technical charts, correlation charts, macro gauge visuals,
 and comparison plots, while market_ticker.py provides a live header-ticker 
 subsystem with concurrent yfinance fetches and short-lived cache layers.



correlation_analysis.py: is much larger and more ambitious: it handles fetching of comparison assets, 
return-based correlation analysis, beta validation, sector inference, macro-risk interpretation, 
and text insight generation, making it one of the most strategically important but also most overloaded modules in the codebase.


db_favorites.py: is a small persistence module around SQLite favourites lists and stocks, 
news_feed.py: is an aggressively cached RSS aggregation service,
uk_stock_utils.py: is a UK-market specialization layer for conversion, validation, formatting, and cache management;





The dependency picture is clearer now: 
analysis_controller.py directly depends on candlestick_logic.py for pattern generation 
and on charts.py for RSI-divergence rendering, 
so both modules are currently part of the core analysis pipeline rather than optional presentation helpers.


main_code.py imports almost every one of these modules directly, 
including charts.py, candlestick_logic.py, correlation_analysis.py, market_ticker.py, news_feed.py, uk_stock_utils.py, 
and db_favorites.py, which confirms that the app entrypoint is still acting as a super-orchestrator.



db.py: is clearly designed as the long-term persistence backbone: 
it centralises connection handling, enables SQLite foreign keys plus WAL mode, initialises the main schema, 
and provides CRUD helpers for stocks, price series, indicators, financials, analysis snapshots, and favourites-list retrieval.

# Performance Optimisation Strategy

A significant architectural design choice is the use of **lazy loading**.

Heavy sections such as:

* Financial Analysis
* Technical Charts
* Analysis Tables

include:

* Load controls
* Minimise controls
* Close controls

This ensures expensive content is only rendered when required, reducing memory usage and improving responsiveness.

---

### SYSTEM FLOW
DESCRIBE SYSTEM FLOW HERE :
AT LEAST 7 PHASES:.......................





# Architectural Strengths

The platform demonstrates several key strengths:

## Modular Design

Clear separation of concerns across modules.

## Feature Breadth

Supports technical, financial, and correlation analysis in a unified platform.

## Performance Awareness

Lazy loading and caching reduce Dash rendering overhead.

## Market Flexibility

Supports both UK and US market workflows.

## Advanced Analytics

Includes:

* Financial health visualisations
* Correlation interpretation
* Macro-risk analysis
* Diversification insights

## Supporting Subsystems

Integrated:

* News aggregation
* Favourites management
* Database persistence

The architecture clearly reflects progressive enhancement through real-world use cases.

---

#Upgrade implemented: AI Short-Term Trend Estimate and docker implementation
-implementation of AI feature OPENAI (I HAVE PLACED THE OPENAI PRIVATE KEY IN THE .env document).
-AI insight card with 5 relevant bullets points about the specific stock analysed in Market Summary with a minimal-invasive plan; 



## last upgrade implemented: 
-Docker Containerization implemented
-all required files for were created - analyse the project structure above; 
-Persistence Mapping done: Since init_db() writes directly to an SQLite engine, Dockerfile configuration must map 
a persistent shared directory path (VOLUME ["/app/data"]) to prevent relational favorite tables or analysis limits from resetting whenever a container restarts.
-folder /data was created and the database file trading_data.db was moved; 
-i have tried and moved to another pc and works perfectly - that was the main purpose - portability to any pc


## requirements.txt
dash==4.3.0
dash-bootstrap-components==2.0.4
plotly==6.8.0
pandas==3.0.3
pandas-ta==0.4.71b0
numpy==2.2.6
yfinance==1.4.1
openai==2.44.0
python-dotenv==1.2.2
psutil==7.2.2
feedparser==6.0.12
scipy==1.18.0
scikit-learn==1.9.0
subtitle==2.3
gunicorn==23.0.0
requests==2.34.2





## Dividend Yield Unit Handling & AI Materiality Threshold
- `data_fetchers.normalize_dividend_yield_pct(info)` normalises `yfinance` `dividendYield` into percentage points (e.g. `0.33` for `0.33%`, `0.89` for `0.89%`, `4.74` for `4.74%`), cross-checking against `trailingAnnualDividendYield` (decimal fraction) or `dividendRate / price` so sub-1% US yields are never inflated 100×.
- The Consumer Defensive valuation adjustment in `data_fetchers.py` converts that percentage back to a decimal (`div_yield_pct / 100.0`) before applying its PE multiplier.
- For AI commentary only, `ai_engine.DIVIDEND_YIELD_MIN_PCT = 3.5` omits yields below `3.5%` so bullets focus on material dividend payers (e.g. `BP.L` at `4.74%` is included, while `AAPL` at `0.33%` and `MSFT` at `0.89%` are omitted). No UI tab currently renders a standalone dividend-yield card.

## Summary
The project has followed a structured and iterative development process from initial concept to a fully functioning platform.
Beginning with careful planning, environment preparation, and modular architecture, the system has gradually evolved through successive implementation phases, incorporating backend development,
 database design, containerisation, version control, user interface enhancements, and future AI integration.
The current implementation provides a solid foundation for future enhancements and represents a significant progression from the original project concept.
This document serves as an initial development history of the project and will form the basis for more comprehensive technical documentation in later stages of the dissertation.



