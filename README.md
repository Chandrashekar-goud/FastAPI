# Grainger Inventory Intelligence — POC

AI-powered inventory Q&A using **FastAPI + MCP + Groq (Llama 3.1 8B)**.  
Ask natural-language questions about stock levels, suppliers, and purchase orders
across 5 simulated Grainger distribution centers.

---

## Architecture at a Glance

```
demo_ui.html (browser)
       │  POST /chat
       ▼
  FastAPI (main.py)
       │  tool-calling loop
       ▼
  MCP Tools (mcp_server.py)   ←→   SQLite DB (grainger.db)
       │  tool results
       ▼
  Groq API – Llama 3.1 8B
       │  natural language answer
       ▼
  FastAPI response → browser
```

---

## Prerequisites

| Requirement | Version |
|---|---|
| Python | 3.11 or 3.12 |
| pip | Latest |
| Groq API key | Free at [console.groq.com](https://console.groq.com) |

---

## Setup (one-time, ~5 minutes)

### 1. Clone / create the project folder

```bash
mkdir grainger_poc && cd grainger_poc
# Copy all the project files here
```

### 2. Create and activate a virtual environment

```bash
python -m venv venv

# macOS / Linux:
source venv/bin/activate

# Windows:
venv\Scripts\activate
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Set up your Groq API key

```bash
cp .env.example .env
```

Then open `.env` and replace `your_groq_api_key_here` with your actual key.

Get a free key at **https://console.groq.com** (takes ~60 seconds, no credit card).

```
GROQ_API_KEY=gsk_xxxxxxxxxxxxxxxx
DATABASE_URL=sqlite:///./grainger.db
```

### 5. Seed the database

```bash
python seed_data.py
```

Expected output:
```
Cleared existing data.
Seeded 6 suppliers.
Seeded 5 warehouses.
Seeded 50 products.
Seeded 250 inventory records.
Seeded 40 purchase orders.

✅ Database seeded successfully! Ready to demo.

📊 Inventory Summary:
   Total records : 250
   Low stock     : ~75  (30%)
   Out of stock  : ~20
```

---

## Running the App

### Start the FastAPI server

```bash
python main.py
```

Or with auto-reload during development:

```bash
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

Server starts at: **http://localhost:8000**

### Open the demo UI

Open `demo_ui.html` directly in your browser (double-click the file, or drag it into Chrome/Firefox). No extra server needed — it's a single HTML file.

---

## API Reference

The FastAPI server exposes these endpoints (also available via Swagger UI at **http://localhost:8000/docs**):

| Endpoint | Method | Description |
|---|---|---|
| `/chat` | POST | Main LLM chat endpoint |
| `/health` | GET | Health check |
| `/warehouses` | GET | List all warehouses |
| `/products` | GET | List/search product catalog |
| `/inventory` | GET | Query inventory records |
| `/query-logs` | GET | View LLM audit trail |

### Example: Call /chat directly

```bash
curl -X POST http://localhost:8000/chat \
  -H "Content-Type: application/json" \
  -d '{"message": "Which items in Chicago are below reorder point?"}'
```

Response:
```json
{
  "answer": "There are 14 items in the Chicago (CHI) warehouse below reorder point...",
  "tool_called": "get_low_stock_items",
  "tool_args": {"warehouse_id": "CHI"},
  "session_id": "...",
  "latency_ms": 842
}
```

---

## MCP Tools

The LLM can call these tools to answer questions:

| Tool | What it does |
|---|---|
| `get_low_stock_items` | Items at/below reorder point, filter by warehouse or category |
| `get_inventory_by_product` | Stock levels for a product across all warehouses |
| `get_warehouse_summary` | Aggregate health stats for one warehouse |
| `get_open_purchase_orders` | Pending/confirmed/shipped POs |
| `get_supplier_reliability` | Supplier score + recent PO history |
| `search_products` | Fuzzy-search the product catalog |

---

## Demo Script (for the business team)

Suggested flow for a 10-minute demo:

1. **Open the UI** — show the 5 warehouses and categories in the side panels

2. **First query** (simple, impactful):  
   *"Which items in the Chicago warehouse are below reorder point?"*  
   → Shows tool call, real data, natural language summary

3. **Warehouse health**:  
   *"Give me a health summary for the Atlanta warehouse"*  
   → Shows percentage scores, critical count by category

4. **Cross-warehouse**:  
   *"How many safety gloves do we have across all warehouses?"*  
   → Shows the product lookup tool, warehouse breakdown

5. **Supplier intelligence**:  
   *"How reliable is Honeywell as a supplier?"*  
   → Shows reliability score, PO history

6. **Point to the Audit Trail** (right panel) — every query logged with tool name and latency

7. **Open http://localhost:8000/docs** — show the production-ready API structure

---

## Project Structure

```
grainger_poc/
├── main.py          # FastAPI app, /chat endpoint, Groq integration
├── mcp_server.py    # All MCP tool definitions
├── models.py        # SQLAlchemy ORM models (6 tables)
├── database.py      # SQLite engine + session factory
├── seed_data.py     # Generates 50 products × 5 warehouses of realistic data
├── demo_ui.html     # Single-file browser chat UI (no build step)
├── requirements.txt
└── .env.example
```

---

## Scaling to Production

When moving from POC to production, the same architecture scales cleanly:

| Layer | POC | Production |
|---|---|---|
| Database | SQLite | PostgreSQL (RDS / Cloud SQL) |
| LLM | Groq free tier | Groq paid / AWS Bedrock / Azure OpenAI |
| Transport | HTTP | WebSockets for streaming |
| Auth | None | OAuth2 / API keys |
| Frontend | Single HTML file | React app |
| Deployment | Local | Docker → ECS / Cloud Run |

The MCP tool definitions require **zero changes** — only the infrastructure around them changes.

---

## Troubleshooting

**`ModuleNotFoundError`** — Make sure your venv is activated (`source venv/bin/activate`)

**`AuthenticationError` from Groq** — Check your `.env` file has a valid `GROQ_API_KEY`

**UI shows "Could not connect to API"** — Make sure `python main.py` is running on port 8000

**Empty responses** — Run `python seed_data.py` first to populate the database
