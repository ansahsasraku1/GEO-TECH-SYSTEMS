"""Set up (or change) the owner's super admin quiz.

Run this on your own computer, in the project folder:

    venv\\Scripts\\python.exe setup_super_admin.py

It asks for a username and six private questions with their answers. The answers are
typed hidden and saved only as salted hashes, together with the questions, in
.streamlit/secrets.toml. That file is never uploaded to GitHub.

To log in: type the username, leave the PIN empty, press Log in, then answer the quiz.
"""
import getpass
import json
import re
import sys
import tomllib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from utils import super_admin  # noqa: E402

SECRETS = Path(__file__).resolve().parent / ".streamlit" / "secrets.toml"
QUESTIONS = 6


def ask(prompt: str, hidden: bool = False) -> str:
    while True:
        value = (getpass.getpass(prompt) if hidden else input(prompt)).strip()
        if value:
            return value
        print("  Please type something.")


def strip_old_block(text: str) -> str:
    out, skipping = [], False
    for line in text.splitlines():
        header = re.match(r"^\s*\[\[?\s*([^\]]+?)\s*\]\]?\s*$", line)
        if header:
            skipping = header.group(1).split(".")[0].strip() == "super_admin"
        if not skipping:
            out.append(line)
    return "\n".join(out).rstrip() + "\n"


def main() -> None:
    print(__doc__.split("Run this")[0].strip(), "\n")
    if not SECRETS.exists():
        sys.exit(f"Could not find {SECRETS}. Run this from the project folder.")
    username = ask("Super admin username (letters/numbers, not a staff username): ").lower()
    if not re.fullmatch(r"[a-z0-9._-]{3,30}", username):
        sys.exit("Username must be 3 to 30 characters: letters, numbers, . _ -")
    full_name = ask("Your full name (shown in the app): ")
    print("\nNow six questions only you can answer. Avoid things people can find online.")
    print("Answers are typed hidden; capital letters and punctuation will not matter.\n")
    items = []
    for i in range(1, QUESTIONS + 1):
        q = ask(f"Question {i}: ")
        while True:
            a = ask(f"  Answer {i} (hidden): ", hidden=True)
            if not super_admin.normalize_answer(a):
                print("  The answer needs at least one letter or number.")
                continue
            if super_admin.normalize_answer(ask(f"  Type answer {i} again: ", hidden=True)) == \
                    super_admin.normalize_answer(a):
                break
            print("  The two answers did not match. Try again.")
        items.append((q, super_admin.hash_answer(a)))

    block = ["", "# Owner's super admin quiz (written by setup_super_admin.py). Answers are hashed.",
             "[super_admin]", f"username = {json.dumps(username)}", f"full_name = {json.dumps(full_name)}"]
    for q, h in items:
        block += ["", "[[super_admin.questions]]", f"question = {json.dumps(q)}",
                  f"answer_hash = {json.dumps(h)}"]
    text = strip_old_block(SECRETS.read_text(encoding="utf-8")) + "\n".join(block) + "\n"
    tomllib.loads(text)                                   # never save a broken file
    SECRETS.write_text(text, encoding="utf-8")
    print(f"\nSaved. Restart the app, then log in as '{username}' with an empty PIN.")
    print("You need 4 of the 6 answers right. Three failed tries lock it for 30 minutes.")


if __name__ == "__main__":
    main()
