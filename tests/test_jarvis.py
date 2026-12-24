import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import urllib.error
from core import Engine, Store, calculate
from providers import Client, APIError, NoRedirect

class CoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Store(self.tmp.name)
        self.urls, self.apps = [], []
        self.engine = Engine(self.store, browser=lambda u: self.urls.append(u), launcher=self.apps.append)
    def tearDown(self):
        self.tmp.cleanup()
    def test_arithmetic(self):
        for source, answer in [('(25 * 4) + 18 / 3', '106'), ('2^8', '256'), ('-4 + 2', '-2'), ('7//2', '3'), ('7%3', '1')]:
            self.assertEqual(calculate(source), answer)
    def test_reject_code_and_unbounded_arithmetic(self):
        for expr in ['__import__("os").system("echo bad")', 'open("x")', '(1).__class__', '2 ** 10000', 'True', '[1]']:
            with self.assertRaises((ValueError, SyntaxError)):
                calculate(expr)
        self.assertIn('Cannot calculate', self.engine.run('calculate 1/0'))
    def test_notes_and_tasks_survive_restart(self):
        self.engine.run('note Telugu తెలుగు')
        self.engine.run('todo Finish maths')
        self.engine.run('done 1')
        restored = Engine(Store(self.tmp.name))
        self.assertIn('తెలుగు', restored.run('notes'))
        self.assertIn('[done]', restored.run('tasks'))
    def test_invalid_task_numbers_do_not_modify(self):
        self.engine.run('todo example')
        for command in ['done 0', 'done -1', 'done 100', 'done foo']:
            self.assertIn('Use the number', self.engine.run(command))
        self.assertFalse(self.store.data['tasks'][0]['done'])
    def test_timer_fires_once(self):
        with patch('core.time.time', return_value=1000):
            self.engine.run('timer 2 minutes Water')
        self.assertEqual(self.engine.due_timers(1119), [])
        self.assertEqual(self.engine.due_timers(1120)[0]['label'], 'Water')
        self.assertEqual(self.engine.due_timers(1121), [])
        self.assertEqual(Store(self.tmp.name).data['timers'], [])
    def test_timer_restart_and_cancel(self):
        self.engine.run('study 25')
        self.engine.run('timer 30 seconds stretch')
        self.assertEqual(len(Store(self.tmp.name).data['timers']), 2)
        self.assertIn('cancelled', self.engine.run('cancel timer 1'))
        self.assertEqual(self.store.data['timers'][0]['label'], 'stretch')
        self.assertIn('Use a timer', self.engine.run('cancel timer 0'))
    def test_timer_validation(self):
        for cmd in ['timer 0 seconds', 'timer 8 days', 'timer 999999 hours', 'study abc']:
            self.engine.run(cmd)
        self.assertEqual(self.store.data['timers'], [])
    def test_web_query_encoding_and_sites(self):
        self.engine.run('search a & b?')
        self.assertEqual(self.urls[-1], 'https://www.google.com/search?q=a+%26+b%3F')
        self.engine.run('weather Vizag')
        self.assertIn('weather+Vizag', self.urls[-1])
        self.engine.run('hey Jarvis, open youtube')
        self.assertEqual(self.urls[-1], 'https://www.youtube.com')
    def test_only_allowlisted_apps_launch(self):
        for cmd in ['open notepad', 'open cmd.exe /c whoami', 'open powershell']:
            self.engine.run(cmd)
        self.assertEqual(self.apps, ['notepad.exe'])
    def test_unknown_command_is_ai_candidate_only(self):
        self.assertIsNone(self.engine.run('Explain relativity'))
        self.assertEqual(self.apps, [])
        self.assertEqual(self.urls, [])
    def test_corrupt_data_is_preserved(self):
        self.store.path.write_text('{broken', encoding='utf-8')
        self.assertTrue(Store(self.tmp.name).warning)
        backups = list(Path(self.tmp.name).glob('data-unreadable-*.json'))
        self.assertEqual(len(backups), 1)
        self.assertEqual(backups[0].read_text(), '{broken')
    def test_invalid_record_is_preserved(self):
        self.store.data['timers'] = [{'label': 'oops', 'due': 'tomorrow'}]
        self.store.save()
        self.assertTrue(Store(self.tmp.name).warning)
    def test_save_is_atomic_and_leaves_no_temp_files(self):
        self.engine.run('note a')
        self.engine.run('note b')
        self.assertEqual(len(json.loads(self.store.path.read_text())['notes']), 2)
        self.assertEqual(list(Path(self.tmp.name).glob('*.tmp')), [])

