# uses llm to score each criterion based on evidence from search

import json
import requests
from config import AZURE_OPENAI_ENDPOINT, AZURE_OPENAI_API_KEY, AZURE_OPENAI_API_VERSION, LLM_DEPLOYMENT

# prompt for scoring a single criterion - supports half-points and detailed output
SCORE_PROMPT = """You are an expert procurement analyst evaluating a supplier.

CRITERION: "{criterion_name}"
CATEGORY: {category}
MAX SCORE: {max_score}
SCORING GUIDANCE: {guidance}

EVIDENCE FROM SUPPLIER DOCUMENTS:
{evidence}

SCORING SCALE (use 0.5 increments):
- {max_score}.0 = Exceeds expectations, exceptional DIRECT evidence with exact quotes
- {high_score} = Strong DIRECT evidence, meets all requirements explicitly stated
- {mid_score} = Partial evidence, some requirements addressed but gaps exist  
- {low_score} = Indirect/inferred evidence only, criterion not directly addressed
- 1.0-1.5 = No relevant evidence, or evidence contradicts criterion

Return JSON:
{{
    "score": <1.0 to {max_score}, use 0.5 increments like 3.5, 4.5>,
    "confidence": "<high|medium|low>",
    "evidence_used": "<EXACT quote copied from evidence above that supports score - if no direct evidence, say 'No direct evidence found'>",
    "evidence_source": "<file name where evidence was found>",
    "comments": "<detailed 3-4 sentence explanation of score with specific examples>",
    "gaps": "<specific missing information that would improve score, or null if none>"
}}

IMPORTANT:
- Score based ONLY on evidence provided - DO NOT use general knowledge or assumptions
- If evidence doesn't DIRECTLY address the criterion, score 2.0-3.0 max with low confidence
- If no relevant evidence at all, score 1.0-2.0 with low confidence
- Use half-points (3.5, 4.5) for nuanced scoring
- ONLY quote text that actually appears in the evidence above - do not fabricate quotes
- Be skeptical: "multi-region" does NOT equal "multi-environment (Dev/Test/Prod)"
- Note the source file for traceability

JSON only, no markdown."""


# prompt for generating comprehensive summary insights
INSIGHTS_PROMPT = """You are a senior procurement analyst preparing an executive summary for supplier evaluation.

SUPPLIER: {supplier_name}
OVERALL SCORE: {total_score}/{max_total}

DETAILED SCORES BY CRITERION:
{scored_criteria}

CATEGORY SUMMARY:
{category_summary}

Analyze the scores and generate a comprehensive evaluation report.

Return JSON:
{{
    "status": "<Qualified|Not Qualified|Needs Review>",
    "summary": "<4-5 sentence executive summary covering overall fit, key strengths, main concerns, and recommendation>",
    
    "strengths": [
        {{
            "title": "<strength theme>",
            "criteria": ["1.1", "1.3"],
            "summary": "<detailed explanation with specific evidence, 2-3 sentences>"
        }}
    ],
    
    "weaknesses": [
        {{
            "title": "<weakness theme>",
            "criteria": ["2.3", "2.4"],
            "details": [
                {{
                    "criterionId": "2.3",
                    "criterionName": "<name>",
                    "score": 2.5,
                    "reason": "<specific reason for low score, what's missing>"
                }}
            ]
        }}
    ],
    
    "risk_flags": [
        {{
            "type": "<commercial|operational|security|dependency|compliance>",
            "severity": "<high|medium|low>",
            "title": "<concise risk title>",
            "description": "<detailed risk description, 2-3 sentences>",
            "related_criteria": ["2.4", "2.5"],
            "mitigation": "<suggested action to address>"
        }}
    ],
    
    "clarification_questions": [
        {{
            "id": 1,
            "topic": "<topic area>",
            "question": "<specific, actionable question for supplier>",
            "related_criteria": ["criterion ids"],
            "priority": "<high|medium|low>"
        }}
    ]
}}

RULES:
- Generate 5-8 strengths (scores >= 4.5)
- Generate weaknesses for ALL scores < 3.5 with per-criterion breakdown
- Generate 4-6 risk flags based on patterns (low commercial scores = commercial risk, etc.)
- Generate 8-10 clarification questions prioritized by score gaps
- Be specific - reference actual criterion names and scores
- Questions should be actionable and help fill evidence gaps

JSON only, no markdown."""


