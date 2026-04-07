# GDA / GDI System Automation

**GDA (Governed Decision Architecture)** — automation for technology scouting: AI-assisted research, structured evidence, and weighted scoring for irrigation and related agrifood technologies.

This repository contains:

| Folder | Contents |
|--------|----------|
| `Development/` | Python scoring engine, research pipeline, and data inputs |
| `Documentation/` | Client notes, exports, and reference materials |

Full technical documentation (architecture, scoring framework, run modes, API keys) lives in [`Development/GDA_SYSTEM_OVERVIEW.md`](Development/GDA_SYSTEM_OVERVIEW.md).

## Quick start

1. **Python 3.10+** recommended.

2. Create a virtual environment and install dependencies:

   ```bash
   cd Development
   python -m venv .venv
   .venv\Scripts\activate
   pip install -r requirements.txt
   ```

3. **API keys** — create `Development/.env` (this file is gitignored):

   ```env
   ANTHROPIC_API_KEY=your-key-here
   OPENAI_API_KEY=your-key-here
   ```

   Scoring-only mode can run without keys in many cases; research and batch modes need at least one key. See the system overview for details.

4. **Run** (from `Development/`):

   ```bash
   python main.py --mode score
   python main.py --mode research --company "Company Name"
   python main.py --mode batch --input data/new_companies.txt
   ```

## Repository layout

```
├── Documentation/          # Reference docs and exports
├── Development/
│   ├── main.py             # CLI entry point
│   ├── requirements.txt
│   ├── GDA_SYSTEM_OVERVIEW.md
│   ├── src/                # Pipeline and agents
│   └── data/               # Input lists / CSVs (see overview)
└── README.md
```

## Contributing this repo to GitHub

1. Create a **new empty repository** on GitHub (no README, no `.gitignore` from the template, to avoid merge noise).

2. In a terminal at **this folder** (`GDA_GDI System Automation`):

   ```bash
   git init
   git add .
   git commit -m "Initial commit: GDA scoring engine, docs, and automation"
   git branch -M main
   git remote add origin https://github.com/YOUR_USERNAME/YOUR_REPO.git
   git push -u origin main
   ```

Replace `YOUR_USERNAME` and `YOUR_REPO` with your GitHub user and repository name. Use SSH instead if you prefer: `git@github.com:YOUR_USERNAME/YOUR_REPO.git`.

If GitHub shows a login prompt, use a [personal access token](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/managing-your-personal-access-tokens) as the password when using HTTPS, or set up SSH keys.

## License

Add a `LICENSE` file if you want to specify terms for others using this code.
