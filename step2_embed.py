import json
import time
import requests
from config import (
    AZURE_OPENAI_ENDPOINT, AZURE_OPENAI_API_KEY,
    AZURE_OPENAI_API_VERSION, EMBEDDING_DEPLOYMENT, EMBEDDING_BATCH_SIZE,
)


def embed_texts(texts):
    url = f"{AZURE_OPENAI_ENDPOINT}openai/deployments/{EMBEDDING_DEPLOYMENT}/embeddings?api-version={AZURE_OPENAI_API_VERSION}"
    hdrs = {"Content-Type": "application/json", "api-key": AZURE_OPENAI_API_KEY}
    
    # truncate long texts (model limit)
    payload = {"input": [t[:8000] for t in texts]}
    
    r = requests.post(url, headers=hdrs, json=payload)
    r.raise_for_status()
    
    data = r.json()["data"]
    # sort by index to maintain order
    return [x["embedding"] for x in sorted(data, key=lambda d: d["index"])]


def get_embedding(text):
    return embed_texts([text])[0]


def embed_chunks(chunks):
    print(f"\n[STEP 2] embedding {len(chunks)} chunks...")
    
    result = list(chunks)
    n_batches = (len(chunks) + EMBEDDING_BATCH_SIZE - 1) // EMBEDDING_BATCH_SIZE
    
    for i in range(0, len(chunks), EMBEDDING_BATCH_SIZE):
        batch = result[i:i + EMBEDDING_BATCH_SIZE]
        batch_num = i // EMBEDDING_BATCH_SIZE + 1
        
        print(f"  batch {batch_num}/{n_batches}: {len(batch)} chunks")
        
        texts = [c["text"] for c in batch]
        vecs = embed_texts(texts)
        
        for j, v in enumerate(vecs):
            batch[j]["embedding"] = v
        
        # small delay to avoid rate limiting
        if i + EMBEDDING_BATCH_SIZE < len(chunks):
            time.sleep(0.2)
    
    print(f"  done - vector dim: {len(result[0]['embedding'])}")
    return result


if __name__ == "__main__":
    try:
        with open("chunks_output.json") as f:
            chunks = json.load(f)
        print(f"loaded {len(chunks)} chunks")
    except FileNotFoundError:
        print("no chunks_output.json, using test data")
        chunks = [
            {"chunk_id": f"test_chunk_{i}", "file_name": "test.pdf", "chunk_index": i,
             "text": f"Sample chunk {i} with some content."}
            for i in range(5)
        ]
    
    embedded = embed_chunks(chunks)
    
    # save preview (truncate vectors for readability)
    preview = [{**c, "embedding": c["embedding"][:5]} for c in embedded]
    with open("embedded_chunks_output.json", "w") as f:
        json.dump(preview, f, indent=2)
    
    print(f"\nsaved preview to embedded_chunks_output.json")
    print(f"sample vec: {embedded[0]['embedding'][:5]}")
