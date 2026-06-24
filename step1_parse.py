import json
import os
from azure.ai.contentunderstanding import ContentUnderstandingClient
from azure.core.credentials import AzureKeyCredential
from config import ACU_ENDPOINT, ACU_API_KEY, CHUNK_SIZE, CHUNK_OVERLAP

# mime types 
MIMES = {
    "pdf": "application/pdf",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "xls": "application/vnd.ms-excel",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "png": "image/png",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
}

def _get_client():
    return ContentUnderstandingClient(
        endpoint=ACU_ENDPOINT,
        credential=AzureKeyCredential(ACU_API_KEY),
    )


def parse_document(fpath):
    print(f"\n[STEP 1] parsing: {fpath}")
    
    fname = os.path.basename(fpath)
    ext = fname.lower().rsplit(".", 1)[-1]
    
    # excel needs layout analyzer, rest uses read
    analyzer = "prebuilt-layout" if ext in ("xlsx", "xls") else "prebuilt-read"
    
    with open(fpath, "rb") as f:
        data = f.read()
    
    ctype = MIMES.get(ext, "application/octet-stream")
    
    client = _get_client()
    print(f"  using {analyzer}...")
    
    poller = client.begin_analyze_binary(
        analyzer_id=analyzer,
        binary_input=data,
        content_type=ctype,
    )
    result = poller.result()
    
    if not result:
        raise RuntimeError("ACU returned nothing")
    
    print("  done")
    return _extract_text(result)


def _extract_text(res):
    # try different ways to get text from ACU response
    # the structure varies depending on doc type
    
    if hasattr(res, 'contents') and res.contents:
        parts = []
        for c in res.contents:
            if hasattr(c, 'markdown') and c.markdown:
                parts.append(c.markdown)
            elif hasattr(c, 'paragraphs') and c.paragraphs:
                for p in c.paragraphs:
                    if hasattr(p, 'content') and p.content:
                        parts.append(p.content)
            elif hasattr(c, 'pages') and c.pages:
                for pg in c.pages:
                    if hasattr(pg, 'lines') and pg.lines:
                        for ln in pg.lines:
                            if hasattr(ln, 'content'):
                                parts.append(ln.content)
        if parts:
            return "\n".join(parts)
    
    if hasattr(res, 'content') and res.content:
        return res.content
    
    return str(res)


def chunk_text(text, size=CHUNK_SIZE, overlap=CHUNK_OVERLAP):
    chunks = []
    i = 0
    while i < len(text):
        chunks.append(text[i:i+size])
        i += size - overlap
    print(f"  split into {len(chunks)} chunks")
    return chunks


def parse_and_chunk(fpath, supplier_id="unknown", event_id="unknown"):
    txt = parse_document(fpath)
    print(f"  got {len(txt)} chars")
    
    chunks = chunk_text(txt)
    fname = os.path.basename(fpath)
    
    # clean filename for azure search (only allows alphanum, dash, underscore, equals)
    safe_name = "".join(c if c.isalnum() or c in "-_=" else "_" for c in fname)
    
    return [
        {
            "chunk_id": f"{supplier_id}_{event_id}_{safe_name}_chunk_{i}",
            "file_name": fname,
            "chunk_index": i,
            "text": ch,
        }
        for i, ch in enumerate(chunks)
    ]


if __name__ == "__main__":
    import sys
    
    fp = sys.argv[1] if len(sys.argv) > 1 else "sample.pdf"
    
    if not os.path.exists(fp):
        print(f"file not found: {fp}")
        # make a dummy file for testing
        with open("sample.txt", "w") as f:
            f.write("Sample text for testing. " * 200)
        fp = "sample.txt"
    
    chunks = parse_and_chunk(fp, supplier_id="test_supplier", event_id="test_event")
    
    print(f"\ngot {len(chunks)} chunks")
    print(f"first id: {chunks[0]['chunk_id']}")
    print(f"preview: {chunks[0]['text'][:200]}...")
    
    with open("chunks_output.json", "w") as f:
        json.dump(chunks, f, indent=2)
    print("saved to chunks_output.json")
