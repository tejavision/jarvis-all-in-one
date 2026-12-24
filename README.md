# Jarvis - Captain Edition

**A desktop assistant for Windows that runs on your own machine.** Python and Tkinter, no external Python packages: it answers local commands itself (arithmetic, notes, timers, opening things) and sends everything else to an AI provider you choose. Voice input through Windows speech, and secrets stay in the session, never on disk.

It is for anyone who wants a small assistant they can read the source of, on a Windows laptop, without a subscription tied to one vendor.

## Run it

1. Read `START-HERE.txt` first. It covers privacy, where data is stored, setup and limitations.
2. `install.bat` - checks the Python install and prepares the app.
3. `START-JARVIS.bat` - starts it.

Python 3.10+ with Tkinter. No external Python dependencies. If something does not start, run `DIAGNOSE.bat`.

Tests: `python -m unittest discover -s tests -v` from this folder.

## Source map

- `jarvis.py`: UI, background API requests, voice review, timer notifications.
- `core.py`: local command routing, bounded arithmetic and atomic JSON storage.
- `providers.py`: Grok Responses, Groq Chat, Gemini GenerateContent and Ollama.
- `windows_voice.py`: Windows System.Speech via fixed PowerShell commands.
- `diagnose.py`: local prerequisite checks, no credential output.
- `tests/test_jarvis.py`: offline unit and HTTP-boundary tests.

Windows launchers contain CRLF line endings and work from paths containing spaces. Keep a single application instance open; concurrent data writes are not supported.

## API design

Provider endpoints are fixed. Model names are selected from current provider lists or entered by the user. Secrets are session-only (or read from environment). The HTTP layer blocks redirects and uses TLS verification for cloud endpoints. HTTP errors are translated without displaying raw provider bodies or headers. Local commands do not enter AI conversation history. AI replies cannot call tools. Successful AI chat context retains at most six pairs and resets when applying settings. The per-request output cap is not a monetary budget; provider billing still applies. Grok reasoning items are not retained in subsequent stateless requests; only visible conversation text is included. AI features here are text-only, with no search tool.

## Primary API references

- https://docs.x.ai/developers/rest-api-reference/inference/responses
- https://console.groq.com/docs/api-reference
- https://ai.google.dev/api/generate-content
- https://ai.google.dev/api/models
- https://docs.ollama.com/api/chat
- https://docs.ollama.com/api/tags
- https://learn.microsoft.com/en-us/dotnet/api/system.speech.recognition.speechrecognitionengine

## License

MIT. See [LICENSE](LICENSE).

## Feedback

Something does not start, or a provider stops working? [Open an issue](https://github.com/tejavision/jarvis-all-in-one/issues/new) with what `DIAGNOSE.bat` printed (it does not print credentials).

## AI assistance

Built with AI assistance: the design and the rules were mine, most of the code was written by AI tools.
