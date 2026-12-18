"""How tools reach the user. main.py replaces these with the voice and HUD versions."""

REFUSED = "The user did not allow this. Do not retry it."


def approve(action: str, spoken: str, typed_only: bool = False) -> bool:
    print(f"\n[Sally wants to] {action}")
    return input("Allow? (y/n): ").strip().lower() in {"y", "yes"}


def approve_private(what: str) -> bool:
    """Ask before anything private is read. What is read goes to the AI service, so ask every time."""
    return approve(f"{what}\n\nWhat I find is sent to the online AI so it can answer you.", f"I need to {what}")


def activity(text: str):
    print(f"[tools] {text}")


def notify(text: str):
    print(f"\nSally: {text}")
