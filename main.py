"""Sally: just talk to her, or type. She answers out loud and does it.

python main.py            the HUD window, with voice
python main.py --console  voice + typing in the terminal
python main.py --text     typing only in the terminal (starts faster)
"""
import ctypes
import difflib
import os
import queue
import re
import sys
import threading
import time

import hooks
from brain.llm import Brain
from brain.prompts import NAME
from tools import history, reminders

# How speech recognition sometimes spells her name.
SOUNDS_LIKE = {"sally": "sally|sallie|salley|saly|sali|selly|sully"}
CALLED = re.compile(rf"\b(?:hey |hi |okay |ok )?(?:{SOUNDS_LIKE.get(NAME.lower(), re.escape(NAME))})\b[\s,.!?:;-]*", re.I)
YES = re.compile(r"(yes|yeah|yep|yup|sure|go ahead|do it|allow it|okay|ok|confirm)\b", re.I)
NO = re.compile(r"(no|nope|nah|note|know|don't|do not|cancel|stop|never mind)\b", re.I)
HUSH = {"stop", "stop it", "stop talking", "be quiet", "quiet", "shut up", "never mind", "nevermind", "cancel"}
BYE = {"exit", "quit", "goodbye", "good bye", "bye", "shut yourself down", "go offline"}
REST = re.compile(r"((?:\w+ ){0,2}break$|take a rest|stand ?by|hold on|wait for me|don't listen|stop listening)\b", re.I)
LEARN = re.compile(r"\b(learn|teach|train|recogni[sz]e|remember)\b.{0,20}\bmy voice\b", re.I)
UNLEARN = re.compile(r"\b(forget|delete|erase)\b.{0,20}\bmy voice\b", re.I)
# What speech recognition makes out of coughs and noise.
NOISE = {"", "you", "thank you", "thanks", "thanks for watching", "bye", "um", "uh", "hmm", "mm", "mhm", "oh", "ah"}
READ_ALOUD = ["The quick brown fox jumps over the lazy dog near the river bank.",
              "Every morning I drink a cup of coffee and check my messages.",
              "Please open my music and turn the volume down a little.",
              "Tomorrow I want to finish my project before the evening.",
              "Seven bright stars were shining above the quiet old town."]
APPROVAL_WAIT = 30


def only_one(name: str) -> bool:
    """False if this program is already running. Windows forgets the mark when it ends."""
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    only_one.mark = kernel.CreateMutexW(None, False, f"Local\\{name}")
    return ctypes.get_last_error() != 183  # already exists


