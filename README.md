# O2C Context Graph & AI Query Agent

An LLM-powered context graph system that unifies fragmented SAP Order-to-Cash (O2C) data, allowing users to explore relationships visually and query the system using natural language.

<div align="center">
  <img src="img/dodge_1.png" alt="Graph Interface Demo" width="48%">
  <img src="img/dodge_2.png" alt="Chat Query Demo" width="48%">
   <img src="img/dodge_3.png" alt="Chat Query Demo" width="96%">
</div>

<div align="center">

  <img src="img/dodge_4.png" alt="Chat Query Demo" width="96%">
</div>

## 🏗️ Architecture Decisions

To prioritize speed, lightweight deployment, and accuracy, the system uses a split-backend architecture:
1. **Graph Layer (Visuals):** `NetworkX` loads the JSONL dataset into an in-memory directed graph. This is served via FastAPI to a Vanilla JS/HTML frontend utilizing `Cytoscape.js` for instant, lag-free physics rendering.
2. **Relational Query Layer (LLM Logic):** While graph databases are great for visual traversal, LLMs have been trained exponentially more on **SQL**. Therefore, the data is highly normalized into an in-memory **SQLite** database. 

When a user asks a question, the LLM translates the Natural Language into SQL (using strict `LEFT JOIN` paths to handle broken O2C flows), executes it, translates the raw data back into conversational text, and passes the targeted Node IDs back to the frontend for dynamic UI highlighting.

## 🗄️ Tech Stack
* **Backend:** Python, FastAPI, Uvicorn
* **Database & Graphs:** SQLite (LLM querying), NetworkX (UI graph mapping & math)
* **Frontend:** Vanilla HTML/CSS/JS, Cytoscape.js (No heavy frameworks required)
* **LLM Provider:** Google Gemini API (gemini-2.5-flash) via native SDK

## 🧠 LLM Prompting Strategy & Guardrails

The system utilizes a strict **Two-Step Prompting Pipeline**:

**1. The NL2SQL Agent (Strict Context):**
Translates user intent to SQL. It is strictly injected with the SQLite schema and forced to a `0.0` temperature to ensure deterministic, factual output.
* *Guardrail:* The prompt strictly rejects out-of-domain prompts: *"If the user asks general knowledge questions, reply EXACTLY with: 'This system is designed to answer questions related to the provided dataset only.'"*

**2. The Text-Generation Agent (Data Grounding):**
Takes the raw SQL dictionary and translates it into UI text.
* Assume the data is correct.
* Answer directly without using robotic preambles like "The database says..."

## ✨ Bonus Extensions Implemented
* **Natural language to SQL translation:** Fully functional handling of complex multi-table joins.
* **Highlighting nodes referenced in responses:** The LLM passes found primary keys back to the frontend, triggering an automatic Cytoscape camera zoom and opening the targeted metadata card.
* **Conversation Memory:** The API maintains a rolling context window of the last 3 interactions, allowing the LLM to accurately resolve pronouns (e.g., "How many orders did *they* place?").
* **Advanced Graph Analysis:** Uses NetworkX to calculate the `Degree Centrality` of every entity upon initialization, passing the math to the frontend to visually scale up "important" bottleneck nodes (like highly-ordered products).

## 🚀 How to Run Locally

1. **Install requirements:**
   ```bash
   pip install -r requirements.txt

2. **Environment Setup:**
Create a .env file in the root directory and add your API key:

   ```text
   GEMINI_API_KEY=your_api_key_here

3. **Build the Database:**
Construct the SQLite database from the raw .jsonl files:

   ```bash
   python build_db.py

4. **Start the Server:**
   ```bash
   uvicorn main:app --reload

5. **Start the Server:**
Open your browser to http://127.0.0.1:8000/
   ```bash
   uvicorn main:app --reload