def _llm_call(prompt, max_tokens=2000):
    url = f"{AZURE_OPENAI_ENDPOINT}openai/deployments/{LLM_DEPLOYMENT}/chat/completions?api-version={AZURE_OPENAI_API_VERSION}"
    hdrs = {"Content-Type": "application/json", "api-key": AZURE_OPENAI_API_KEY}
    body = {"messages": [{"role": "user", "content": prompt}], "temperature": 0, "max_tokens": max_tokens}
    
    r = requests.post(url, headers=hdrs, json=body)
    r.raise_for_status()
    return r.json()["choices"][0]["message"]["content"]


def _parse_json(txt):
    txt = txt.strip()
    if txt.startswith("```"):
        txt = txt.split("```")[1]
        if txt.startswith("json"):
            txt = txt[4:]
    txt = txt.strip()
    
    try:
        return json.loads(txt)
    except json.JSONDecodeError:
        return {"error": "json parse failed", "raw": txt[:500]}


def _score_one(criterion, evidence, tmpl):
    max_sc = tmpl.get("max_score", 5)
    guidance = tmpl.get("scoring_guidance", "1-5 scale (5=exceeds expectations, 3=meets, 1=below)")
    
    # format evidence snippets with source info
    ev_parts = []
    for i, e in enumerate(evidence[:6]):  # use top 6 results
        fname = e.get("file_name", "unknown")
        chunk_idx = e.get("chunk_index", "?")
        text = e.get("text", "")[:1000]  # longer snippets for better context
        ev_parts.append(f"[{i+1}] SOURCE: {fname} (chunk {chunk_idx})\n{text}")
    
    ev_text = "\n\n---\n\n".join(ev_parts) if ev_parts else "No evidence found in supplier documents."
    
    prompt = SCORE_PROMPT.format(
        criterion_name=criterion.get("name", ""),
        category=criterion.get("category", ""),
        max_score=max_sc,
        high_score=max_sc - 0.5,
        mid_score=max_sc // 2 + 1,
        low_score=max_sc // 2,
        guidance=guidance,
        evidence=ev_text,
    )
    
    resp = _llm_call(prompt, max_tokens=800)
    res = _parse_json(resp)
    
    # ensure score is a number and handle half-points
    if "score" in res:
        try:
            res["score"] = float(res["score"])
            # round to nearest 0.5
            res["score"] = round(res["score"] * 2) / 2
        except:
            res["score"] = 1.0
    
    # attach metadata
    res["criterion_id"] = criterion.get("id", "")
    res["criterion_name"] = criterion.get("name", "")
    res["category"] = criterion.get("category", "")
    res["max_score"] = max_sc
    res["evidence_count"] = len(evidence)
    
    # track which files contributed evidence
    res["source_files"] = list(set(e.get("file_name", "") for e in evidence[:6] if e.get("file_name")))
    
    return res


def score_all_criteria(criteria, evidence_map, tmpl):
    print(f"\n[STEP 5] scoring {len(criteria)} criteria...")
    
    scores = []
    for i, c in enumerate(criteria):
        name = c.get("name", "")
        cid = c.get("id", str(i+1))
        
        ev = evidence_map.get(name, [])
        
        print(f"  [{i+1}/{len(criteria)}] {cid}: {name[:50]}...")
        
        res = _score_one(c, ev, tmpl)
        scores.append(res)
        
        sc = res.get("score", "?")
        conf = res.get("confidence", "?")
        print(f"    -> {sc}/{tmpl.get('max_score', 5)} ({conf})")
    
    return scores


