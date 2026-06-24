import json
import requests
from step2_embed import get_embedding
from config import SEARCH_ENDPOINT, SEARCH_API_KEY, SEARCH_INDEX_NAME, TOP_K_RESULTS

API_VER = "2024-07-01"


def search(query, supplier_id=None, event_id=None, top_k=TOP_K_RESULTS):
    # truncate long queries for display
    disp = query[:80] + "..." if len(query) > 80 else query
    print(f"\n[STEP 4] searching: '{disp}'")
    
    url = f"{SEARCH_ENDPOINT}/indexes/{SEARCH_INDEX_NAME}/docs/search?api-version={API_VER}"
    hdrs = {"Content-Type": "application/json", "api-key": SEARCH_API_KEY}
    
    print("  embedding query...")
    qvec = get_embedding(query)
    
    # build filter if supplier/event specified
    filters = []
    if supplier_id:
        filters.append(f"supplier_id eq '{supplier_id}'")
    if event_id:
        filters.append(f"evaluation_event_id eq '{event_id}'")
    
    payload = {
        "search": query,
        "vectorQueries": [{"kind": "vector", "vector": qvec, "fields": "embedding", "k": top_k * 2}],
        "select": "chunk_id,file_name,chunk_index,text,supplier_id",
        "top": top_k,
        "count": True,
    }
    
    if filters:
        payload["filter"] = " and ".join(filters)
    
    r = requests.post(url, headers=hdrs, json=payload)
    
    # semantic might not be configured, thats ok
    if r.status_code == 400:
        print("  warn: basic search only (no semantic)")
    
    r.raise_for_status()
    
    data = r.json()
    hits = data.get("value", [])
    total = data.get("@odata.count", "?")
    
    print(f"  found {len(hits)} results (total: {total})")
    
    results = []
    for i, h in enumerate(hits):
        item = {
            "rank": i + 1,
            "chunk_id": h.get("chunk_id"),
            "file_name": h.get("file_name"),
            "chunk_index": h.get("chunk_index", 0),
            "text": h.get("text", ""),
            "score": round(h.get("@search.score", 0), 4),
            "reranker_score": round(h.get("@search.rerankerScore", 0), 4) if h.get("@search.rerankerScore") else None,
        }
        results.append(item)
        
        preview = item["text"][:100].replace("\n", " ")
        print(f"  [{i+1}] {item['file_name']} | score={item['score']} | {preview}...")
    
    return results


def get_evidence(criteria, supplier_id, event_id):
    print(f"\n{'='*60}")
    print(f"getting evidence for {len(criteria)} criteria")
    print(f"supplier={supplier_id} | event={event_id}")
    print(f"{'='*60}")
    
    evidence = {}
    for c in criteria:
        evidence[c] = search(c, supplier_id=supplier_id, event_id=event_id, top_k=TOP_K_RESULTS)
    
    return evidence


if __name__ == "__main__":
    test_queries = [
        "ISO 27001 compliance and certification",
        "Incident response plan and SLA",
        "Data encryption standards",
    ]
    
    ev = get_evidence(test_queries, supplier_id="test_supplier", event_id="test_event")
    
    with open("search_results.json", "w") as f:
        json.dump(ev, f, indent=2)
    
    print(f"\nsaved to search_results.json")
    
    for q, snips in ev.items():
        print(f"\n{q}:")
        for s in snips:
            print(f"  [{s['rank']}] {s['text'][:120].replace(chr(10), ' ')}...")
