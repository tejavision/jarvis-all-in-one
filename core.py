"""Jarvis command engine. Standard library only; never executes AI output."""
import ast
import datetime as dt
import json
import math
import operator
import os
from pathlib import Path
import platform
import re
import subprocess
import tempfile
import time
import uuid
import webbrowser
from urllib.parse import quote_plus

HELP = """EVERYDAY
  time / date / system info
  open notepad / calculator / explorer / paint
  open youtube / google / gmail / whatsapp / github / pw
  search Newton's laws
  youtube Telugu songs
  wikipedia black holes
  weather Visakhapatnam  (opens a web search)

ORGANIZE
  note Revise chemical bonding
  notes
  todo Finish physics practice
  tasks
  done 1
  timer 10 minutes drink water
  timer 30 seconds stretch
  study 25
  timers
  cancel timer 1

TOOLS
  calculate (25 * 4) + 18 / 3
  help

AI CHAT
  Select a provider, enter a key, load/select a text model, then Apply.
  Ask anything, or use 'ask explain Newton's laws in Telugu'.
  AI replies cannot run commands on your computer.

VOICE
  Click Listen, speak a command, review the transcript, then Send.
  Speech input requires a compatible installed Windows speech pack.
  Timers notify while Jarvis is open and the PC is awake.
"""


def data_dir():
    return Path(os.environ.get('LOCALAPPDATA', str(Path.home() / '.local' / 'share'))) / 'CaptainJarvis'


class Store:
    def __init__(self, directory=None):
        self.directory = Path(directory) if directory else data_dir()
        self.directory.mkdir(parents=True, exist_ok=True)
        self.path = self.directory / 'data.json'
        self.warning = ''
        self.data = {'notes': [], 'tasks': [], 'timers': [], 'settings': {}}
        if self.path.exists():
            try:
                loaded = json.loads(self.path.read_text(encoding='utf-8'))
                for k, typ in [('notes', list), ('tasks', list), ('timers', list), ('settings', dict)]:
                    if not isinstance(loaded.get(k), typ):
                        raise ValueError('Invalid data structure')
                for n in loaded['notes']:
                    if not isinstance(n, dict) or not isinstance(n.get('text'), str):
                        raise ValueError('Invalid note')
                for t in loaded['tasks']:
                    if not isinstance(t, dict) or not isinstance(t.get('text'), str) or not isinstance(t.get('done'), bool):
                        raise ValueError('Invalid task')
                for t in loaded['timers']:
                    if not isinstance(t, dict) or not isinstance(t.get('label'), str) or not isinstance(t.get('due'), (int, float)) or not math.isfinite(t['due']):
                        raise ValueError('Invalid timer')
                self.data = loaded
            except (ValueError, TypeError, AttributeError):
                backup = self.path.with_name('data-unreadable-' + uuid.uuid4().hex[:8] + '.json')
                self.path.rename(backup)
                self.warning = 'Unreadable data was preserved as ' + backup.name + '. Starting fresh.'

    def save(self):
        fd, name = tempfile.mkstemp(dir=self.directory, prefix='.jarvis-', suffix='.tmp')
        try:
            with os.fdopen(fd, 'w', encoding='utf-8') as f:
                json.dump(self.data, f, indent=2, ensure_ascii=False)
            os.replace(name, self.path)
        finally:
            if os.path.exists(name):
                os.unlink(name)


def calculate(expression):
    if len(expression) > 160:
        raise ValueError('Expression is too long.')
    tree = ast.parse(expression.replace('^', '**'), mode='eval')
    ops = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
           ast.Div: operator.truediv, ast.FloorDiv: operator.floordiv, ast.Mod: operator.mod,
           ast.Pow: operator.pow}
    def visit(node, depth=0):
        if depth > 15:
            raise ValueError('Expression is too complex.')
        if isinstance(node, ast.Constant) and type(node.value) in (int, float):
            result = node.value
        elif isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
            result = visit(node.operand, depth + 1) * (-1 if isinstance(node.op, ast.USub) else 1)
        elif isinstance(node, ast.BinOp) and type(node.op) in ops:
            left, right = visit(node.left, depth + 1), visit(node.right, depth + 1)
            if isinstance(node.op, ast.Pow) and (abs(right) > 100 or abs(left) > 1e10):
                raise ValueError('Power is too large.')
            result = ops[type(node.op)](left, right)
        else:
            raise ValueError('Use numbers, parentheses and + - * / // % ^ only.')
        if isinstance(result, complex) or not math.isfinite(result) or abs(result) > 1e100:
            raise ValueError('Result is outside the supported range.')
        return result
    result = visit(tree.body)
    return str(int(result)) if result == int(result) else f'{result:.12g}'


SITES = {'youtube': 'https://www.youtube.com', 'google': 'https://www.google.com',
         'gmail': 'https://mail.google.com', 'whatsapp': 'https://web.whatsapp.com',
         'github': 'https://github.com', 'pw': 'https://www.pw.live'}
APPS = {'notepad': 'notepad.exe', 'calculator': 'calc.exe', 'explorer': 'explorer.exe', 'paint': 'mspaint.exe'}


