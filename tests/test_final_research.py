import json
import unittest
from unittest.mock import Mock, patch
from core.final_research import EvidenceError, prepare, validate, research_and_reason
from core.super_brain import OmegaSuperBrain
from core.research_engine import ResearchEngine
from integrations.tavily import TavilyAdapter

TEXT = 'Solar energy is renewable. This is a synthetic offline fixture.'
CLAIM = {'claim': 'Solar energy is renewable.', 'source_id': 1, 'quote': 'Solar energy is renewable.'}


def fixture():
    return {'provider': 'tavily', 'search_depth': 'basic', 'sources': [
        {'title': 'Synthetic fixture', 'url': 'https://example.com/a', 'content': TEXT, 'score': .9}],
        'source_count': 1, 'reservation_id': None, 'fact_verified': False}


class FinalResearchTests(unittest.TestCase):
    def setUp(self):
        self.brain = OmegaSuperBrain(Mock(), None, None)
        self.engine = ResearchEngine(TavilyAdapter(live=False, cost_guard=None))
        with patch.object(TavilyAdapter, 'search', return_value=fixture()):
            self.report = self.brain.research_with_evidence('solar energy', self.engine)
        self.prompt, self.excerpts = prepare('solar energy', self.report)

    def check(self, obj):
        return validate(json.dumps(obj), self.excerpts)

    def test_valid(self):
        self.assertEqual(self.check({'claims': [CLAIM]})[0]['url'], 'https://example.com/a')

    def test_unknown_id(self):
        with self.assertRaises(EvidenceError): self.check({'claims': [dict(CLAIM, source_id=99)]})

    def test_fabricated_quote(self):
        with self.assertRaises(EvidenceError): self.check({'claims': [dict(CLAIM, quote='Invented quote that never exists.')]})

    def test_schema(self):
        with self.assertRaises(EvidenceError): self.check({'claims': [dict(CLAIM, tool='shell')]})

    def test_empty(self):
        self.assertEqual(self.check({'claims': []}), [])

    def test_unsafe(self):
        self.report['context']['automatic_tool_execution'] = True
        with self.assertRaises(EvidenceError): prepare('solar energy', self.report)

    def test_no_sources(self):
        self.report['sources'] = []
        with self.assertRaises(EvidenceError): prepare('solar energy', self.report)

    def test_no_false_verification(self):
        self.assertFalse(self.check({'claims': [CLAIM]})[0]['fact_verified'])

    def test_duplicate_keys(self):
        with self.assertRaises(EvidenceError): validate('{"claims":[],"claims":[]}', self.excerpts)

    def test_control_chars(self):
        with self.assertRaises(EvidenceError): self.check({'claims': [dict(CLAIM, claim='bad\u001b[0m')]})

    def test_invalid_question(self):
        with self.assertRaises(EvidenceError): prepare('x'*501, self.report)

    def test_chain(self):
        with patch.object(TavilyAdapter, 'search', return_value=fixture()) as search, patch.object(
            self.brain, 'ask', return_value={'answer': json.dumps({'claims': [CLAIM]}), 'model': 'mock'}) as ask:
            result = research_and_reason(self.brain, self.engine, 'solar energy')
        search.assert_called_once()
        ask.assert_called_once()
        self.assertFalse(ask.call_args.kwargs['council_enabled'])
        self.assertEqual(result['status'], 'CITATIONS_CHECKED')
        self.assertFalse(result['fact_verified'])

    def test_no_inference_without_sources(self):
        empty = dict(fixture(), sources=[], source_count=0)
        with patch.object(TavilyAdapter, 'search', return_value=empty), patch.object(self.brain, 'ask') as ask:
            with self.assertRaises(EvidenceError): research_and_reason(self.brain, self.engine, 'solar energy')
            ask.assert_not_called()
