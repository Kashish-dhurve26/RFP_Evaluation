import json
import requests
from config import SEARCH_ENDPOINT, SEARCH_API_KEY, SEARCH_INDEX_NAME, EMBEDDING_DIMENSIONS

API_VER = "2024-07-01"


def create_index():
    print(f"\n[SETUP] checking index: {SEARCH_INDEX_NAME}")
    
    url = f"{SEARCH_ENDPOINT}/indexes/{SEARCH_INDEX_NAME}?api-version={API_VER}"
    hdrs = {"Content-Type": "application/json", "api-key": SEARCH_API_KEY}
    
    # see if it already exists
    if requests.get(url, headers=hdrs).status_code == 200:
        print("  already exists")
        return
    
    # nope, create it
    schema = {
        "name": SEARCH_INDEX_NAME,
        "fields": [
            {"name": "chunk_id", "type": "Edm.String", "key": True, "filterable": True},
            {"name": "file_name", "type": "Edm.String", "filterable": True, "searchable": True},
            {"name": "chunk_index", "type": "Edm.Int32", "filterable": True},
            {"name": "supplier_id", "type": "Edm.String", "filterable": True},
            {"name": "evaluation_event_id", "type": "Edm.String", "filterable": True},
            {"name": "text", "type": "Edm.String", "searchable": True, "analyzer": "en.microsoft"},
            {
                "name": "embedding",
                "type": "Collection(Edm.Single)",
                "searchable": True,
                "vectorSearchDimensions": EMBEDDING_DIMENSIONS,
                "vectorSearchProfileName": "vec-profile",
            },
        ],
        "vectorSearch": {
            "algorithms": [{"name": "hnsw-algo", "kind": "hnsw", "hnswParameters": {"metric": "cosine", "m": 4, "efConstruction": 400, "efSearch": 500}}],
            "profiles": [{"name": "vec-profile", "algorithm": "hnsw-algo"}]
        },
        "semantic": {
            "configurations": [{"name": "semantic-cfg", "prioritizedFields": {"contentFields": [{"fieldName": "text"}]}}]
        }
    }
    
    r = requests.put(url, headers=hdrs, json=schema)
    r.raise_for_status()
    print(f"  created {SEARCH_INDEX_NAME}")


def upload_chunks(chunks, supplier_id="default", event_id="default"):
    print(f"\n[STEP 3] uploading {len(chunks)} chunks...")
    
    url = f"{SEARCH_ENDPOINT}/indexes/{SEARCH_INDEX_NAME}/docs/index?api-version={API_VER}"
    hdrs = {"Content-Type": "application/json", "api-key": SEARCH_API_KEY}
    
    docs = [
        {
            "@search.action": "mergeOrUpload",
            "chunk_id": c["chunk_id"],
            "file_name": c["file_name"],
            "chunk_index": c["chunk_index"],
            "text": c["text"],
            "embedding": c["embedding"],
            "supplier_id": supplier_id,
            "evaluation_event_id": event_id,
        }
        for c in chunks
    ]
    
    # upload in batches of 100
    batch_sz = 100
    for i in range(0, len(docs), batch_sz):
        batch = docs[i:i+batch_sz]
        r = requests.post(url, headers=hdrs, json={"value": batch})
        r.raise_for_status()
        
        ok = sum(1 for x in r.json()["value"] if x.get("status"))
        print(f"  batch {i//batch_sz + 1}: {ok}/{len(batch)} ok")
    
    print(f"  done - supplier={supplier_id}, event={event_id}")


if __name__ == "__main__":
    try:
        with open("embedded_chunks_output.json") as f:
            chunks = json.load(f)
        print(f"loaded {len(chunks)} chunks")
    except FileNotFoundError:
        print("no embedded_chunks_output.json, using dummy")
        chunks = [{
            "chunk_id": "test_chunk_0",
            "file_name": "test.pdf",
            "chunk_index": 0,
            "text": "Sample chunk.",
            "embedding": [0.1] * EMBEDDING_DIMENSIONS,
        }]
    
    create_index()
    upload_chunks(chunks, supplier_id="test_supplier", event_id="test_event")