class Engine:
    def __init__(self, store, browser=None, launcher=None):
        self.store = store
        self.browser = browser or webbrowser.open
        self.launcher = launcher or self._launch

    @staticmethod
    def _launch(app):
        if os.name != 'nt':
            raise OSError('Desktop app launching is available on Windows.')
        root = Path(os.environ.get('SystemRoot', r'C:\Windows'))
        path = root / app if app == 'explorer.exe' else root / 'System32' / app
        subprocess.Popen([str(path)], shell=False)

    def open_url(self, url, label):
        if self.browser(url) is False:
            return 'Could not open your default browser. Check Windows default-app settings.'
        return 'Opened ' + label + '.'

    def run(self, text):
        text = re.sub(r'^(?:hey\s+)?jarvis[ ,:]*', '', text.strip(), flags=re.I).strip()
        low = text.lower()
        if not text:
            return 'Ready, Captain. Type help to see commands.'
        if low in ('help', 'commands', 'what can you do'):
            return HELP
        if low in ('hello', 'hi', 'hey'):
            return 'Hello, Captain. How can I help? Type help for commands, or configure AI in Settings.'
        if low in ('time', 'what time is it', 'what is the time'):
            return dt.datetime.now().strftime('It is %I:%M %p.').replace(' 0', ' ')
        if low in ('date', "what is today's date", 'today'):
            return dt.datetime.now().strftime('Today is %A, %d %B %Y.')
        if low == 'system info':
            return f'{platform.system()} {platform.release()} | {platform.machine()}\nPython {platform.python_version()}\nData folder: {self.store.directory}'
        if low.startswith('open '):
            target = low[5:].strip()
            if target in SITES:
                return self.open_url(SITES[target], target)
            if target in APPS:
                try:
                    self.launcher(APPS[target])
                    return 'Requested ' + target + ' to open.'
                except OSError:
                    return 'Could not launch that app. Check whether it is installed on Windows.'
            return 'Supported apps/sites: ' + ', '.join(list(APPS) + list(SITES)) + '.'
        routes = [('search ', 'https://www.google.com/search?q=', ''),
                  ('youtube ', 'https://www.youtube.com/results?search_query=', ''),
                  ('play ', 'https://www.youtube.com/results?search_query=', ''),
                  ('wikipedia ', 'https://en.wikipedia.org/w/index.php?search=', ''),
                  ('weather ', 'https://www.google.com/search?q=', 'weather ')]
        for prefix, url, extra in routes:
            if low.startswith(prefix):
                query = text[len(prefix):].strip()
                if not query:
                    return 'Add a search term after ' + prefix.strip() + '.'
                return self.open_url(url + quote_plus(extra + query), 'search results for ' + extra + query)
        for prefix in ('calculate ', 'calc '):
            if low.startswith(prefix):
                try:
                    return calculate(text[len(prefix):])
                except (ValueError, SyntaxError, ZeroDivisionError, OverflowError):
                    return 'Cannot calculate that. Use ordinary numbers and + - * / // % ^ with parentheses; avoid division by zero and huge powers.'
        if low.startswith('note '):
            self.store.data['notes'].append({'text': text[5:], 'created': dt.datetime.now().isoformat(timespec='seconds')})
            self.store.save()
            return 'Note saved.'
        if low in ('notes', 'show notes'):
            return '\n\n'.join(f"{i}. {x['text']}" for i, x in enumerate(self.store.data['notes'], 1)) or 'No notes yet. Try: note Revise physics.'
        if low.startswith('todo '):
            self.store.data['tasks'].append({'text': text[5:], 'done': False})
            self.store.save()
            return 'Task added.'
        if low in ('tasks', 'todos', 'show tasks'):
            return '\n'.join(f"{i}. {'[done]' if x['done'] else '[ ]'} {x['text']}" for i, x in enumerate(self.store.data['tasks'], 1)) or 'No tasks yet. Try: todo Finish practice.'
        if low.startswith('done '):
            try:
                index = int(low[5:]) - 1
                if not 0 <= index < len(self.store.data['tasks']):
                    raise ValueError()
                self.store.data['tasks'][index]['done'] = True
                self.store.save()
                return 'Task marked complete.'
            except ValueError:
                return 'Use the number shown by tasks, for example: done 1.'
        if low.startswith('study '):
            text = 'timer ' + text[6:] + ' minutes Study session complete. Take a break.'
            low = text.lower()
        if low.startswith('timer '):
            match = re.fullmatch(r'timer\s+(\d+(?:\.\d+)?)\s*(seconds?|secs?|s|minutes?|mins?|m|hours?|hrs?|h)(?:\s+(.+))?', text, re.I)
            if not match:
                return 'Try: timer 10 minutes drink water, or study 25.'
            amount, unit, label = match.groups()
            seconds = float(amount) * (3600 if unit.lower().startswith('h') else 60 if unit.lower().startswith('m') else 1)
            if not 1 <= seconds <= 604800:
                return 'Timer duration must be between 1 second and 7 days.'
            self.store.data['timers'].append({'label': label or 'Timer complete', 'due': time.time() + seconds})
            self.store.save()
            return f'Timer set for {amount} {unit}. Keep Jarvis open and your PC awake.'
        if low == 'timers':
            return '\n'.join(f"{i}. {x['label']} — {max(0, math.ceil(x['due'] - time.time()))} seconds remaining" for i, x in enumerate(self.store.data['timers'], 1)) or 'No active timers.'
        if low.startswith('cancel timer '):
            try:
                index = int(low[13:]) - 1
                if not 0 <= index < len(self.store.data['timers']):
                    raise ValueError()
                self.store.data['timers'].pop(index)
                self.store.save()
                return 'Timer cancelled.'
            except ValueError:
                return 'Use a timer number from the timers command.'
        return None  # Explicitly routed to AI by the UI; no implicit shell execution.

    def due_timers(self, now=None):
        now = time.time() if now is None else now
        due = [x for x in self.store.data['timers'] if x['due'] <= now]
        if due:
            self.store.data['timers'] = [x for x in self.store.data['timers'] if x['due'] > now]
            self.store.save()
        return due
