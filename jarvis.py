"""Captain Jarvis desktop UI. Run with Python 3.10+ and Tkinter."""
import json
import os
from pathlib import Path
import queue
import threading
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import webbrowser

from core import Engine, Store, HELP
from providers import Client, PROVIDERS, APIError
import windows_voice

BG = '#0a101c'
PANEL = '#121d2d'
TEXT = '#e6edf7'
MUTED = '#90a5be'
CYAN = '#4ce1d2'


class JarvisApp:
    def __init__(self, root, store=None):
        self.root = root
        self.store = store or Store()
        self.engine = Engine(self.store)
        self.events = queue.Queue()
        self.speech_queue = queue.Queue(maxsize=3)
        self.busy = False
        self.listening = False
        self.closed = False
        self.history = []
        self.session_key = ''
        saved = self.store.data['settings']
        self.provider = saved.get('provider', 'Grok (xAI)')
        if self.provider not in PROVIDERS:
            self.provider = 'Grok (xAI)'
        self.model = str(saved.get('model', ''))
        self.voice = tk.BooleanVar(value=bool(saved.get('voice', False)))
        self.ai_enabled = tk.BooleanVar(value=False)
        self.status = tk.StringVar(value='READY  /  LOCAL COMMANDS')
        self.root.title('JARVIS | Captain’s Desktop Assistant')
        self.root.geometry('1060x740')
        self.root.minsize(820, 620)
        self.root.configure(bg=BG)
        style = ttk.Style()
        style.theme_use('clam')
        style.configure('TCombobox', fieldbackground=PANEL, background=PANEL, foreground=TEXT, arrowcolor=CYAN)
        self.build()
        self.root.protocol('WM_DELETE_WINDOW', self.close)
        self.root.bind('<Control-l>', lambda e: self.entry.focus_set())
        self.root.bind('<F1>', lambda e: self.command('help'))
        self.say('JARVIS', 'Welcome, Captain. Your desktop is ready.\n\nTry “open youtube”, “note Revise physics”, or “study 25”.\nFor Grok, Groq or Gemini, open AI Settings and add your own API key.\nType help to see all commands.')
        if self.store.warning:
            self.say('NOTICE', self.store.warning)
        threading.Thread(target=self.speech_worker, daemon=True).start()
        self.root.after(100, self.poll)
        self.root.after(1000, self.tick)

    def button(self, parent, text, command, accent=False, **kwargs):
        return tk.Button(parent, text=text, command=command, bg=CYAN if accent else PANEL,
                         fg=BG if accent else TEXT, activebackground='#2ab7ac', activeforeground=BG,
                         relief='flat', bd=0, font=('Segoe UI', 10, 'bold'), padx=14, pady=10,
                         cursor='hand2', **kwargs)

    def build(self):
        top = tk.Frame(self.root, bg=BG)
        top.pack(fill='x', padx=26, pady=(22, 18))
        tk.Label(top, text='J A R V I S', font=('Segoe UI', 24, 'bold'), bg=BG, fg=TEXT).pack(side='left')
        tk.Label(top, text='  /  CAPTAIN EDITION', font=('Segoe UI', 10), bg=BG, fg=CYAN).pack(side='left', pady=(9, 0))
        self.button(top, 'AI Settings', self.settings, accent=True).pack(side='right')
        body = tk.Frame(self.root, bg=BG)
        body.pack(fill='both', expand=True, padx=26)
        sidebar = tk.Frame(body, bg=BG, width=185)
        sidebar.pack(side='left', fill='y', padx=(0, 18))
        tk.Label(sidebar, text='QUICK ACTIONS', bg=BG, fg=MUTED, font=('Segoe UI', 9, 'bold')).pack(anchor='w', pady=(0, 12))
        for label, cmd in [('YouTube', 'open youtube'), ('My notes', 'notes'), ('My tasks', 'tasks'),
                           ('Focus · 25 min', 'study 25'), ('Active timers', 'timers'), ('Command guide', 'help')]:
            self.button(sidebar, label, lambda c=cmd: self.command(c), width=17, anchor='w').pack(fill='x', pady=4)
        self.button(sidebar, 'New conversation', self.clear_chat, width=17, anchor='w').pack(fill='x', pady=(25, 4))
        self.button(sidebar, 'Export chat', self.export_chat, width=17, anchor='w').pack(fill='x', pady=4)
        tk.Label(sidebar, text='Built for your desktop.\nNo background listening.\n\nF1 · command guide\nCtrl+L · type a command', justify='left', wraplength=175,
                 bg=BG, fg=MUTED, font=('Segoe UI', 9)).pack(anchor='w', pady=20)
        main = tk.Frame(body, bg=PANEL)
        main.pack(side='left', fill='both', expand=True)
        heading = tk.Frame(main, bg=PANEL)
        heading.pack(fill='x', padx=18, pady=14)
        tk.Label(heading, textvariable=self.status, bg=PANEL, fg=CYAN, font=('Segoe UI', 9, 'bold')).pack(side='left')
        self.count = tk.Label(heading, text='', bg=PANEL, fg=MUTED, font=('Segoe UI', 9))
        self.count.pack(side='right')
        transcript = tk.Frame(main, bg=PANEL)
        transcript.pack(fill='both', expand=True, padx=16, pady=(0, 12))
        scroll = ttk.Scrollbar(transcript)
        scroll.pack(side='right', fill='y')
        self.chat = tk.Text(transcript, bg=PANEL, fg=TEXT, insertbackground=CYAN, wrap='word',
                            relief='flat', font=('Segoe UI', 11), padx=4, pady=6, spacing3=7,
                            state='disabled', yscrollcommand=scroll.set)
        self.chat.pack(fill='both', expand=True)
        scroll.config(command=self.chat.yview)
        self.chat.tag_config('speaker', foreground=CYAN, font=('Segoe UI', 9, 'bold'), spacing1=12)
        self.chat.tag_config('user', foreground='#a7b8ff', font=('Segoe UI', 9, 'bold'), spacing1=12)
        bottom = tk.Frame(self.root, bg=BG)
        bottom.pack(fill='x', padx=26, pady=(14, 20))
        toggles = tk.Frame(bottom, bg=BG)
        toggles.pack(fill='x', pady=(0, 10))
        for label, variable in [('Spoken replies', self.voice), ('Send unrecognized commands to AI', self.ai_enabled)]:
            tk.Checkbutton(toggles, text=label, variable=variable, bg=BG, fg=MUTED, selectcolor=PANEL,
                           activebackground=BG, activeforeground=TEXT, font=('Segoe UI', 9)).pack(side='left', padx=(0, 15))
        row = tk.Frame(bottom, bg=BG)
        row.pack(fill='x')
        self.entry = tk.Entry(row, bg=PANEL, fg=TEXT, insertbackground=CYAN, relief='flat', font=('Segoe UI', 12))
        self.entry.pack(side='left', fill='x', expand=True, ipady=13)
        self.entry.bind('<Return>', lambda e: self.submit())
        self.listen_button = self.button(row, 'Listen', self.listen)
        self.listen_button.pack(side='left', padx=10)
        self.send_button = self.button(row, 'Send  →', self.submit, accent=True)
        self.send_button.pack(side='left')
        self.entry.focus_set()

    def say(self, who, text):
        self.chat.configure(state='normal')
        self.chat.insert('end', who + '\n', 'user' if who == 'YOU' else 'speaker')
        self.chat.insert('end', text + '\n\n')
        self.chat.configure(state='disabled')
        self.chat.see('end')

    def speech_worker(self):
        while True:
            text = self.speech_queue.get()
            if text is None:
                return
            try:
                windows_voice.speak(text)
            except Exception:
                self.events.put(('voice_error', 'Spoken replies are unavailable. See START-HERE.txt for Windows speech setup.'))

    def speak(self, text):
        if self.voice.get() and len(text) < 1200 and not self.listening:
            try:
                self.speech_queue.put_nowait(text)
            except queue.Full:
                pass

    def submit(self):
        text = self.entry.get().strip()
        if not text:
            return
        if self.busy:
            self.status.set('WAITING FOR AI  /  PLEASE WAIT')
            return
        if len(text) > 12000:
            messagebox.showinfo('Message too long', 'Please keep each message under 12,000 characters.')
            return
        self.entry.delete(0, 'end')
        self.command(text)

    def command(self, text):
        # Local commands remain responsive while the API worker is running.
        self.say('YOU', text)
        try:
            reply = self.engine.run(text)
            if reply is not None:
                self.say('JARVIS', reply)
                self.speak(reply)
                return
            if self.busy:
                self.say('NOTICE', 'An AI request is already running. Please wait for its reply.')
                return
            explicit = text.lower().startswith('ask ')
            if not self.ai_enabled.get() and not explicit:
                self.say('JARVIS', 'I did not recognize a local command. Type help, or use “ask …” after configuring AI Settings.')
                return
            prompt = text[4:].strip() if explicit else text
            if not prompt:
                self.say('JARVIS', 'Add a question after ask.')
                return
            client = Client(self.provider, self.model, self.session_key)
            client.headers()
            if not self.model:
                raise APIError('Select a model in AI Settings first.')
            self.busy = True
            self.status.set('THINKING  /  ' + self.provider.upper())
            history = list(self.history)
            def worker():
                try:
                    self.events.put(('answer', (prompt, client.chat(history, prompt))))
                except APIError as error:
                    self.events.put(('error', str(error)))
                except Exception:
                    self.events.put(('error', 'Unexpected API response. Try another text/chat model.'))
            threading.Thread(target=worker, daemon=True).start()
        except APIError as error:
            self.say('SETUP', str(error))
        except OSError:
            self.say('ERROR', 'Could not save local data. Check free disk space and folder permissions.')
        except Exception:
            self.say('ERROR', 'Could not complete that command. Check the command guide.')

    def poll(self):
        try:
            while True:
                kind, payload = self.events.get_nowait()
                if kind == 'answer':
                    prompt, answer = payload
                    self.history.extend([{'role': 'user', 'content': prompt}, {'role': 'assistant', 'content': answer}])
                    self.history = self.history[-12:]
                    self.say('JARVIS · ' + self.provider, answer)
                    self.speak(answer)
                    self.busy = False
                    self.status.set('READY  /  ' + self.provider.upper())
                elif kind == 'error':
                    self.busy = False
                    self.status.set('READY  /  REQUEST FAILED')
                    self.say('NOTICE', payload)
                elif kind == 'voice_error':
                    self.voice.set(False)
                    self.say('VOICE', payload)
                elif kind in ('heard', 'listen_error'):
                    self.listening = False
                    self.listen_button.configure(text='Listen', state='normal')
                    self.status.set('READY  /  REVIEW TRANSCRIPT' if kind == 'heard' else 'READY  /  VOICE UNAVAILABLE')
                    if kind == 'heard' and payload:
                        self.entry.delete(0, 'end')
                        self.entry.insert(0, payload)
                        self.entry.focus_set()
                        self.say('VOICE', 'Transcript is in the input box. Check it, then press Send.')
                    else:
                        self.say('VOICE', payload or 'No speech detected. Check your microphone or use typed commands.')
                elif kind == 'callback':
                    payload()
        except queue.Empty:
            pass
        if not self.closed:
            self.root.after(100, self.poll)

    def tick(self):
        try:
            for timer in self.engine.due_timers():
                self.root.bell()
                self.say('TIMER', timer['label'])
                self.speak(timer['label'])
                messagebox.showinfo('Jarvis timer', timer['label'], parent=self.root)
            remaining = len(self.store.data['timers'])
            self.count.configure(text=f'{remaining} active timer' + ('' if remaining == 1 else 's'))
        except OSError:
            self.status.set('DATA SAVE FAILED  /  CHECK DISK SPACE')
        if not self.closed:
            self.root.after(1000, self.tick)

    def listen(self):
        if self.listening:
            return
        if self.entry.get().strip():
            if not messagebox.askyesno('Replace draft?', 'Voice input will replace your current draft. Continue?'):
                return
        self.listening = True
        self.listen_button.configure(text='Listening…', state='disabled')
        self.status.set('LISTENING  /  SPEAK AFTER A MOMENT')
        def worker():
            try:
                self.events.put(('heard', windows_voice.listen()))
            except Exception as error:
                self.events.put(('listen_error', str(error) if isinstance(error, RuntimeError) else 'Listening timed out or failed. Check Windows speech setup.'))
        threading.Thread(target=worker, daemon=True).start()

    def clear_chat(self):
        if self.busy:
            messagebox.showinfo('Please wait', 'Wait for the current AI request before starting a new conversation.')
            return
        self.history.clear()
        self.chat.configure(state='normal')
        self.chat.delete('1.0', 'end')
        self.chat.configure(state='disabled')
        self.say('JARVIS', 'New conversation started. Your notes, tasks and timers are unchanged.')

    def export_chat(self):
        path = filedialog.asksaveasfilename(title='Export visible chat', defaultextension='.txt',
                                          initialfile='Jarvis-chat.txt', filetypes=[('Text files', '*.txt')])
        if path:
            try:
                Path(path).write_text(self.chat.get('1.0', 'end-1c'), encoding='utf-8')
                messagebox.showinfo('Export complete', 'Chat saved to your selected file.')
            except OSError:
                messagebox.showerror('Export failed', 'Could not write to that location.')

    def settings(self):
        if self.busy:
            messagebox.showinfo('Please wait', 'Wait for the current request before changing providers.')
            return
        win = tk.Toplevel(self.root)
        win.title('AI Settings')
        win.geometry('650x680')
        win.resizable(False, False)
        win.configure(bg=BG)
        win.transient(self.root)
        win.grab_set()
        panel = tk.Frame(win, bg=BG)
        panel.pack(fill='both', expand=True, padx=28, pady=22)
        tk.Label(panel, text='Choose your AI', bg=BG, fg=TEXT, font=('Segoe UI', 20, 'bold')).pack(anchor='w')
        tk.Label(panel, text='Grok (xAI) and Groq are different providers.', bg=BG, fg=MUTED, font=('Segoe UI', 10)).pack(anchor='w', pady=(3, 15))
        def label(text):
            tk.Label(panel, text=text, bg=BG, fg=TEXT, font=('Segoe UI', 10)).pack(anchor='w', pady=(8, 5))
        provider = tk.StringVar(value=self.provider)
        label('1. Provider')
        pick = ttk.Combobox(panel, textvariable=provider, values=list(PROVIDERS), state='readonly', font=('Segoe UI', 11))
        pick.pack(fill='x', ipady=5)
        label('2. API key — kept in memory until you close Jarvis')
        key = tk.Entry(panel, show='•', bg=PANEL, fg=TEXT, insertbackground=CYAN, relief='flat', font=('Segoe UI', 11))
        key.pack(fill='x', ipady=8)
        key.insert(0, self.session_key)
        label('3. Load models, then choose a text/chat model (or type its ID)')
        model = tk.StringVar(value=self.model)
        model_pick = ttk.Combobox(panel, textvariable=model, font=('Segoe UI', 11))
        model_pick.pack(fill='x', ipady=5)
        status = tk.StringVar(value='A blank key uses the matching API-key environment variable, if set.')
        tk.Label(panel, textvariable=status, bg=BG, fg=CYAN, wraplength=590, justify='left', font=('Segoe UI', 9)).pack(anchor='w', pady=12)
        row = tk.Frame(panel, bg=BG)
        row.pack(fill='x')
        def change(_=None):
            key.delete(0, 'end')
            model.set('')
            model_pick.configure(values=[])
            status.set('Enter a key for ' + provider.get() + '. Ollama does not need a key.')
        pick.bind('<<ComboboxSelected>>', change)
        def load():
            chosen, entered = provider.get(), key.get()
            load_btn.configure(state='disabled')
            status.set('Loading models…')
            def work():
                try:
                    names, err = Client(chosen, key=entered).models(), None
                except APIError as e:
                    names, err = [], str(e)
                except Exception:
                    names, err = [], 'Could not read the model list. You can enter a model ID manually.'
                def update():
                    if not win.winfo_exists():
                        return
                    load_btn.configure(state='normal')
                    if provider.get() != chosen or key.get() != entered:
                        return
                    if err:
                        status.set(err)
                    else:
                        model_pick.configure(values=names)
                        status.set(f'{len(names)} models found. Select a text/chat model; availability varies by account.')
                        model_pick.focus_set()
                self.events.put(('callback', update))
            threading.Thread(target=work, daemon=True).start()
        load_btn = self.button(row, 'Load models', load)
        load_btn.pack(side='left')
        self.button(row, 'Get API key / Ollama', lambda: webbrowser.open(PROVIDERS[provider.get()][1])).pack(side='left', padx=10)
        tk.Label(panel, text='AI sends your question and recent AI chat to the selected provider. Notes and tasks are not attached automatically. API usage may be billed by the provider. Each answer is capped at 2,048 output tokens (1,024 locally). No automatic retries.',
                 bg=BG, fg=MUTED, wraplength=590, justify='left', font=('Segoe UI', 9)).pack(anchor='w', pady=18)
        def apply():
            if not model.get().strip():
                status.set('Choose or type a text/chat model ID first.')
                return
            if provider.get() != 'Ollama (local)' and not (key.get().strip() or os.environ.get(PROVIDERS[provider.get()][0])):
                status.set('Enter an API key first.')
                return
            self.provider, self.model, self.session_key = provider.get(), model.get().strip(), key.get().strip()
            self.history.clear()
            self.ai_enabled.set(True)
            self.store.data['settings'] = {'provider': self.provider, 'model': self.model, 'voice': self.voice.get()}
            try:
                self.store.save()
            except OSError:
                status.set('Could not save preferences. Check disk space and permissions.')
                return
            self.status.set('READY  /  ' + self.provider.upper())
            win.destroy()
            self.say('SETTINGS', self.provider + ' configured with ' + self.model + '. AI context was reset. Ask a question to test the connection.')
        self.button(panel, 'Apply & start chatting', apply, accent=True).pack(anchor='e')

    def close(self):
        if self.store.data['timers']:
            if not messagebox.askyesno('Timers are active', 'Timers cannot notify while Jarvis is closed. They will be checked next time you open it. Close anyway?'):
                return
        self.closed = True
        self.session_key = ''
        self.history.clear()
        self.store.data['settings'] = {'provider': self.provider, 'model': self.model, 'voice': self.voice.get()}
        try:
            self.store.save()
        except OSError:
            messagebox.showwarning('Settings not saved', 'Could not save preferences. Check disk space and folder permissions.')
        self.root.destroy()


def main():
    root = tk.Tk()
    JarvisApp(root)
    root.mainloop()

if __name__ == '__main__':
    main()
