# ACU Supplier Evaluation Pipeline

End-to-end supplier document evaluation using Azure Content Understanding, Azure AI Search, and GPT-4o.

## Architecture

```
Template (Excel) ──► Step 0: Parse Template ──► Categories/Criteria
                                                      │
Document (PDF) ──► Step 1: Parse (ACU) ───────────────┤
                        │                             │
                        ▼                             │
                   Step 2: Embed (text-embedding-3)   │
                        │                             │
                        ▼                             │
                   Step 3: Store (AI Search)          │
                        │                             │
                        ▼                             ▼
                   Step 4: Search ◄─────── Criteria Queries
                        │
                        ▼
                   Step 5: Score (GPT-4o)
                        │
                        ▼
                   Step 6: Insights
                        │
                        ▼
                   Evaluation Report (JSON)
```

## Setup

```bash
pip install -r requirements.txt
```

Update credentials in `config.py`.

## Usage

### Full Pipeline with Scoring Template

```bash
python main.py --file supplier_doc.pdf --template scoring_template.xlsx --supplier vendor_001 --supplier-name "Acme Corp" --event eval_2024
```

### Search Only (No Scoring)

```bash
python main.py --file document.pdf --supplier supplier_001 --event eval_001
```

### Individual Steps

```bash
python step0_template.py template.xlsx    # Parse template only
python step1_parse.py document.pdf        # Parse document only
```

## Output

Full evaluation produces `evaluation_{supplier}_{event}.json`:

```json
{
  "metadata": { ... },
  "scoring_summary": {
    "total_weighted_score": 78.5,
    "max_possible": 100,
    "categories": [ ... ]
  },
  "scores": [
    {
      "criterion_id": "1.1",
      "criterion_name": "ISO 27001 compliance",
      "score": 4,
      "confidence": "high",
      "comments": "..."
    }
  ],
  "insights": {
    "status": "Qualified",
    "strengths": [ ... ],
    "weaknesses": [ ... ],
    "risk_flags": [ ... ],
    "clarification_questions": [ ... ]
  }
}
```

## Files

- `config.py` - Azure credentials and settings
- `step0_template.py` - Parse scoring template (ACU + LLM)
- `step1_parse.py` - Parse documents with ACU
- `step2_embed.py` - Generate embeddings
- `step3_store.py` - Store in Azure AI Search
- `step4_search.py` - Hybrid search retrieval
- `step5_score.py` - LLM scoring and insights
- `main.py` - Full pipeline orchestrator
