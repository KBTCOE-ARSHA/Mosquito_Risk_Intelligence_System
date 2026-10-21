"""Exact live-model failures must recover only from authorized help evidence."""
from pathlib import Path

import pytest
from langchain_core.documents import Document

from eval.multilingual_contract import cases
from tests.test_pipeline_routes import build_fake_pipeline

HELP = Path(__file__).resolve().parents[1] / 'raw/docs/app_help'


def help_doc(name, **metadata):
    return Document(page_content=(HELP / name).read_text(encoding='utf-8'), metadata={
        'source': name, 'classification': 'public', 'allowed_roles': ['community'],
        'document_id': name, 'version_id': '1', 'lifecycle_status': 'active',
        'indexing_status': 'indexed', 'source_type': 'reference_document',
        'corpus_domain': 'application_help', **metadata,
    })


@pytest.mark.parametrize('group,filename,bad,required', [
    ('report_help', 'ARSHA_Citizen_Reporting.txt', 'नमूना रिपोर्ट चुनें। [Chunk 1]', 'Submit citizen report'),
    ('privacy_help', 'ARSHA_Location_and_Context.txt', 'यह आपके स्थान को स्टोर नहीं करता है। [Chunk 1]', 'GPS'),
    ('review_help', 'ARSHA_Citizen_Reporting.txt', 'एक विशेषज्ञ निदेशक रिपोर्ट को प्रमाणित करता है। [Chunk 1]', 'अधिकृत'),
])
@pytest.mark.parametrize('language', ['hi', 'mr'])
def test_live_help_failures_recover_from_complete_source(group, filename, bad, required, language):
    pipeline = build_fake_pipeline()
    doc = help_doc(filename)
    pipeline.hybrid_retriever.search.return_value = [(doc, .9, .1)]
    pipeline.reranker.rerank.return_value = ([(doc, .9)], 1.)
    pipeline.parent_child.expand_context.return_value = [doc]
    pipeline.llm.generate.return_value = {'success': True, 'response': bad if language == 'hi'
        else 'याबद्दल पुरेशी माहिती उपलब्ध नाही.', 'model': 'llama3.2:3b'}
    case = next(c for c in cases() if c['id'] == f'{group}_{language}')
    result = pipeline.answer(case['question'], language=language)
    assert result['metadata'].get('localized_recovery') == 'authorized_application_help'
    assert required in result['answer'] and result['sources'] and result['evidence']
    assert 'नमूना रिपोर्ट' not in result['answer'] and 'विशेषज्ञ निदेशक' not in result['answer']
    assert pipeline.llm.generate.call_count == 1


@pytest.mark.parametrize('language', ['hi', 'mr'])
def test_general_language_instruction_does_not_prime_mosquito_answers(language):
    from src.prompt_builder import PromptBuilder
    prompt, _ = PromptBuilder().build_general('What is photosynthesis?', language)
    assert 'mosquito =' not in prompt
    assert 'Never use दंगे' not in prompt


@pytest.mark.parametrize('mutation', ['missing', 'negated', 'wrong_domain'])
def test_help_translation_needs_complete_positive_same_domain_support(mutation):
    from src.localized_answers import application_help_answer
    doc = help_doc('ARSHA_Citizen_Reporting.txt')
    if mutation == 'missing':
        doc.page_content = doc.page_content.replace('A photo and GPS are optional if notes are supplied.', '')
    elif mutation == 'negated':
        doc.page_content = doc.page_content.replace('A photo and GPS are optional', 'Never assume A photo and GPS are optional')
    else:
        doc.metadata['corpus_domain'] = 'public_health'
    assert application_help_answer('मच्छरों के हॉटस्पॉट की रिपोर्ट कैसे जमा करूँ?', [doc], 'hi') is None


def test_protected_help_never_supplies_localized_answer_or_prompt():
    pipeline = build_fake_pipeline()
    public = help_doc('ARSHA_Citizen_Reporting.txt')
    public.page_content = 'ARSHA provides citizen reporting help.'
    restricted = help_doc('ARSHA_Citizen_Reporting.txt', classification='sensitive', allowed_roles=['admin'])
    pipeline.hybrid_retriever.search.return_value = [(public, .9, .1), (restricted, .8, .2)]
    pipeline.reranker.rerank.return_value = ([(public, .9), (restricted, .8)], 1.)
    pipeline.parent_child.expand_context.return_value = [public, restricted]
    pipeline.llm.generate.return_value = {'success': True, 'response': 'इसके बारे में पर्याप्त जानकारी उपलब्ध नहीं है।'}
    result = pipeline.answer('मच्छरों के हॉटस्पॉट की रिपोर्ट कैसे जमा करूँ?', language='hi')
    assert result['metadata'].get('localized_recovery') != 'authorized_application_help'
    assert 'Submit citizen report' not in result['answer']
    assert 'A photo and GPS are optional' not in pipeline.llm.generate.call_args.args[0]


