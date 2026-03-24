"""
API Controller for O2C Context Graph & LLM Agent
This module serves the static frontend, provides the NetworkX graph data to Cytoscape.js,
and handles the conversational Text-to-SQL pipeline with memory and guardrails.
"""

import os
import sqlite3
import logging
import google.generativeai as genai
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel
from dotenv import load_dotenv
from build_graph import build_o2c_graph

# Initialize logging and load environment variables
logging.basicConfig(level=logging.INFO, format='[LOG] %(message)s')
load_dotenv()

# Configure Gemini API securely via .env file
GENAI_API_KEY = os.environ.get("GEMINI_API_KEY")
if not GENAI_API_KEY:
    logging.warning("GEMINI_API_KEY not found in environment variables.")

genai.configure(api_key=GENAI_API_KEY)

# Initialize the model with zero temperature for deterministic, strictly factual SQL generation
model = genai.GenerativeModel(
    'gemini-2.5-flash',
    generation_config={"temperature": 0.0}
)

app = FastAPI()

# In-memory store for conversational context (maintains recent interactions for pronoun resolution)
conversation_memory = []

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

logging.info("Starting server and initializing in-memory NetworkX graph...")
G = build_o2c_graph()

class ChatRequest(BaseModel):
    message: str

@app.get("/")
def serve_html():
    """Serves the main vanilla JS/HTML frontend interface."""
    return FileResponse("index.html")

@app.get("/api/graph")
def get_graph_data():
    """
    Transforms the NetworkX graph into a format consumable by Cytoscape.js.
    Embeds all underlying dictionary attributes into the nodes for frontend tooltip rendering.
    """
    logging.info("Frontend requested graph data payload.")
    elements = []
    
    for node, data in G.nodes(data=True):
        node_data = {"id": node}
        node_data.update(data)
        elements.append({"data": node_data})
        
    for source, target, data in G.edges(data=True):
        edge_data = {"source": source, "target": target}
        edge_data.update(data)
        elements.append({"data": edge_data})
        
    return elements

@app.post("/api/chat")
def chat_with_agent(req: ChatRequest):
    """
    The core LLM Text-to-SQL pipeline.
    1. Injects schema and recent conversational memory.
    2. Generates and sanitizes a SQL query based on natural language input.
    3. Executes query against SQLite and formats the payload.
    4. Generates a natural language response grounded strictly in the SQL result.
    """
    logging.info(f"Received user query: {req.message}")
    
    # Serialize recent memory to resolve context (e.g., resolving "How many orders did *they* place?")
    history_str = "\n".join([f"User: {m['user']}\nAgent: {m['bot']}" for m in conversation_memory[-3:]])
    
    sys_prompt = f"""
    You are an AI assistant for an SAP Order-to-Cash dataset. 
    Guardrail: If the user asks general knowledge questions, reply EXACTLY with: 'This system is designed to answer questions related to the provided dataset only.'
    
    Recent Conversation History:
    {history_str}
    
    Your database schema (SQLite):
    - customers (id, name)
    - products (id, description)
    - orders (id, customer_id, net_amount, currency)
    - order_items (order_id, item_id, product_id, quantity)
    - deliveries (id, order_id)
    - billing (id, delivery_id, accounting_document, net_amount)
    - journal_entries (accounting_document, reference_document, gl_account, amount)
    
    Relationships to use for JOINs:
    - deliveries.order_id = orders.id
    - billing.delivery_id = deliveries.id
    - journal_entries.accounting_document = billing.accounting_document
    
    CRITICAL SQL RULES:
    1. ALWAYS use LEFT JOIN when tracing flows.
    2. Treat all IDs as STRINGS in your WHERE clause (e.g., WHERE customer_id = '310000108').
    3. PRONOUN RESOLUTION: If the user uses a pronoun ("they", "it", "that customer"), you MUST look at the Conversation History, identify the specific ID they are referring to, and use it in your SQL WHERE clause.
    4. ALWAYS use SQL aliases in your SELECT statement.
    5. Write ONLY the raw SQL query. Start immediately with SELECT. No markdown, no backticks, no explanations.
    6. UNLABELED NUMBERS: If the user provides a raw number (e.g., "91150187") without saying what it is, assume it is either a `billing.id` OR a `journal_entries.reference_document` and search those columns.
    
    The user asked: "{req.message}"
    Write the SQL query now:
    """
    
    logging.info("Asking LLM to generate SQL...")
    
    # Strip markdown formatting to prevent SQLite syntax parsing errors
    raw_llm_text = model.generate_content(sys_prompt).text.strip()
    sql_response = raw_llm_text.replace("```sql", "").replace("```", "").replace("\n", " ").strip()

    # Enforce domain guardrails against non-SQL output
    if "This system is designed" in sql_response or not sql_response.upper().startswith("SELECT"):
        return {"reply": sql_response, "highlight_nodes": []}

    highlight_ids = []

    try:
        conn = sqlite3.connect("o2c.db")
        conn.row_factory = sqlite3.Row  # Preserves column names for dictionary mapping
        cursor = conn.cursor()
        cursor.execute(sql_response)
        
        raw_results = cursor.fetchall()
        results = [dict(row) for row in raw_results] 
        
        # Extract primary/foreign keys to pass back to the frontend for dynamic graph node highlighting
        for row in results:
            for key, item in row.items():
                if item:
                    highlight_ids.append(str(item))
                    
        conn.close()
    except Exception as e:
        logging.error(f"SQL execution failed: {e}")
        return {"reply": "I encountered an error trying to process that data request.", "highlight_nodes": []}

    clean_results = str(results).replace("[", "").replace("]", "").replace("(", "").replace(")", "").replace("'", "")
    
    answer_prompt = f"""
    The user asked: "{req.message}"
    I queried the database, and the exact answer is: {clean_results}
    Write a natural, conversational response answering their question using this data. 
    Rule 1: Assume this data is correct. Do not doubt it.
    Rule 2: Do not say "The database returned". Just answer directly.
    Rule 3: If the data is empty, say you couldn't find a matching record.
    """
    
    final_answer = model.generate_content(answer_prompt).text
    
    # Update rolling context window
    conversation_memory.append({"user": req.message, "bot": final_answer})

    return {
        "reply": final_answer,
        "highlight_nodes": highlight_ids
    }