class Sally:
    def __init__(self, voice: bool = True):
        self.events = queue.Queue()  # (kind, text, started_at)
        self.brain = Brain()
        self.speaker = self.ears = self.who = None
        self.resting = False     # True: answer only to her name
        self.teaching = False    # learning a voice, so let every voice in
        self.stranger_at = 0.0   # when a voice she doesn't know last spoke
        self.log = []         # (who, text) for the HUD
        self.question = None  # the approval being asked
        self.thinking = False
        self.ready = False
        self.voice = voice
        hooks.approve = self.approve
        hooks.activity = lambda text: self.note("tool", text)
        hooks.notify = lambda text: self.events.put(("say", text, time.time()))

    def load(self):
        """Load the speech models. Slow, so the window opens first."""
        if self.voice and not self.ears:
            from audio.stt import Ears
            from audio.tts import Speaker
            from audio.who import VoiceID
            self.speaker, self.who = Speaker(), VoiceID()
            self.ears = Ears(self._heard, accept=self._welcome)

    def _welcome(self, speech) -> bool:
        if self.teaching or self.who.is_owner(speech):
            return True
        self.stranger_at = time.time()
        return False

    def _heard(self, text: str, at: float, speech):
        self.events.put(("sample", (text, speech), at) if self.teaching else ("heard", text, at))

    # --- for the HUD -------------------------------------------------------
    def note(self, who: str, text: str):
        self.log.append((who, text))
        print({"you": "You: ", "sally": f"{NAME}: ", "tool": "  · "}[who] + text)

    def state(self) -> str:
        if not self.ready:
            return "starting"
        if self.question:
            return "asking"
        if self.speaker and self.speaker.speaking:
            return "speaking"
        if self.thinking:
            return "thinking"
        if self.ears and self.ears.hearing:
            return "hearing"
        if time.time() - self.stranger_at < 2:
            return "stranger"
        return "resting" if self.resting else "idle"

    def level(self) -> float:
        if self.speaker and self.speaker.speaking:
            return self.speaker.level
        return self.ears.level if self.ears else 0.0

    # --- talking -----------------------------------------------------------
    def say(self, text: str, wait: bool = False):
        self.note("sally", text)
        if self.speaker:
            self.speaker.say(text, wait)

    def _quiet_at(self) -> float:
        return max(time.time(), self.speaker.ends_at if self.speaker else 0)

    def hush(self):
        if self.speaker:
            self.speaker.stop()

    # --- understanding -----------------------------------------------------
    def command_in(self, text: str, started_at: float):
        """What was asked of Sally, '' if only her name, None if not meant for her."""
        if found := CALLED.search(text):
            after, before = text[found.end():].strip(), text[:found.start()].strip(" ,.!?")
            if not re.search(r"\w", after):  # "What time is it, Sally?"
                return before
            # "Please, Sally, ..." starts with her name; "a folder called Sally Test" only mentions it.
            return after if len(before.split()) <= 2 else text
        if self.resting or text.lower().strip(" .!?,") in NOISE:
            return None
        # While she talks, only a voice she knows may cut in. Otherwise she could answer herself.
        if started_at < self._quiet_at_last() and not (self.who and self.who.owner is not None):
            return None
        return text

    def _quiet_at_last(self) -> float:
        return self.speaker.ends_at if self.speaker else 0.0

    def approve(self, action: str, spoken: str, typed_only: bool = False) -> bool:
        """Show exactly what will happen, then wait for a yes. Silence means no."""
        if any(not ch.isprintable() and ch not in "\n\t" for ch in action):
            return False  # hidden characters could disguise what is being approved
        question = time.time_ns() // 1000
        self.question = {"id": question, "title": spoken, "detail": action, "typed_only": typed_only}
        how = "type y to allow it" if typed_only else "say yes or no, or type y or n"
        print(f"\n[{NAME} wants to] {action}\n[{how}]")
        if self.speaker:
            self.speaker.say(f"{spoken}. " + ("Please type Y to allow that." if typed_only else "Shall I?"))
        asked, deadline, later, answer = self._quiet_at(), self._quiet_at() + APPROVAL_WAIT, [], None
        while answer is None and time.time() < deadline:
            try:
                kind, text, at = self.events.get(timeout=0.2)
            except queue.Empty:
                continue
            reply = CALLED.sub("", text).strip()
            if kind == "button":
                if at == question:  # a late click on an old question doesn't count
                    answer = text == "y"
            elif kind == "typed":
                answer = reply.lower() in {"y", "yes"}
            elif kind == "heard" and at > asked - 0.3:
                self.note("you", text)
                if NO.match(reply):
                    answer = False
                elif YES.match(reply) and len(reply.split()) <= 5:
                    if typed_only:
                        print("[this one needs a typed y]")
                    else:
                        answer = True
            elif kind in ("say", "quit"):
                later.append((kind, text, at))
        for event in later:
            self.events.put(event)
        self.question = None
        self.hush()
        self.note("tool", "allowed" if answer else "not allowed")
        return bool(answer)

    def learn_voice(self):
        """Have the owner read a few sentences, then recognise only that voice."""
        if not self.who:
            return self.say("I need my microphone for that, sir.")
        clips, tries, self.teaching = [], 0, True
        try:
            self.speaker.say("Let me learn your voice, sir. Please read each sentence on the screen out loud.")
            while len(clips) < len(READ_ALOUD):
                sentence, number = READ_ALOUD[len(clips)], time.time_ns() // 1000
                self.question = {"id": number, "title": f"Read this aloud ({len(clips) + 1} of {len(READ_ALOUD)})",
                                 "detail": sentence, "read": True}
                print(f"\n[read aloud] {sentence}")
                kind, value, at = self._next({"sample", "button", "typed", "quit"}, 180)
                if kind != "sample":
                    if kind == "quit":
                        self.events.put((kind, value, at))
                    return self.say("All right, sir. We can do that another time.")
                said, speech = value
                if at < self.speaker.ends_at:
                    continue  # that was Sally herself
                words = lambda t: re.findall(r"[a-z]+", t.lower())
                if difflib.SequenceMatcher(None, words(sentence), words(said)).ratio() > 0.5:
                    clips.append(speech)
                    tries = 0
                elif (tries := tries + 1) == 3:
                    self.speaker.say("I didn't catch that one, sir. Please read it once more, slowly.")
                    tries = 0
            if self.who.learn(clips):
                self.say("Thank you, sir. I know your voice now, and I'll answer only to you.")
            else:
                self.say("Those didn't all sound like one person, sir. Please try again somewhere quieter.")
        finally:
            self.question, self.teaching = None, False

    def _next(self, kinds: set, seconds: float):
        """The next event of these kinds. Others wait their turn."""
        later, deadline = [], time.time() + seconds
        try:
            while time.time() < deadline:
                try:
                    event = self.events.get(timeout=0.2)
                except queue.Empty:
                    continue
                if event[0] in kinds:
                    return event
                if event[0] == "say":
                    later.append(event)
            return "timeout", "", time.time()
        finally:
            for event in later:
                self.events.put(event)

    # --- main loop ---------------------------------------------------------
    def handle(self, kind: str, text: str, at: float) -> bool:
        """Deal with one event. Returns False when it is time to leave."""
        if kind == "quit":
            return False
        if kind in ("button", "sample"):
            return True
        if kind == "learn":
            self.learn_voice()
            return True
        if kind == "say":
            self.say(text)
            return True
        if kind == "heard":
            command = self.command_in(text, at)
            if command is None:
                return True
            called = bool(CALLED.search(text))
            self.hush()
            if called:
                self.resting = False
            if not command:
                self.note("you", text)
                self.say("Yes, sir?")
                return True
        else:
            command, called = text, True
            self.hush()
        self.note("you", text)
        plain = command.lower().strip(" .!?,")
        if plain in BYE and called:
            self.say("Goodbye, sir.", wait=True)
            return False
        if plain in HUSH:
            return True
        if REST.match(plain):
            self.resting = True
            self.say(f"Of course, sir. Say {NAME} when you need me.")
            return True
        if UNLEARN.search(plain) and self.who:
            self.who.forget()
            self.say("I've forgotten your voice, sir. I'll answer anyone now.")
            return True
        if LEARN.search(plain):
            self.learn_voice()
            return True
        self.thinking = True
        try:
            reply = self.brain.ask(command)
        finally:
            self.thinking = False
        if reply:
            history.save("user", command)
            history.save(NAME, reply)
            self.say(reply)
        return True

    def _read_keyboard(self):
        for line in sys.stdin:
            if line.strip():
                self.events.put(("typed", line.strip(), time.time()))
        self.events.put(("quit", "", time.time()))

    def run(self, keyboard: bool = True):
        import comtypes
        comtypes.CoInitialize()  # lets this thread use the volume and window tools
        self.load()
        if keyboard:
            threading.Thread(target=self._read_keyboard, daemon=True).start()
        reminders.start()
        self.ready = True
        if self.ears:
            self.ears.start()
            if self.who.owner is None:
                self.say(f"{NAME} online, sir.", wait=True)
                self.events.put(("learn", "", time.time()))  # first meeting
            else:
                self.say(f"{NAME} online, sir. I'm listening.")
            print(f'Just talk, or type. "{NAME}, stop" interrupts her, "{NAME}, goodbye" closes her.\n')
        else:
            self.say(f"{NAME} online, sir. Type a command, or exit to leave.")
        while self.handle(*self.events.get()):
            pass


if __name__ == "__main__":
    if sys.stdout is None:  # started without a terminal: keep errors, not conversations
        sys.stdout = open(os.devnull, "w", encoding="utf-8")
        sys.stderr = open("sally-errors.log", "w", encoding="utf-8", buffering=1)
    if not only_one("SallyAssistant"):
        sys.exit("Sally is already running.")
    print("Waking Sally up...")
    sally = Sally(voice="--text" not in sys.argv)
    if "--text" in sys.argv or "--console" in sys.argv:
        try:
            sally.run()
        except KeyboardInterrupt:
            pass
    else:
        from ui.hud import show
        show(sally, lambda: sally.run(keyboard=False))