def calculate_totals(scores, tmpl):
    max_sc = tmpl.get("max_score", 5)
    cats = {}
    
    for s in scores:
        cat = s.get("category", "Other")
        if cat not in cats:
            cats[cat] = {"scores": [], "weight": 0}
        cats[cat]["scores"].append(s.get("score", 0))
    
    # get weights from template - handle None/string values
    def safe_wt(val):
        if val is None:
            return 0
        if isinstance(val, str):
            val = val.replace("%", "").strip()
            try:
                val = float(val)
                if val > 1:
                    val = val / 100
            except:
                val = 0
        return val or 0
    
    for c in tmpl.get("categories", []):
        nm = c.get("name", "")
        if nm in cats:
            cats[nm]["weight"] = safe_wt(c.get("weight_pct", 0))
    
    # calc averages
    results = []
    total = 0
    
    for nm, data in cats.items():
        avg = sum(s or 0 for s in data["scores"]) / len(data["scores"]) if data["scores"] else 0
        wt = data["weight"] or 0
        weighted = (avg / max_sc) * (wt * 100)
        total += weighted
        
        # calculate category percentage and verdict
        cat_pct = (avg / max_sc) * 100
        if cat_pct >= 80:
            verdict = "Strong"
        elif cat_pct >= 60:
            verdict = "Adequate"
        elif cat_pct >= 40:
            verdict = "Weak"
        else:
            verdict = "Critical"
        
        results.append({
            "name": nm,
            "weight_pct": round(wt * 100, 1),
            "average_score": round(avg, 2),
            "weighted_score": round(weighted, 2),
            "max_possible": round(wt * 100, 1),
            "category_pct": round(cat_pct, 1),
            "verdict": verdict,
            "criteria_count": len(data["scores"]),
            "high_scores": len([s for s in data["scores"] if (s or 0) >= 4.5]),
            "low_scores": len([s for s in data["scores"] if (s or 0) < 3.0]),
        })
    
    # calculate coverage percentage
    all_scores = [s.get("score", 0) or 0 for s in scores]
    coverage = len([s for s in all_scores if s >= 3.0]) / len(all_scores) * 100 if all_scores else 0
    
    return {
        "total_weighted_score": round(total, 2),
        "max_possible": 100,
        "coverage_pct": round(coverage, 1),
        "categories": sorted(results, key=lambda x: x.get("weight_pct", 0), reverse=True),
    }


def generate_insights(scores, totals, supplier_name, tmpl):
    print(f"\n[STEP 6] generating comprehensive insights...")
    
    max_sc = tmpl.get("max_score", 5)
    
    # detailed score listing with all info
    scored_txt = "\n".join([
        f"[{s.get('criterion_id', '?')}] {s.get('criterion_name', '')}: "
        f"{s.get('score', '?')}/{max_sc} | confidence: {s.get('confidence', '?')} | "
        f"sources: {', '.join(s.get('source_files', [])[:2]) or 'none'}\n"
        f"   Comment: {s.get('comments', 'N/A')[:150]}\n"
        f"   Gaps: {s.get('gaps', 'None')}"
        for s in scores
    ])
    
    # category summary for context
    cat_summary = "\n".join([
        f"- {c.get('name', '?')}: avg {c.get('average_score', 0)}/5, weight {c.get('weight_pct', 0)}%, "
        f"weighted score {c.get('weighted_score', 0)}"
        for c in totals.get("categories", [])
    ])
    
    prompt = INSIGHTS_PROMPT.format(
        supplier_name=supplier_name,
        total_score=totals.get("total_weighted_score", 0),
        max_total=totals.get("max_possible", 100),
        scored_criteria=scored_txt,
        category_summary=cat_summary,
    )
    
    resp = _llm_call(prompt, max_tokens=4000)
    insights = _parse_json(resp)
    
    # add metadata about evaluation
    insights["evaluation_metadata"] = {
        "model": LLM_DEPLOYMENT,
        "criteria_scored": len(scores),
        "high_scores": len([s for s in scores if (s.get("score") or 0) >= 4.5]),
        "low_scores": len([s for s in scores if (s.get("score") or 0) < 3.0]),
        "avg_confidence": _calc_confidence_score(scores),
    }
    
    print(f"  status: {insights.get('status', 'unknown')}")
    print(f"  strengths: {len(insights.get('strengths', []))}")
    print(f"  weaknesses: {len(insights.get('weaknesses', []))}")
    print(f"  risk_flags: {len(insights.get('risk_flags', []))}")
    print(f"  questions: {len(insights.get('clarification_questions', []))}")
    
    return insights


def _calc_confidence_score(scores):
    conf_map = {"high": 3, "medium": 2, "low": 1}
    total = sum(conf_map.get(s.get("confidence", "low"), 1) for s in scores)
    avg = total / len(scores) if scores else 0
    if avg >= 2.5:
        return "high"
    elif avg >= 1.5:
        return "medium"
    return "low"


if __name__ == "__main__":
    # quick test
    test_crit = [
        {"id": "1.1", "name": "ISO 27001 compliance", "category": "Security"},
        {"id": "1.2", "name": "Data encryption", "category": "Security"},
    ]
    
    test_ev = {
        "ISO 27001 compliance": [{"text": "We are ISO 27001 certified since 2020."}],
        "Data encryption": [{"text": "All data encrypted with AES-256."}],
    }
    
    test_tmpl = {"max_score": 5, "scoring_guidance": "1-5 scale", "categories": []}
    
    sc = score_all_criteria(test_crit, test_ev, test_tmpl)
    print(json.dumps(sc, indent=2))
