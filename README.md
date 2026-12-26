# MEDEX NEBIUS – Evidence-Aware Research Agent

**Release candidate / draft. Replace placeholders and verify all claims before publishing.**

MEDEX NEBIUS is an evidence-aware research CLI designed to help technical researchers find and inspect supporting sources. It extends an existing MEDEX architecture while keeping the private production system outside the competition release.

## Architecture

Public question → Omega Super Brain → Tavily search adapter → Research Engine → source normalization, filtering, deduplication and ranking → evidence report → Nebius Token Factory inference via the existing adapter → strict JSON and exact quotation matching → cited claims.

The local cost guards constrain request reservations; they are not hard dollar limits. Source text and model output are untrusted. Source filtering is heuristic; exact quote matching does not prove that a claim follows from a quote, that sources are independent, or that a statement is true. No automatic tool execution is intended in this research path.

## Setup

1. Install Python [verify supported version; development uses Python 3.12].
2. Clone [PUBLIC REPOSITORY URL].
3. Create and activate a virtual environment. Install the project's verified dependencies (for example `python -m pip install -r requirements.txt` if the reviewed release includes that file). Document any additional setup here.
4. From the repository root:

```powershell
python -B medex_final.py test
python -B medex_final.py demo
python -B medex_final.py live
python -B medex_final.py status
```

The offline demo uses synthetic fixtures, not real provider calls. Live mode requires valid Nebius and Tavily API keys, available credits, and interactive confirmation. Keys may be entered at the hidden prompt or supplied through an appropriate local secret mechanism. Never commit them. For previously used cost databases, supply `--nebius-budget` and `--tavily-budget` with their existing paths. New databases are for first use only.

## Testing instructions

Use a public research question, for example:

```powershell
python -B medex_final.py live --question "What does NIST recommend for identifying and managing AI risks?"
```

Inspect the returned source URLs, quotes, and claims. `CITATIONS_CHECKED` means quotes match the source excerpts, not that facts have been verified. A failed or unsupported response should not be represented as success. The local receipt includes the source hash so test results can be associated with the tested version.

Actual live model and usage: [FILL FROM SUCCESSFUL RUN AND PROVIDER DASHBOARDS].

Judge access / credentials and cost arrangements: [PROVIDE A SAFE, WORKING, NO-CHARGE TEST OPTION FOR JUDGES; NEVER PUBLISH PERSONAL API KEYS].

## Development during the submission window

Existing MEDEX architecture predates the hackathon. Document the actual new Nebius adapter, safety mechanisms, research integration, evidence matching and demonstration work completed on or after December 18, 2026. Provide dated commits and identify any reused components. Do not claim pre-existing work was newly created.

## License

[Select an OSI-approved license for the competition release only, confirm rights to all included files and add the full license at repository root. Do not publish the private MEDEX production system.]
