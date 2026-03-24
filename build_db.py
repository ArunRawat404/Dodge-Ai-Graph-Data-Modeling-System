"""
ETL Pipeline for Relational Querying
This module parses raw SAP JSONL data and normalizes it into a local SQLite database.
The relational structure is optimized for LLM Text-to-SQL generation.
"""

import os
import json
import sqlite3
import logging

logging.basicConfig(level=logging.INFO, format='[LOG] %(message)s')

def load_jsonl(base_folder, file_keyword):
    """Recursively search for and load JSONL files matching a specific keyword."""
    data = []
    for root, dirs, files in os.walk(base_folder):
        if file_keyword in root:
            for file in files:
                if file.endswith('.jsonl'):
                    path = os.path.join(root, file)
                    with open(path, 'r', encoding='utf-8') as f:
                        for line in f:
                            data.append(json.loads(line.strip()))
    return data

def build_sqlite_db(base_folder="sap-o2c-data", db_name="o2c.db"):
    """Constructs the SQLite database and populates it with normalized O2C data."""
    logging.info(f"Connecting to SQLite database: {db_name}")
    conn = sqlite3.connect(db_name)
    cursor = conn.cursor()

    # Define normalized schema optimized for SQL JOINs
    logging.info("Initializing database schema...")
    cursor.executescript('''
        CREATE TABLE IF NOT EXISTS customers (id TEXT PRIMARY KEY, name TEXT);
        CREATE TABLE IF NOT EXISTS products (id TEXT PRIMARY KEY, description TEXT);
        CREATE TABLE IF NOT EXISTS orders (id TEXT PRIMARY KEY, customer_id TEXT, net_amount REAL, currency TEXT);
        CREATE TABLE IF NOT EXISTS order_items (order_id TEXT, item_id TEXT, product_id TEXT, quantity REAL);
        CREATE TABLE IF NOT EXISTS deliveries (id TEXT, order_id TEXT);
        CREATE TABLE IF NOT EXISTS billing (id TEXT, delivery_id TEXT, accounting_document TEXT, net_amount REAL);
        CREATE TABLE IF NOT EXISTS journal_entries (accounting_document TEXT, reference_document TEXT, gl_account TEXT, amount REAL);
    ''')

    logging.info("Loading entity data from local file system...")
    customers = load_jsonl(base_folder, "business_partners")
    products = load_jsonl(base_folder, "product_descriptions") 
    orders = load_jsonl(base_folder, "sales_order_headers")
    order_items = load_jsonl(base_folder, "sales_order_items")
    deliveries = load_jsonl(base_folder, "outbound_delivery_items")
    billing_headers = load_jsonl(base_folder, "billing_document_headers")
    billing_items = load_jsonl(base_folder, "billing_document_items") 
    journal_entries = load_jsonl(base_folder, "journal_entry_items_accounts_receivable")

    logging.info("Executing data insertion operations...")
    
    for cust in customers:
        if cust.get("businessPartner"):
            cursor.execute("INSERT OR IGNORE INTO customers VALUES (?, ?)", 
                           (cust.get("businessPartner"), cust.get("businessPartnerName", "")))
            
    for prod in products:
        if prod.get("product"):
            cursor.execute("INSERT OR IGNORE INTO products VALUES (?, ?)", 
                           (prod.get("product"), prod.get("productDescription", "")))

    for ord in orders:
        if ord.get("salesOrder"):
            cursor.execute("INSERT OR IGNORE INTO orders VALUES (?, ?, ?, ?)", 
                           (ord.get("salesOrder"), ord.get("soldToParty"), ord.get("totalNetAmount", 0), ord.get("transactionCurrency", "")))
            
    for oi in order_items:
        if oi.get("salesOrder"):
            cursor.execute("INSERT INTO order_items VALUES (?, ?, ?, ?)", 
                           (oi.get("salesOrder"), oi.get("salesOrderItem"), oi.get("material"), oi.get("requestedQuantity", 0)))

    for d in deliveries:
        if d.get("deliveryDocument"):
            cursor.execute("INSERT INTO deliveries VALUES (?, ?)", 
                           (d.get("deliveryDocument"), d.get("referenceSdDocument")))

    # Normalize billing data: Merge headers and items to preserve the Delivery -> Billing lineage
    billing_dict = {}
    for bh in billing_headers:
        bid = bh.get("billingDocument")
        if bid:
            billing_dict[bid] = {
                "accounting_doc": bh.get("accountingDocument", ""), 
                "net_amount": bh.get("totalNetAmount", 0), 
                "delivery_id": ""
            }
            
    for bi in billing_items:
        bid = bi.get("billingDocument")
        if bid in billing_dict:
            billing_dict[bid]["delivery_id"] = bi.get("referenceSdDocument", "")

    for bid, data in billing_dict.items():
        cursor.execute("INSERT INTO billing VALUES (?, ?, ?, ?)", 
                       (bid, data["delivery_id"], data["accounting_doc"], data["net_amount"]))

    for je in journal_entries:
        if je.get("accountingDocument"):
            cursor.execute("INSERT INTO journal_entries VALUES (?, ?, ?, ?)", 
                           (je.get("accountingDocument"), je.get("referenceDocument"), je.get("glAccount"), je.get("amountInCompanyCodeCurrency", 0)))

    conn.commit()
    conn.close()
    logging.info("Database generation successfully completed.")

if __name__ == "__main__":
    if os.path.exists("o2c.db"):
        os.remove("o2c.db")
    build_sqlite_db()