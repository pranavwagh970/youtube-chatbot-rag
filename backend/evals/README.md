# RAG evaluation suite

This evaluation runs the existing FAISS retriever and Gemini answerer against an original, timestamped rooftop-garden transcript fixture. The fixture and 25 hand-labeled questions are local project data; the run does not depend on YouTube captions or a local language model.

## Install the optional evaluation dependency

From the `backend` directory, activate the same virtual environment used by the API and install the evaluation requirements:

```powershell
python -m pip install -r requirements-eval.txt
```

Set `GEMINI_API_KEY` in `backend/.env`. The script passes that key directly to DeepEval's Gemini judge and uses the configured `GEMINI_MODEL` for generation and judging. No DeepEval account or LangSmith account is required for this local JSON report.

## Run the five-case smoke set

```powershell
python -m evals.run_eval
```

The smoke run makes one Gemini answer request for each of its five cases, then evaluates each result with Answer Relevancy, Faithfulness, and Contextual Relevancy. DeepEval judge metrics can make multiple model requests internally, so even this small run uses more API requests than the five answers alone. The script executes cases and metrics sequentially, waits 65 seconds between cases to reduce free-tier requests-per-minute errors, and retries temporary 429/503 responses up to two times with backoff. Completed cases are checkpointed locally; if a run stops, retry with `--resume` to skip completed cases.

```powershell
python -m evals.run_eval --resume
```

You can set a different wait with `--case-delay-seconds 75`. If a run hits a rate limit before completing its first case, wait for the retry interval printed by Gemini, then start again.

The report is written to `evals/results/latest-smoke.json`. That generated folder is ignored by Git.

## Run all 25 cases and retrieval metrics

```powershell
python -m evals.run_eval --split full --include-retrieval-metrics
```

The full run includes the five smoke cases and 20 additional questions. Contextual Precision and Contextual Recall are scored only on answerable cases because abstention questions do not have meaningful answer-retrieval ground truth. These two metrics increase Gemini judge usage. The full report is written to `evals/results/latest-full.json`.

The separate deterministic abstention check verifies whether the answer contains an expected refusal phrase for out-of-scope questions. It is a narrow scope/abstention check; it does not measure security or general safety.

## Save and compare a baseline

Run and inspect a baseline before using it for regression checks:

```powershell
python -m evals.run_eval --split smoke --save-baseline evals/baseline-smoke.json
```

After changing prompts, chunking, or retrieval, compare another smoke run against it:

```powershell
python -m evals.run_eval --split smoke --baseline evals/baseline-smoke.json --max-drop 0.05
```

The command exits with code 1 if any aggregate metric drops by more than the allowed amount. Keep separate smoke and full baselines, and use the same metric options for both reports. The harness never invents baseline scores; a baseline file is created only when you explicitly pass `--save-baseline` after a real Gemini-backed run.

## Scope and limitations

- The fixture is synthetic and is meant to demonstrate evaluation wiring. Its scores are not evidence of performance on arbitrary YouTube transcripts.
- Gemini API access and free-tier limits depend on the active AI Studio project and model. A quota or model-access error stops the run without a paid fallback.
- The report contains generated answers, retrieved chunk IDs, metric scores, and judge reasons. Review it before sharing or committing it.
- LangSmith tracing is off by default. Set its optional backend variables to trace retrieval and answer generation; the judge's internal calls are not traced by this runner.

## Optional LangSmith tracing

Tracing is disabled unless `LANGSMITH_TRACING=true` and `LANGSMITH_API_KEY` are both set in `backend/.env`. Set `LANGSMITH_PROJECT` to choose a project name and `LANGSMITH_ENDPOINT` to match your LangSmith data region (AWS US: `https://aws.api.smith.langchain.com`; GCP US: `https://api.smith.langchain.com`). The app and evaluation runner then send trace data for retrieval and answer generation to LangSmith; traces include questions, retrieved transcript text, and answers. Enable this only when you are comfortable sending that content to LangSmith. Keep the key on the backend and out of Git.