def test_specific_help_question_is_not_replaced_by_generic_submission_steps():
    from src.localized_answers import application_help_answer
    doc = help_doc('ARSHA_Citizen_Reporting.txt')
    assert application_help_answer('रिपोर्ट जमा करने के बाद नाम कैसे बदलूँ?', [doc], 'hi') is None


@pytest.mark.parametrize('case_id,filename,required', [
    ('privacy_help_en', 'app_help/ARSHA_Location_and_Context.txt', 'rounded coordinates'),
    ('dengue_mr', 'WHO_Factsheet_Dengue.txt', 'मळमळ'),
    ('nmc_guidance_hi', 'NMC_Nashik_Health_Dept_Mosquito_Control.txt', 'गप्पी'),
    ('nmc_guidance_mr', 'NMC_Nashik_Health_Dept_Mosquito_Control.txt', 'गप्पी'),
])
def test_remaining_live_source_answer_gaps(case_id, filename, required):
    pipeline = build_fake_pipeline()
    doc = help_doc('ARSHA_Location_and_Context.txt')
    doc.page_content = (HELP.parent / filename).read_text(encoding='utf-8')
    doc.metadata.update(source=filename, corpus_domain='application_help' if case_id.startswith('privacy') else 'public_health')
    pipeline.hybrid_retriever.search.return_value = [(doc, .9, .1)]
    pipeline.reranker.rerank.return_value = ([(doc, .9)], 1.)
    pipeline.parent_child.expand_context.return_value = [doc]
    case = next(c for c in cases() if c['id'] == case_id)
    pipeline.llm.generate.return_value = {'success': True, 'response':
        'No, ARSHA does not store precise chat GPS coordinates.' if case['language'] == 'en'
        else 'याबद्दल पुरेशी माहिती उपलब्ध नाही.' if case['language'] == 'mr'
        else 'इसके बारे में पर्याप्त जानकारी उपलब्ध नहीं है।', 'model': 'llama3.2:3b'}
    result = pipeline.answer(case['question'], language=case['language'])
    assert required in result['answer']
    assert result['evidence'] and result['sources']


@pytest.mark.parametrize('mutation', ['negated', 'wrong_domain', 'wrong_source', 'incomplete'])
def test_documentary_translation_requires_complete_matching_source(mutation):
    from src.localized_answers import bounded_rag_answer
    doc = help_doc('ARSHA_Location_and_Context.txt')
    doc.page_content = (HELP.parent / 'WHO_Factsheet_Dengue.txt').read_text(encoding='utf-8')
    doc.metadata.update(source='WHO_Factsheet_Dengue.txt', corpus_domain='public_health')
    if mutation == 'negated':
        doc.page_content = doc.page_content.replace('Some develop severe dengue', 'It is false that Some develop severe dengue')
    elif mutation == 'incomplete':
        doc.page_content = doc.page_content.replace('Some develop severe dengue and need care in a hospital.', '')
    elif mutation == 'wrong_domain':
        doc.metadata['corpus_domain'] = 'application_help'
    else:
        doc.metadata['source'] = 'unrelated.txt'
    assert bounded_rag_answer('डेंग्यूची लक्षणे काय आहेत?', [doc], 'mr') is None


@pytest.mark.parametrize('language,question', [('hi', 'प्रकाश संश्लेषण क्या है?'), ('mr', 'प्रकाशसंश्लेषण म्हणजे काय?')])
def test_general_generation_preserves_existing_normalized_topic(language, question):
    from unittest.mock import Mock, patch
    from src.auth import ANONYMOUS_USER
    from src.capability_contracts import CapabilityRequest
    from src.capability_registry import Capability, Intent
    from src.capability_handlers import GeneralHandler
    from src.prompt_builder import PromptBuilder
    llm = Mock()
    llm.generate.return_value = {'success': True, 'response': 'वनस्पती प्रकाश ऊर्जा वापरतात.', 'model': 'mock'}
    tracker = Mock()
    tracker.calculate_cost.return_value = 0
    request = CapabilityRequest(capability=Capability.GENERAL, intent=Intent.GENERAL_QUESTION,
        user_context=ANONYMOUS_USER, raw_query=question, normalized_query='what is photosynthesis', language=language)
    with patch('src.main.write_log'):
        GeneralHandler(PromptBuilder(), llm, tracker).execute(request)
    prompt = llm.generate.call_args_list[0].args[0]
    assert question in prompt
    assert 'what is photosynthesis' in prompt
