# MEDEX NEBIUS 2027

## Evidence-Aware AI Research Agent

MEDEX NEBIUS is an evidence-aware research application
designed to help users inspect the sources behind
AI-generated technical research claims.

Built by Medin Livakovic.

## Core Features

- Omega Super Brain
- Intelligent Model Routing
- Nebius Token Factory Integration
- Tavily Search Integration
- AI Council
- Self-Correction Engine
- Engineering Verification
- Confidence Engine
- Research Intelligence Engine
- Evidence and Citation Engine
- Persistent Cost Guard
- Response Validation
- Performance Monitoring
- SHA-256 Audit Logging
- Heuristic Prompt Injection Filtering

## Research Architecture

Public Research Question
    -> Tavily Search
    -> Research Intelligence
    -> Source Filtering and Ranking
    -> Evidence Report
    -> Omega Super Brain
    -> Nebius Token Factory
    -> Response Validation
    -> Citation and Quotation Checks

## Technology

- Python 3.12
- Nebius Token Factory
- Tavily Search API
- SQLite
- JSON
- Python Standard Library
- Git and GitHub

## Verified Development Results

| Verification | Result |
|---|---|
| Offline regression tests | 259/259 |
| Test failures | 0 |
| Test errors | 0 |
| Unexpected network attempts during tests | 0 |
| Clean GitHub clone | PASS |
| Isolated Python environment | PASS |
| Offline demonstration | PASS |
| Tavily live search | Successful calls recorded |
| Complete Nebius live research pipeline | Pending |

## Installation

Python 3.12 and Git are recommended.

    git clone https://github.com/Medomedex/MEDEX-NEBIUS-2027.git
    cd MEDEX-NEBIUS-2027
    python -m venv .venv

On Windows:

    .\.venv\Scripts\Activate.ps1

On Linux or macOS:

    source .venv/bin/activate

No third-party Python packages were required for the
verified offline test environment.

## Offline Testing

    python -B medex_final.py test

## Offline Demonstration

    python -B medex_final.py demo

The offline demonstration uses synthetic fixtures.
It does not call real AI providers.

## Project Status

    python -B medex_final.py status

## Live Research

    python -B medex_final.py live --help

Live execution requires explicit authorization,
valid Nebius and Tavily credentials, and available
provider credits and local budget reservations.

Provider charges may apply.

A complete successful Nebius live research run remains
pending. Offline tests must not be interpreted as proof
of successful live provider execution.

Existing budget databases must be preserved.

Never publish or commit API credentials.

## Security and Cost Controls

The project includes local request reservation limits,
response validation, explicit live authorization,
audit logging and heuristic source filtering.

These controls do not guarantee security or establish
a hard monetary spending limit.

The repository has passed local heuristic checks.
A comprehensive vulnerability audit remains pending.

## Evidence Verification Limitations

Citation checks validate exact quotation matching
against supplied source excerpts.

They do not establish factual truth, semantic
entailment, or independent source confirmation.

External source text and model responses are untrusted.

Automatic tool execution is not enabled in the
research pipeline.

## Hackathon Development

This competition project extends the existing MEDEX
architecture with a dedicated Nebius research
integration and evidence-aware research workflow.

The private MEDEX JARVIS production system is not
included in this repository.

## Judge Access

Offline testing and demonstration require no API keys.

A no-charge live testing arrangement for judges
has not yet been established.

## License

MIT License.

Copyright (c) 2026 Medin Livakovic.
