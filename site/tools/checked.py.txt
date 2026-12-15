"""The checked list: flags a person has looked at and confirmed are real numbers, so the refresh stops holding on them.
qa/checked.txt has one entry per line:   TICKER | text from the flag | why it's real (who, when)
An entry matches a flag line that starts with the ticker and contains the text. Lines starting with # are notes.
Every QA script that reports problems drops the ones on this list."""
import os
PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "checked.txt")


def load():
    out = []
    if os.path.exists(PATH):
        for line in open(PATH, encoding="utf-8"):
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            parts = [p.strip() for p in line.split("|")]
            if len(parts) >= 2 and parts[0] and parts[1]:
                out.append((parts[0], parts[1], parts[2] if len(parts) > 2 else ""))
    return out


_ENTRIES = load()


def is_checked(flag):
    # the text must appear as whole words: "eps" doesn't cover "eps-gap"
    padded = " " + flag.replace(":", " :") + " "
    return any((flag.startswith(t + " ") or flag.startswith(t + ":")) and " " + txt + " " in padded for t, txt, _ in _ENTRIES)


def drop_checked(flags):
    keep = [f for f in flags if not is_checked(f)]
    return keep, len(flags) - len(keep)
