# What am I installing, and why?

You have VS Code. Here is everything else.

Four of the five have **no icon and no window**. They're plumbing — they sit
underneath and do their job silently. That feels strange at first on a Mac,
where you're used to apps you can see. It's normal.

---

## 1. Xcode Command Line Tools

**The everyday version:** before a builder starts a job, they need a basic
toolbox — screwdrivers, a drill, a tape measure. Nothing gets built without
them, and nobody thinks about them.

A brand-new Mac doesn't come with the developer equivalent. This installs it.
It also quietly gives you **Git** — the tool that tracks every change you make
to your code — so that's one less thing to install separately.

> **Do not install "Xcode" from the App Store.** That's the full 15GB app for
> building iPhone apps. You want only the *Command Line Tools*, which is the
> `xcode-select --install` command in SETUP.md. Different thing, 200x smaller.

**Invisible.** No icon.

---

## 2. Homebrew

**The everyday version:** the App Store, but for tools that don't have icons.

Instead of downloading an installer and double-clicking it, you type
`brew install postgresql@16` and it fetches it, installs it, and knows how to
update or remove it later. Everything stays tidy and in one place.

**Formally:** a *package manager*. Every operating system used for development
has one; macOS doesn't ship with one, so Homebrew became the standard.

**Invisible.** You use it by typing commands.

---

## 3. Python 3.11

Your Mac already has a Python. Here's the thing: it belongs to macOS.

**The everyday version:** it's the wiring inside your walls. The house needs it
to work. You don't cut into it to plug in a lamp — you use a socket.

So you install your own Python alongside it and leave the system's alone. If you
break yours, you reinstall it in two minutes. If you break the system's, you can
break parts of macOS.

Then, inside the project, you make a **virtual environment** (`.venv`).

**The everyday version:** a separate toolbox for this one job. Every project gets
its own, so the tools for your FYP never clash with the tools for some other
project. You "activate" it when you sit down to work, like opening the right
toolbox before starting.

That's the `source .venv/bin/activate` line you'll type at the start of every
session. When it's active, your Terminal prompt starts with `(.venv)`.

---

## 4. PostgreSQL

**The everyday version:** a filing cabinet that is extremely good at answering
questions about its own contents. Ask it *"which notes did Sazzad submit for
Topic 3 in the last week, and which claims came from them?"* and it answers in
milliseconds, without opening every drawer.

That question-answering is the whole reason your Investigation Report chose it
(§2.3.7). Your attribution feature and your coverage detection are both just
questions asked of this cabinet.

**Formally:** a relational database management system.

**Invisible.** It runs in the background whenever your Mac is on.

---

## 5. A database viewer — optional, but get one

Postgres has no interface at all. It's a service, not an app. A viewer gives you
a window into it: click through tables, see actual rows.

**Why it's worth it for you specifically:** when your pipeline starts writing
claim units and provenance links, you will want to *look* at them and check they
look right — not guess, and not write a query every time.

- **TablePlus** — Mac-native, clean, free tier is plenty. Easiest start.
- **DBeaver** — completely free, works with everything, less pretty.

Either is fine. This is the one thing on the list with an icon.

---

# Setting up VS Code

## Extensions

Press `Cmd + Shift + X`, search each name, click Install.

| Extension | What it does for you |
|---|---|
| **Python** (Microsoft) | Essential. Autocomplete, running files, debugging. |
| **Ruff** | Formats your code consistently and flags mistakes as you type. |
| **Error Lens** | Shows the error *next to the line*, instead of hiding it in a panel at the bottom. Small change, big difference when you're learning. |
| **GitLens** | Shows who changed what, when. Useful for the development record your methodology requires. |

## Two settings that trip up everyone

**Tell VS Code which Python to use.**
After you've created `.venv`, press `Cmd + Shift + P`, type
`Python: Select Interpreter`, and choose the one with `.venv` in its path.

