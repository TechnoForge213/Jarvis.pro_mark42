# JARVIS Enterprise Platform

JARVIS now ships as a product-style platform with two core local surfaces:

- `JARVIS` for multimodal assistant workflows
- `JARVIS CODE` for terminal-first coding, approvals, and local execution

The current build is aimed at an enterprise-ready v1:

- hybrid deployment profiles (`local`, `hybrid`, `cloud-augmented`)
- capability registry and role modes
- knowledge ingestion and persistent memory
- orchestration for executive, operator, analyst, engineer, and strategist flows
- internal enterprise evals with honest benchmark ranking against fixed reference profiles
- refreshed copper/orange brand system for web and terminal surfaces

## Core Platform Features

- Voice-first assistant mode
- JARVIS brain with LLM, memory, search, finance, automation, docs, email, and integrations
- `JARVIS CODE` terminal mode with planning, safe inspection, approvals, and local tool orchestration
- Enterprise API endpoints for runtime metadata, capability discovery, orchestration, ingestion, and evals
- Browser mission-control UI with scorecards, deployment metadata, and live chat

## Quick Start

### Install

```bash
pip install -r Requirements.txt
cd ui
npm install
```

### Run Voice Mode

```bash
python main.py
```

### Run JARVIS CODE

```bash
python main.py --mode code
```

`python main.py --mode cli` still works and launches the same `JARVIS CODE` surface.

## JARVIS CODE

`JARVIS CODE` is the local coding surface for this project.

- It connects to the JARVIS brain through `JarvisBridge`
- It inspects files and searches safely before proposing local actions
- It requires approval before file writes and non-trivial shell commands
- It uses a full-screen Textual interface when `textual` is installed
- It falls back to a console experience when Textual is unavailable
- It can run the enterprise eval suite directly with `/eval`

Common commands inside `JARVIS CODE`:

- `/plan`
- `/approve`
- `/reject`
- `/read`
- `/search`
- `/diff`
- `/run`
- `/status`
- `/eval`

## Enterprise API

Start the backend and use these API surfaces:

- `GET /api/platform/capabilities`
- `GET /api/platform/runtime`
- `GET /api/platform/deployment-profile`
- `POST /api/platform/orchestrate`
- `POST /api/platform/ingest`
- `POST /api/evals/run`
- `GET /api/evals/report/{run_id}`

The evaluation endpoints use the internal `JARVIS Enterprise Capability Standard v1` and return a scorecard with transparent note text explaining that the ranking is internal benchmarking, not an official world leaderboard.

## Browser UI

Start the backend and then run the UI dev server:

```bash
python main.py
cd ui
npm run dev
```

Open `http://localhost:3000`.

The mission-control UI now shows:

- live chat with the JARVIS brain
- deployment profile metadata
- role modes and available capabilities
- enterprise eval scorecards and leaderboard

## Brand Assets

Brand assets live in `ui/public/brand`:

- `jarvis-wordmark.svg`
- `jarvis-icon.svg`
- `brand-manifest.json`

Shared design tokens live in `ui/src/styles/brand-tokens.css`.
