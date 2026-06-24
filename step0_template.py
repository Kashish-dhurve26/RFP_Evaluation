import json
import requests
from step1_parse import parse_document
from config import AZURE_OPENAI_ENDPOINT, AZURE_OPENAI_API_KEY, AZURE_OPENAI_API_VERSION, LLM_DEPLOYMENT

# prompt for extracting template structure
EXTRACT_PROMPT = """Analyze this scoring template and extract the structure.

Content:
{content}

Return JSON like this:
{{
    "max_score": <number like 5 or 10>,
    "scoring_guidance": "<how to score>",
    "categories": [
        {{
            "name": "<category>",
            "weight_pct": <decimal like 0.45>,
            "criteria": [
                {{"id": "1.1", "name": "<what to evaluate>", "mandatory": false}}
            ]
        }}
    ]
}}

Look for % signs to find weights. If weights missing, split evenly.
Default max_score to 5 if unclear.
Only set mandatory=true if explicitly marked.

JSON only, no explanation."""


def _ask_llm(prompt):
    url = f"{AZURE_OPENAI_ENDPOINT}openai/deployments/{LLM_DEPLOYMENT}/chat/completions?api-version={AZURE_OPENAI_API_VERSION}"
    hdrs = {"Content-Type": "application/json", "api-key": AZURE_OPENAI_API_KEY}
    body = {"messages": [{"role": "user", "content": prompt}], "temperature": 0, "max_tokens": 4000}
    
    r = requests.post(url, headers=hdrs, json=body)
    r.raise_for_status()
    return r.json()["choices"][0]["message"]["content"]


def _clean_json(txt):
    # sometimes llm wraps in ```json blocks
    txt = txt.strip()
    if txt.startswith("```"):
        txt = txt.split("```")[1]
        if txt.startswith("json"):
            txt = txt[4:]
    return txt.strip()


def parse_template(path):
    print(f"\n[STEP 0] parsing template: {path}")
    
    # grab text via ACU
    print("  extracting content...")
    raw = parse_document(path)
    
    # dont blow up the context window
    if len(raw) > 15000:
        raw = raw[:15000] + "\n...[cut off]"
    
    # have llm figure out the structure
    print("  analyzing with llm...")
    resp = _ask_llm(EXTRACT_PROMPT.format(content=raw))
    resp = _clean_json(resp)
    
    try:
        tmpl = json.loads(resp)
    except json.JSONDecodeError as e:
        print(f"  warn: json parse failed - {e}")
        print(f"  raw: {resp[:300]}")
        tmpl = {
            "max_score": 5,
            "scoring_guidance": "1-5 scale (5=great, 3=ok, 1=bad)",
            "categories": [],
            "parse_error": str(e)
        }
    
    tmpl["source_file"] = path
    tmpl["raw_content_length"] = len(raw)
    
    # quick stats - handle None/string weights
    def safe_wt(c):
        w = c.get("weight_pct", 0)
        if w is None:
            return 0
        if isinstance(w, str):
            w = w.replace("%", "").strip()
            try:
                w = float(w)
                if w > 1:
                    w = w / 100
            except:
                w = 0
        return w or 0
    
    n_criteria = sum(len(c.get("criteria", [])) for c in tmpl.get("categories", []))
    total_wt = sum(safe_wt(c) for c in tmpl.get("categories", []))
    
    print(f"  got {len(tmpl.get('categories', []))} categories, {n_criteria} criteria")
    print(f"  weights add up to {total_wt * 100:.1f}%")
    print(f"  max score: {tmpl.get('max_score', 5)}")
    
    return tmpl


def get_criteria_list(tmpl):
    # flatten everything into one list for easier iteration
    out = []
    for cat in tmpl.get("categories", []):
        for c in cat.get("criteria", []):
            out.append({
                "id": c.get("id", ""),
                "name": c.get("name", ""),
                "category": cat.get("name", ""),
                "category_weight": cat.get("weight_pct", 0),
                "mandatory": c.get("mandatory", False),
            })
    return out


if __name__ == "__main__":
    import sys
    
    fpath = sys.argv[1] if len(sys.argv) > 1 else "Nike_Scoring_Template_Technology.xlsx"
    
    t = parse_template(fpath)
    print(f"\n--- parsed template ---")
    print(json.dumps(t, indent=2))
    
    crit = get_criteria_list(t)
    print(f"\n--- {len(crit)} criteria ---")
    for c in crit[:10]:
        print(f"  [{c['id']}] {c['name'][:60]}...")
    
    with open("template_parsed.json", "w") as f:
        json.dump(t, f, indent=2)
    print("\nsaved to template_parsed.json")