Skip this and VS Code underlines every import in red even though your code runs
perfectly. It's the single most common "why is it broken" moment for beginners —
and it isn't broken, VS Code is just looking at the wrong Python.

**Turn on the `code` command.**
Press `Cmd + Shift + P`, type `Shell Command: Install 'code' command in PATH`.

Now typing `code .` in a Terminal opens that folder in VS Code.

## The Terminal

macOS has one built in (Spotlight → "Terminal"), but you'll mostly use the one
*inside* VS Code:

**`Ctrl + `` `** — that's the backtick key, top-left of your keyboard, under Esc.

Same tool, same window as your code. This is where every command in `SETUP.md`
goes, and where you'll start the app.

---

# Who runs what

| | Runs where |
|---|---|
| Writing and editing code | Claude writes files straight into this folder |
| Postgres, the API, Streamlit, the spikes | **You**, in your Terminal |
| Reading errors and deciding the fix | Claude — paste the output |

Claude cannot start your app or your database. Those live on your Mac and only
you can run them. The loop is: Claude writes → you run → you paste what happened.

---

# FAQ

## I already have VS Code — why do I need Xcode too?

You don't. You need **Xcode Command Line Tools**, which despite the name is not
Xcode and is not an app.

VS Code and the Command Line Tools do different jobs:

- **VS Code** writes code. It's an editor — a very good one, but it only edits text.
- **Xcode Command Line Tools** is what actually *builds and runs* things. Compilers,
  Git, and the system libraries other tools expect to find.

The everyday version: VS Code is the recipe book and the counter. The Command Line
Tools are the oven and the gas line. Beautiful prep, but nothing cooks.

|  | Size | Icon | Needed |
|---|---|---|---|
| Xcode (the App Store app) | ~15GB | yes | **no** — that's for building iPhone apps |
| Xcode Command Line Tools | ~700MB | **none** | **yes** |

Three things that break without it:

1. **Homebrew won't install.** It checks for these tools and refuses without them —
   so no PostgreSQL, no Python 3.11, nothing downstream.
2. **Git comes from it.** No version control, and the methodology in your IR
   (§3.1.2.11) requires an auditable development record.
3. **Some packages compile C code as they install** — `psycopg` and `opencv` in
   your `requirements.txt` both do. Without a compiler, `pip install` fails with
   errors that look like the package is broken when really your Mac just can't
   build it.

Nothing appears in your dock. Run `xcode-select --install` once and forget it.

## How much disk will all this take?

About **5–6 GB** — roughly 1% of a 512GB Mac.

| | Size | Where it lives |
|---|---|---|
| Xcode Command Line Tools | ~1.5 GB | system |
| AI models (TrOCR, NLI, embeddings, spaCy) | ~2.1 GB | `~/.cache/huggingface` |
| Python packages (`.venv`) | ~0.7 GB | this project folder |
| Homebrew and its taps | ~0.5 GB | `/opt/homebrew` |
| pip download cache | ~0.3 GB | `~/Library/Caches` |
| Python 3.14 + dependencies | ~0.3 GB | `/opt/homebrew` |
| PostgreSQL 17 + empty database | ~0.1 GB | `/opt/homebrew` |
| Code, corpus, test uploads | < 0.1 GB | this project folder |

Two things that aren't where you'd expect:

**The models are the biggest item and they are NOT in this folder.** They download
once into a shared cache in your home directory, and any project on your Mac
reuses them. Delete this project folder and those 2.1 GB stay behind — clear them
separately if you ever want the space.

**`.venv` is disposable.** Delete it any time and rebuild in minutes from
`requirements.txt`. That's why it's gitignored — never commit it, never back it up.

Cleanup, if you ever need the space:

```bash
du -sh ~/.cache/huggingface   # how large the model cache has grown
pip cache purge               # drop pip's download cache (safe)
brew cleanup                  # drop old versions of brew packages
```
