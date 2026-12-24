"""Windows built-in speech. No downloaded voices, pip packages or policy changes."""
import base64
import json
import os
from pathlib import Path
import subprocess


def powershell(script, data='', timeout=35):
    if os.name != 'nt':
        raise RuntimeError('Voice is available on Windows. Typed commands work on other systems.')
    exe = Path(os.environ.get('SystemRoot', r'C:\Windows')) / 'System32/WindowsPowerShell/v1.0/powershell.exe'
    prefix = "$ErrorActionPreference='Stop'; [Console]::OutputEncoding=[System.Text.Encoding]::UTF8; "
    result = subprocess.run([str(exe), '-NoLogo', '-NoProfile', '-NonInteractive', '-Command', prefix + script],
                            input=data, encoding='utf-8', errors='replace', capture_output=True,
                            timeout=timeout, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    if result.returncode:
        raise RuntimeError('Windows speech is unavailable. Check your microphone, desktop-app microphone permission, and installed English speech pack. See START-HERE.txt.')
    return result.stdout.strip().lstrip('\ufeff')


def speak(text):
    encoded = base64.b64encode(text[:900].encode('utf-8')).decode('ascii')
    powershell("Add-Type -AssemblyName System.Speech; "
               "$t=[Text.Encoding]::UTF8.GetString([Convert]::FromBase64String([Console]::In.ReadToEnd())); "
               "$s=New-Object System.Speech.Synthesis.SpeechSynthesizer; "
               "try {$s.Speak($t)} finally {$s.Dispose()}", encoded, timeout=100)


def listen():
    result = powershell("""
Add-Type -AssemblyName System.Speech
$installed=[System.Speech.Recognition.SpeechRecognitionEngine]::InstalledRecognizers()
$r=$installed | Where-Object {$_.Culture.Name -like 'en-*'} | Select-Object -First 1
if ($null -eq $r) { throw 'Install an English speech recognition pack.' }
$e=New-Object System.Speech.Recognition.SpeechRecognitionEngine($r)
try {
    $e.LoadGrammar((New-Object System.Speech.Recognition.DictationGrammar))
    $e.SetInputToDefaultAudioDevice()
    $e.BabbleTimeout=[TimeSpan]::FromSeconds(8)
    $e.EndSilenceTimeout=[TimeSpan]::FromMilliseconds(700)
    $result=$e.Recognize([TimeSpan]::FromSeconds(8))
    if ($null -eq $result) { @{text='';confidence=0} | ConvertTo-Json -Compress }
    else { @{text=$result.Text;confidence=$result.Confidence} | ConvertTo-Json -Compress }
} finally { $e.Dispose() }
""", timeout=30)
    parsed = json.loads(result)
    return parsed.get('text', '')


def diagnostics():
    return powershell("""
Add-Type -AssemblyName System.Speech
$rec=@([System.Speech.Recognition.SpeechRecognitionEngine]::InstalledRecognizers() | ForEach-Object {$_.Culture.Name})
$s=New-Object System.Speech.Synthesis.SpeechSynthesizer
try { $voices=@($s.GetInstalledVoices() | ForEach-Object {$_.VoiceInfo.Name}) }
finally { $s.Dispose() }
@{recognizers=$rec;voices=$voices} | ConvertTo-Json -Compress
""", timeout=15)
