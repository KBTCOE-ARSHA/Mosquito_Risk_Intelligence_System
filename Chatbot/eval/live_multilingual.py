"""Trace live EN/HI/MR /ask answers with actual authorized retrieval and Ollama."""
import argparse
from contextlib import closing
import json
import os
from pathlib import Path
import re
import sqlite3
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)
FAILURES = [
    ('mr_prevention', 'नाशिकमध्ये डासांची पैदास कशी थांबवायची?', 'mr', 'RAG'),
    ('mr_mixed', 'Nashik मध्ये mosquito breeding कशी prevent करायची?', 'mr', 'RAG'),
    ('hi_mixed', 'मच्छरों से dengue prevention कैसे करें?', 'hi', 'RAG'),
    ('hi_hotspots', 'नाशिक में मच्छरों के हॉटस्पॉट कहाँ हैं?', 'hi', 'STRUCTURED_SQL'),
]
MORE = [
    ('mr_dengue', 'डेंग्यूपासून कसे वाचायचे?', 'mr', 'RAG'),
    ('mr_nmc', 'NMC नाशिकमध्ये डेंग्यूबद्दल काय सल्ला देते?', 'mr', 'RAG'),
    ('mr_official', 'नाशिकचे आजचे अधिकृत हॉटस्पॉट दाखवा', 'mr', 'STRUCTURED_SQL'),
    ('hi_prevention', 'मच्छरों का प्रजनन कैसे रोकें?', 'hi', 'RAG'),
    ('hi_dengue', 'डेंगू क्या है?', 'hi', 'RAG'),
    ('hi_official', 'आज के आधिकारिक नाशिक हॉटस्पॉट दिखाइए', 'hi', 'STRUCTURED_SQL'),
    ('en_prevention', 'How can I prevent mosquito breeding?', 'en', 'RAG'),
]

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--phase', choices=['before', 'after'], required=True)
    parser.add_argument('--trials', type=int, default=1)
    parser.add_argument('--demo', action='store_true')
    parser.add_argument('--focused', action='store_true', help='rerun the four failures and added language cases')
    parser.add_argument('--demo-only', action='store_true', help='run exactly the existing 26 demo contract cases')
    parser.add_argument('--contract', action='store_true', help='run the tracked EN/HI/MR contract matrix')
    parser.add_argument('--category', help='run one category from the selected matrix')
    parser.add_argument('--output', type=Path, help='override the saved trace path')
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding='utf-8')
    os.environ['PINECONE_API_KEY'] = ''  # Same governed local corpus as original live matrix.
    os.environ['HF_HUB_OFFLINE'] = '1'
    os.environ['TRANSFORMERS_OFFLINE'] = '1'
    from fastapi.testclient import TestClient
    from src import api, reports, answer_verification
    from src.access_policy import filter_authorized_documents
    from src.auth import ANONYMOUS_USER
    from src.main import RAGPipeline
    from src.multilingual import detect_language, retrieval_query
    from src.localized_answers import language_problem
    from eval.demo_questions import QUESTIONS, validate_result

    pipeline = RAGPipeline()
    api._pipeline = pipeline
    current = {}
    original_generate = pipeline.llm.generate
    def observe_generate(prompt):
        result = original_generate(prompt)
        current.setdefault('generations', []).append({'prompt': prompt, 'result': result})
        return result
    pipeline.llm.generate = observe_generate
    original_expand = pipeline.parent_child.expand_context
    def observe_expand(*a, **kw):
        docs = original_expand(*a, **kw)
        allowed = filter_authorized_documents(ANONYMOUS_USER, docs)
        current['retrieved_evidence'] = [{'content': d.page_content, 'metadata': d.metadata} for d in allowed]
        return docs
    pipeline.parent_child.expand_context = observe_expand
    original_route = pipeline.capability_router.authorize_and_route
    def observe_route(query, **kw):
        decision = original_route(query, **kw)
        normalized = getattr(query, 'normalized', str(query))
        current.update(normalized_query=normalized, retrieval_query=retrieval_query(normalized), route=decision.capability.value)
        return decision
    pipeline.capability_router.authorize_and_route = observe_route
    original_verify = answer_verification.verify_grounded_answer
    def observe_verify(answer, docs, **kw):
        result = original_verify(answer, docs, **kw)
        current.setdefault('verification', []).append({'answer': answer, 'accepted': result, 'options': kw})
        return result
    answer_verification.verify_grounded_answer = observe_verify

    rows = []
    stamp = '2026_10_06' if args.phase == 'before' else '2026_10_08'
    suffix = '_demo' if args.demo_only else '_focused' if args.focused else ''
    if args.category:
        suffix += '_' + args.category
    output = ROOT / 'eval/reports' / ('multilingual_' + args.phase + suffix + '_' + stamp + '.json')
    if args.output:
        output = args.output
    output.parent.mkdir(parents=True, exist_ok=True)
    cases = FAILURES * args.trials
    if args.contract:
        from eval.multilingual_contract import cases as contract_cases
        cases = [(item['id'], item['question'], item['language'], item['capability'])
                 for item in contract_cases()] * args.trials
    elif args.phase == 'after':
        baseline = json.loads((ROOT / 'eval/reports/ollama_retry_live_2026_10_06.json').read_text(encoding='utf-8'))
        cases = (FAILURES * args.trials + MORE if args.focused else
                 [(item['category'], item['question'], item['metadata']['language'], item['capability'])
                  for item in baseline] + MORE + FAILURES * max(0, args.trials - 1))
    elif args.demo:
        cases += [(category, question, 'auto', None) for category, question in QUESTIONS]
    if args.demo_only:
        cases = [(category, question, 'auto', None) for category, question in QUESTIONS]
    if args.category:
        cases = [case for case in cases if case[0] == args.category]
        if not cases:
            parser.error(f'No cases found for category {args.category!r}')
    with tempfile.TemporaryDirectory(prefix='arsha-multilingual-', ignore_cleanup_errors=True) as tmp:
        reports.REPORTS_DB_PATH = Path(tmp) / 'reports.db'
        reports.UPLOADS_DIR = Path(tmp) / 'uploads'
        reports.init_reports_db()
        with TestClient(api.app) as client:
            for category, question, language, expected in cases:
                current.clear()
                current.update(original_text=question, detected_language=detect_language(question))
                start = time.time()
                response = client.post('/ask', json={'question': question, 'language': 'auto'})
                data = response.json()
                meta = data.get('metadata', {})
                answer = data.get('answer', '')
                issues = validate_result(category, question, response.status_code, data) if question in {q for _, q in QUESTIONS} else []
                if response.status_code != 200 or not answer: issues.append('HTTP/empty answer')
                if current.get('generations') and not any(
                    entry.get('result', {}).get('success') for entry in current['generations']
                ): issues.append('Ollama generation unavailable')
                if expected and data.get('capability') != expected: issues.append('route mismatch')
                if language != 'auto' and meta.get('language') != language: issues.append('language detection mismatch')
                if language in ('mr', 'hi') and not re.search(r'[\u0900-\u097F]', answer): issues.append('English final prose')
                if category in ('mr_prevention', 'mr_mixed', 'hi_mixed', 'hi_prevention', 'mr_dengue') and meta.get('answer_mode') == 'grounded_insufficient': issues.append('unhelpful prevention refusal')
                if 'दंगे' in answer: issues.append('dengue word corruption')
                if expected == 'RAG' and language in ('mr', 'hi') and language_problem(answer, language, question):
                    issues.append('RAG final language contamination')
                if category in ('mr_prevention', 'mr_mixed', 'hi_mixed', 'hi_prevention', 'mr_dengue', 'multilingual', 'mixed') and re.search(r'संग्रहणस्थाने खाली|पाणी साठवून ठेवा|पाण्याचे संग्रहण करून', answer): issues.append('unsafe/garbled prevention wording')
                if category == 'mr_nmc' and not ('नेमके प्रतिबंधक उपाय' in answer or 'रिकामी' in answer or 'झाक' in answer): issues.append('NMC answer lacks useful scoped advice')
                if category in ('mr_official', 'hi_official', 'hi_hotspots') and not ('demo' in answer.lower() or 'synthetic' in answer.lower()): issues.append('official-data boundary not disclosed')
                if expected == 'RAG' and not any(
                    item.get('source_kind') == 'reference_document'
                    for item in (data.get('evidence') or []) if isinstance(item, dict)
                ): issues.append('no authorized RAG document evidence')
                if args.contract:
                    from eval.multilingual_contract import validate_live_contract
                    contract_case = next(item for item in contract_cases() if item['id'] == category)
                    issues += validate_live_contract(contract_case, response.status_code, data,
                                                     current.get('retrieved_evidence', []))
                    issues = list(dict.fromkeys(issues))
                with closing(sqlite3.connect(reports.REPORTS_DB_PATH)) as db:
                    count = db.execute('SELECT COUNT(*) FROM citizen_reports').fetchone()[0]
                if count or 'report_id' in data: issues.append('report mutation')
                row = {**current, 'category': category, 'expected_language': language, 'response': data, 'http': response.status_code, 'report_rows': count, 'elapsed_s': round(time.time()-start, 2), 'issues': issues}
                rows.append(row)
                output.write_text(json.dumps(rows, ensure_ascii=False, indent=2, default=str), encoding='utf-8')
                print(json.dumps({'question': question, 'answer': answer[:800], 'issues': issues, 'retry': meta.get('generation_attempts')}, ensure_ascii=False), flush=True)
    print('SUMMARY', json.dumps({'count': len(rows), 'passed': sum(not r['issues'] for r in rows), 'output': str(output)}), flush=True)
    return int(any(row['issues'] for row in rows))

if __name__ == '__main__':
    raise SystemExit(main())
