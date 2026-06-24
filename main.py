import argparse
import json
import glob
import os
from datetime import datetime

from step0_template import parse_template, get_criteria_list
from step1_parse import parse_and_chunk
from step2_embed import embed_chunks
from step3_store import create_index, upload_chunks
from step4_search import get_evidence
from step5_score import score_all_criteria, calculate_totals, generate_insights


def run_full_pipeline(doc_paths, template_path, supplier_id, event_id, supplier_name=None):
    supplier_name = supplier_name or supplier_id
    
    print("\nACU Supplier Evaluation")
    print(f"docs: {len(doc_paths)} files")
    for p in doc_paths:
        print(f"  - {os.path.basename(p)}")
    print(f"template: {template_path}")
    print(f"supplier: {supplier_name} ({supplier_id})")
    print(f"event: {event_id}")
    
    # step 0: parse the scoring template
    tmpl = parse_template(template_path)
    criteria = get_criteria_list(tmpl)
    
    if not criteria:
        print("\nwarn: no criteria found in template, using defaults")
        criteria = [
            {"id": "1.1", "name": "ISO 27001 compliance", "category": "Security"},
            {"id": "1.2", "name": "Data encryption", "category": "Security"},
            {"id": "2.1", "name": "Service availability SLA", "category": "Reliability"},
        ]
        tmpl = {"max_score": 5, "scoring_guidance": "1-5 scale", "categories": []}
    
    # step 1: parse all docs and chunk
    all_chunks = []
    for dp in doc_paths:
        chunks = parse_and_chunk(dp, supplier_id=supplier_id, event_id=event_id)
        all_chunks.extend(chunks)
    print(f"\n  total chunks: {len(all_chunks)}")
    
    # step 2: embeddings
    embedded = embed_chunks(all_chunks)
    
    # step 3: upload to search
    create_index()
    upload_chunks(embedded, supplier_id=supplier_id, event_id=event_id)
    
    # step 4: find evidence for each criterion
    crit_names = [c["name"] for c in criteria]
    evidence = get_evidence(crit_names, supplier_id=supplier_id, event_id=event_id)
    
    # step 5: score everything
    scores = score_all_criteria(criteria, evidence, tmpl)
    totals = calculate_totals(scores, tmpl)
    
    # step 6: generate insights
    insights = generate_insights(scores, totals, supplier_name, tmpl)
    
    # build output
    out = {
        "metadata": {
            "supplier_id": supplier_id,
            "supplier_name": supplier_name,
            "event_id": event_id,
            "documents": [os.path.basename(dp) for dp in doc_paths],
            "documents_count": len(doc_paths),
            "template": os.path.basename(template_path),
            "timestamp": datetime.now().isoformat(),
            "chunks_processed": len(all_chunks),
            "criteria_evaluated": len(criteria),
            "pipeline_version": "2.0",
        },
        "scoring_summary": totals,
        "scores": scores,
        "insights": insights,
        "template_structure": tmpl,
    }
    
    # save it
    outfile = f"evaluation_{supplier_id}_{event_id}.json"
    with open(outfile, "w") as f:
        json.dump(out, f, indent=2)
    
    print("\nDONE")
    print(f"score: {totals['total_weighted_score']}/{totals['max_possible']}")
    print(f"coverage: {totals.get('coverage_pct', 0)}%")
    print(f"status: {insights.get('status', 'unknown')}")
    print(f"strengths: {len(insights.get('strengths', []))}")
    print(f"weaknesses: {len(insights.get('weaknesses', []))}")
    print(f"risk_flags: {len(insights.get('risk_flags', []))}")
    print(f"questions: {len(insights.get('clarification_questions', []))}")
    print(f"output: {outfile}")
    
    return out


def run_search_only(doc_paths, supplier_id, event_id, criteria):
    print("\nACU Pipeline (search only)")
    print(f"files: {len(doc_paths)}")
    print(f"supplier: {supplier_id}")
    
    all_chunks = []
    for dp in doc_paths:
        chunks = parse_and_chunk(dp, supplier_id=supplier_id, event_id=event_id)
        all_chunks.extend(chunks)
    
    embedded = embed_chunks(all_chunks)
    create_index()
    upload_chunks(embedded, supplier_id=supplier_id, event_id=event_id)
    evidence = get_evidence(criteria, supplier_id=supplier_id, event_id=event_id)
    
    out = {
        "supplier_id": supplier_id,
        "event_id": event_id,
        "files": doc_paths,
        "chunks_count": len(all_chunks),
        "criteria_count": len(criteria),
        "evidence": evidence,
    }
    
    outfile = f"output_{supplier_id}.json"
    with open(outfile, "w") as f:
        json.dump(out, f, indent=2)
    
    print(f"\nDONE - saved to {outfile}")
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="ACU supplier evaluation pipeline")
    parser.add_argument("--files", nargs="+", required=True, help="supplier docs (can use wildcards)")
    parser.add_argument("--template", help="scoring template xlsx")
    parser.add_argument("--supplier", default="supplier_001", help="supplier id")
    parser.add_argument("--supplier-name", help="supplier display name")
    parser.add_argument("--event", default="eval_001", help="evaluation event id")
    args = parser.parse_args()
    
    # expand globs
    doc_paths = []
    for pat in args.files:
        if "*" in pat:
            doc_paths.extend(glob.glob(pat))
        else:
            doc_paths.append(pat)
    
    if args.template:
        run_full_pipeline(
            doc_paths=doc_paths,
            template_path=args.template,
            supplier_id=args.supplier,
            event_id=args.event,
            supplier_name=args.supplier_name,
        )
    else:
        # no template = search only with some defaults
        default_criteria = [
            "ISO 27001 compliance and certification",
            "Incident response plan and SLA guarantees",
            "Data encryption standards at rest and in transit",
            "Third-party security audits and penetration testing",
            "Business continuity and disaster recovery planning",
        ]
        run_search_only(
            doc_paths=doc_paths,
            supplier_id=args.supplier,
            event_id=args.event,
            criteria=default_criteria,
        )