class ProviderTests(unittest.TestCase):
    def fixture_client(self, provider, response):
        calls = []
        def request(url, body=None, headers=None):
            calls.append((url, body, headers))
            return response
        return Client(provider, 'test-text-model', 'secret-for-tests', request=request), calls
    def test_grok_response_and_storage_disabled(self):
        client, calls = self.fixture_client('Grok (xAI)', {'output': [{'type': 'reasoning', 'content': []}, {'type': 'message', 'content': [{'type': 'output_text', 'text': 'Hello'}]}]})
        self.assertEqual(client.chat([], 'Hi'), 'Hello')
        url, body, headers = calls[0]
        self.assertEqual(url, 'https://api.x.ai/v1/responses')
        self.assertFalse(body['store'])
        self.assertEqual(body['input'][-1]['content'], 'Hi')
        self.assertEqual(headers['Authorization'], 'Bearer secret-for-tests')
    def test_groq_chat(self):
        client, calls = self.fixture_client('Groq', {'choices': [{'message': {'content': 'Answer'}}]})
        self.assertEqual(client.chat([], 'Hi'), 'Answer')
        self.assertEqual(calls[0][1]['max_completion_tokens'], 2048)
        self.assertTrue(calls[0][0].endswith('/chat/completions'))
    def test_gemini_roles_and_header(self):
        client, calls = self.fixture_client('Gemini', {'candidates': [{'content': {'parts': [{'text': 'hidden', 'thought': True}, {'text': 'నమస్కారం'}]}}]})
        history = [{'role': 'user', 'content': 'Hi'}, {'role': 'assistant', 'content': 'Hello'}]
        self.assertEqual(client.chat(history, 'Telugu'), 'నమస్కారం')
        url, body, headers = calls[0]
        self.assertNotIn('secret-for-tests', url)
        self.assertEqual(headers, {'x-goog-api-key': 'secret-for-tests'})
        self.assertEqual(body['contents'][1]['role'], 'model')
    def test_ollama_does_not_send_key(self):
        client, calls = self.fixture_client('Ollama (local)', {'message': {'content': 'Local reply'}})
        self.assertEqual(client.chat([], 'Hi'), 'Local reply')
        self.assertEqual(calls[0][2], {})
        self.assertTrue(calls[0][0].startswith('http://127.0.0.1:11434/'))
    def test_history_is_bounded(self):
        client, calls = self.fixture_client('Groq', {'choices': [{'message': {'content': 'ok'}}]})
        history = [{'role': 'user' if i % 2 == 0 else 'assistant', 'content': str(i)} for i in range(30)]
        client.chat(history, 'last')
        messages = calls[0][1]['messages']
        self.assertEqual(len(messages), 14)
        self.assertEqual(messages[1]['content'], '18')
    def test_missing_keys_and_models(self):
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(APIError):
                Client('Groq', 'x').chat([], 'Hi')
            with self.assertRaises(APIError):
                Client('Groq', key='x').chat([], 'Hi')
    def test_environment_key(self):
        with patch.dict(os.environ, {'XAI_API_KEY': 'environment-secret'}):
            self.assertEqual(Client('Grok (xAI)').headers()['Authorization'], 'Bearer environment-secret')
    def test_non_text_response_is_an_error(self):
        for provider in ['Grok (xAI)', 'Groq', 'Gemini', 'Ollama (local)']:
            client, _ = self.fixture_client(provider, {})
            with self.assertRaises(APIError):
                client.chat([], 'Hi')
    def test_model_lists(self):
        fixtures = {
            'Grok (xAI)': {'data': [{'id': 'text-model'}, {'id': 'image-model'}]},
            'Groq': {'data': [{'id': 'text-model'}, {'id': 'whisper-model'}]},
            'Gemini': {'models': [{'name': 'models/text-model', 'supportedGenerationMethods': ['generateContent']}, {'name': 'models/embed', 'supportedGenerationMethods': ['embedContent']}]},
            'Ollama (local)': {'models': [{'name': 'text-model'}]},
        }
        for provider, fixture in fixtures.items():
            client, _ = self.fixture_client(provider, fixture)
            self.assertEqual(client.models(), ['text-model'])
    def test_http_error_does_not_leak_body(self):
        error = urllib.error.HTTPError('https://api.groq.com', 401, 'bad', {}, io.BytesIO(b'private-key'))
        with patch('urllib.request.OpenerDirector.open', side_effect=error):
            with self.assertRaises(APIError) as ctx:
                Client('Groq', 'x', 'private-key').chat([], 'Hi')
        self.assertNotIn('private-key', str(ctx.exception))
        self.assertIn('key rejected', str(ctx.exception))
    def test_timeout_is_readable(self):
        with patch('urllib.request.OpenerDirector.open', side_effect=TimeoutError()):
            with self.assertRaisesRegex(APIError, 'timed out'):
                Client('Groq', 'x', 'key').chat([], 'Hi')
    def test_redirects_are_blocked(self):
        with self.assertRaises(APIError):
            NoRedirect().redirect_request(None, None, 302, '', {}, 'https://other.example/')
    def test_model_path_injection_is_rejected(self):
        with self.assertRaises(APIError):
            Client('Gemini', 'x?key=bad', 'key').chat([], 'hello')
    def test_no_model_list_is_actionable(self):
        client, _ = self.fixture_client('Ollama (local)', {'models': []})
        with self.assertRaisesRegex(APIError, 'No text models'):
            client.models()

if __name__ == '__main__':
    unittest.main()
