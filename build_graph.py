"""
ETL Pipeline for Graph Visualization
This module parses raw SAP JSONL data and constructs a NetworkX Directed Graph.
The resulting graph maps the chronological flow of the Order-to-Cash process
and computes network centrality for UI visual weighting.
"""

import os
import json
import logging
import networkx as nx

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

def build_o2c_graph(base_folder="sap-o2c-data"):
    """Constructs a directed graph representing O2C entity relationships."""
    logging.info("Initializing NetworkX Directed Graph...")
    G = nx.DiGraph()

    logging.info("Loading entity data from local file system...")
    customers = load_jsonl(base_folder, "business_partners")
    orders = load_jsonl(base_folder, "sales_order_headers")
    order_items = load_jsonl(base_folder, "sales_order_items")
    delivery_items = load_jsonl(base_folder, "outbound_delivery_items")
    billing_items = load_jsonl(base_folder, "billing_document_items")
    billing_headers = load_jsonl(base_folder, "billing_document_headers")
    journal_entries = load_jsonl(base_folder, "journal_entry_items_accounts_receivable") 

    logging.info("Mapping nodes and directional edges...")

    # Inject entire JSON dictionaries into nodes as kwargs to preserve rich metadata for the frontend
    for c in customers:
        bp_id = c.get("businessPartner")
        if bp_id: 
            G.add_node(bp_id, type="Customer", **c)

    for o in orders:
        so_id = o.get("salesOrder")
        customer_id = o.get("soldToParty")
        if so_id:
            G.add_node(so_id, type="SalesOrder", **o)
            if customer_id: 
                G.add_edge(customer_id, so_id, relationship="PLACED_ORDER")

    for oi in order_items:
        so_id = oi.get("salesOrder")
        material = oi.get("material")
        if so_id and material:
            G.add_node(material, type="Product")
            G.add_edge(so_id, material, relationship="CONTAINS_PRODUCT")

    for di in delivery_items:
        del_id = di.get("deliveryDocument")
        so_id = di.get("referenceSdDocument")
        if del_id and so_id:
            G.add_node(del_id, type="Delivery", **di)
            G.add_edge(del_id, so_id, relationship="FULFILLS_ORDER")

    for bh in billing_headers:
        bill_id = bh.get("billingDocument")
        if bill_id: 
            G.add_node(bill_id, type="BillingDocument", **bh)

    for bi in billing_items:
        bill_id = bi.get("billingDocument")
        del_id = bi.get("referenceSdDocument")
        if bill_id and del_id:
            G.add_edge(bill_id, del_id, relationship="BILLS_DELIVERY")

    for je in journal_entries:
        acc_id = je.get("accountingDocument")
        if acc_id: 
            G.add_node(acc_id, type="JournalEntry", **je)

    # Establish final linkage between billing and accounting
    for bh in billing_headers:
        bill_id = bh.get("billingDocument")
        acc_id = bh.get("accountingDocument")
        if bill_id and acc_id:
            G.add_edge(bill_id, acc_id, relationship="GENERATES_JOURNAL")

    logging.info("Executing network analysis (Degree Centrality)...")
    # Compute centrality to visually highlight major network hubs (e.g., highly ordered products)
    centrality = nx.degree_centrality(G)
    nx.set_node_attributes(G, centrality, 'centrality')

    logging.info(f"Graph Construction Complete | Nodes: {G.number_of_nodes()} | Edges: {G.number_of_edges()}")
    return G

if __name__ == "__main__":
    build_o2c_graph()