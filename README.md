# Sally

A voice assistant for Windows that knows your voice, remembers you, and can use your PC.

Say **"Wake up, Sally"** and talk to her normally. There is no button to press, and once she is awake you don't need to repeat her name.

![Sally's window: a glowing blue orb with PC status on the left and the conversation on the right](docs/screenshot.png)

## What she can do

| | |
|---|---|
| **Talk** | Hears you, answers out loud, and lets you interrupt with "stop" |
| **Know you** | Learns your voice from five sentences and ignores other people, TV and streams |
| **Remember** | Keeps facts about you and past conversations between restarts |
| **Use your PC** | Opens and closes apps, types, clicks buttons, finds files, runs commands |
| **Help out** | Web search, weather, YouTube, reminders, volume, "what's on my screen?" |
| **Keep going** | Uses whichever AI is quickest, and a local model when the internet is down |

## How it works

```
"Wake up, Sally"            standby.py   small speech model, waits on your PC
       |
   microphone  -> is it you? -> speech to text -> AI + tools -> voice + window
                  sherpa-onnx    faster-whisper   Gemini         Piper, pywebview
                                                  NVIDIA
                                                  Ollama (offline)
```

She times every AI's replies and asks the quickest one first. If it takes longer than two seconds, the next one is asked as well and the first answer wins. If one fails halfway through a task, another finishes it without repeating steps already done.

## Set it up

You need Windows 10 or 11, [Python 3.12](https://www.python.org/downloads/), a microphone, and about 6 GB of disk space. An NVIDIA graphics card makes her hear better and faster; without one she uses a smaller speech model.

1. Download this project and double-click **`setup.bat`**. It installs everything and downloads the speech models.
2. Put at least one free key in the `.env` file it opens:
   - Gemini: [aistudio.google.com](https://aistudio.google.com/apikey)
   - NVIDIA: [build.nvidia.com](https://build.nvidia.com) (starts with `nvapi-`)
3. Double-click **`Start Sally.bat`**. The first time, she asks you to read five sentences to learn your voice.

**To wake her by voice**, right-click `setup-standby.ps1` and choose *Run with PowerShell*. Standby then starts with Windows. `Turn off standby.bat` stops it until you next sign in; to stop it for good, disable it in Task Manager's *Startup apps*.

**To use her offline**, install [Ollama](https://ollama.com/download), then run this in the project folder:

```
ollama pull qwen3.5:4b
ollama create sally-offline -f Modelfile
```

## Things to say

- "What's the weather in London?"
- "Open Notepad and close it after ten seconds."
- "Remind me to call the dentist tomorrow at nine."
- "I have an exam on Monday." Later: "What do I have on Monday?"
- "Take a break." She stays quiet until you say her name.
- "Forget my voice" or "Learn my voice."
- "Sally, goodbye."

## Privacy and safety

**Stays on your PC:** your voice, your voiceprint, speech recognition, and the files holding her memory and conversations.

**Sent to the AI service you use:** the text of what you say to her, her saved facts, recent conversations, and anything you allow her to read. On free plans the provider may use this to improve its products.

- She asks **every time** before reading your screen, files or windows, and before running a command. No answer means no.
- Risky commands need a click or a typed `y`. This comes from a list of known risky commands, so read what she shows you before allowing it.
- Text that looks like an API key or card number is hidden before it is sent.
- Voice recognition is for convenience, **not security**. A good recording of you could fool it.
- While standby is on, the microphone is on. What it hears is checked on your PC and thrown away.

## Settings

Everything is in `.env`:

| Setting | What it does |
|---|---|
| `GEMINI_API_KEY`, `NVIDIA_API_KEY` | Your keys. One is enough. |
| `ASSISTANT_NAME` | What she answers to |
| `USER_NAME` | What she knows you as |
| `HEAD_START` | Seconds before a second AI is asked too |
| `GEMINI_MODEL`, `NVIDIA_MODEL`, `OLLAMA_MODEL` | Which models to use |
| `WHISPER_MODEL` | The speech model for the graphics card |

## Add your own ability

Write a function with type hints and a clear docstring, then add it to `ALL_TOOLS` in [`tools/__init__.py`](tools/__init__.py). The docstring is how the AI knows when to use it.

```python
def flip_coin() -> str:
    """Flip a coin and say heads or tails."""
    return random.choice(["heads", "tails"])
```

## Project layout

```
main.py        the conversation: what was said, approvals, replies
standby.py     waits for "wake up"
audio/         hearing, speaking, and recognising your voice
brain/         talking to the AIs and switching between them
tools/         everything she can do
ui/            the window
tests/         run with: venv\Scripts\python -m unittest discover tests
```

## Known limits

- Windows and English only.
- No Gmail or Calendar yet.
- Free AI plans limit how many questions you can ask per minute.

## Credits

Speech recognition by [faster-whisper](https://github.com/SYSTRAN/faster-whisper), voice by [Piper](https://github.com/OHF-Voice/piper1-gpl), voice recognition by [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx) with a [WeSpeaker](https://github.com/wenet-e2e/wespeaker) model, window by [pywebview](https://github.com/r0x0r/pywebview). Inspired by [OpenUltron](https://github.com/codeWithNitish01/OpenUltron).

## License

The code here is under the [MIT License](LICENSE). Piper is GPL-3.0, so if you share a bundle that includes it, GPL-3.0 applies to that bundle. The downloaded models have their own licences.
