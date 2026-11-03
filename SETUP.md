# Day 1 — macOS environment setup

Run everything here in **your own Terminal** (Spotlight → "Terminal"), not anywhere else.
Work through it top to bottom. If a step errors, stop and paste the error to Claude.

Estimated time: 45–60 minutes, most of it downloads running in the background.

---

## 1. Command line tools

```bash
xcode-select --install
```

A dialog appears — click Install and wait. If it says "already installed", move on.

---

## 2. Homebrew

Homebrew is the package manager for macOS. It's how you install everything else.

```bash
/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
```

At the end it prints two or three `echo` commands under "Next steps". **Run them.**
They add Homebrew to your PATH — skip this and nothing below will work.

Verify:

```bash
brew --version
```

---

## 3. Python 3.14

macOS ships with a Python, but don't use it for projects.

Use **3.14**, not something older. As of September 2026, numpy and scipy have
already dropped support for Python 3.11 — picking it would quietly pin you to
outdated versions of core libraries. Every package in `requirements.txt` ships
wheels for 3.14. Your IR says "Python 3.11 **or later**" (2.3.4), so this needs
no report amendment.

If `brew install python@3.14` says no such formula, run `brew search python@`
and take the highest version offered.

```bash
brew install python@3.14
```

Verify:

```bash
python3.14 --version
```

---

## 4. PostgreSQL

```bash
brew install postgresql@17
brew services start postgresql@17
echo 'export PATH="/opt/homebrew/opt/postgresql@17/bin:$PATH"' >> ~/.zshrc
source ~/.zshrc
```

Create the project database and user:

```bash
createdb notesynth
psql notesynth -c "CREATE USER notesynth WITH PASSWORD 'notesynth' SUPERUSER;"
```

Verify:

```bash
psql notesynth -c "SELECT version();"
```

You should see a PostgreSQL 17 version string.

---

## 5. Virtual environment and dependencies

A virtual environment keeps this project's packages separate from everything else
on your Mac. You activate it each time you work on the project.

```bash
cd ~/A/Study/"FYP System Development"/notesynth
python3.14 -m venv .venv
source .venv/bin/activate
```

Your Terminal prompt should now begin with `(.venv)`, like this:

```
(.venv) sazzadbinazhar@Sazzads-MacBook-Air notesynth %
```

**`(.venv)` is something the Terminal SHOWS you — never something you type.**
It's a badge telling you the virtual environment is active. Type your commands
on their own, exactly as written below. Then:

```bash
pip install --upgrade pip
pip install -r requirements.txt
python -m spacy download en_core_web_sm
```

This pulls PyTorch and a few models — expect 5–10 minutes and a couple of GB.

Lock your exact versions so the environment is reproducible — your methodology
requires an auditable record (IR 3.1.2.11):

```bash
pip freeze > requirements.lock.txt
```

Commit that file. Re-run it whenever you add a package.

**Every future session starts with:**

```bash
cd ~/A/Study/"FYP System Development"/notesynth
source .venv/bin/activate
```

---

## 6. Gemini API key

1. Go to https://aistudio.google.com/apikey
2. Create an API key (free tier is fine for this project)
3. Set up your env file:

```bash
cp .env.example .env
```

4. Open `.env` in VS Code and paste the key after `GEMINI_API_KEY=`

`.env` is gitignored. Never commit it, never paste the key into a chat.

---

## 7. Git

```bash
git init
git add .
git commit -m "Sprint 0: project skeleton and environment setup"
```

Then create a **private** repo on GitHub and follow its "push an existing repository"
instructions. Private matters — this is assessed work.

---

## 8. Run the spikes

With `.venv` active:

```bash
python spikes/spike_01_mps.py
python spikes/spike_03_gemini.py
python spikes/spike_04_nli.py
python spikes/spike_05_embeddings.py
```

For the handwriting one, photograph a page of your own handwritten notes,
put it in `spikes/`, and run:

```bash
python spikes/spike_02_trocr.py spikes/your_photo.jpg
```

Paste all five outputs back to Claude. Between them they test every technical
assumption the Investigation Report makes — before you build anything on top of them.
