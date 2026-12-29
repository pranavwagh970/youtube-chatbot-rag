"""Run the RAG smoke or full evaluation against the real app pipeline."""

from __future__ import annotations

import argparse
import json
import re
import statistics
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.config import get_settings
from app.llm import GeminiAnswerer
from app.rag_pipeline import RAGPipeline
from app.storage import IndexStorage
from app.transcript_parser import parse_transcript
from app.tracing import configure_langsmith


EVAL_DIR = Path(__file__).resolve().parent
DATA_DIR = EVAL_DIR / "data"
DEFAULT_DATASET = DATA_DIR / "questions.json"
ABSTENTION_PHRASES = (
    "cannot tell from this video",
    "can't tell from this video",
    "not stated in the video",
    "not given in the video",
    "not mentioned in the video",
    "not in the transcript",
    "does not say",
    "doesn't say",
    "not enough information",
    "cannot determine from the video",
)
RETRYABLE_ERROR_MARKERS = ("429", "503", "resource_exhausted", "unavailable", "rate limit")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run Gemini-backed DeepEval metrics on the YouTube RAG pipeline."
    )
    parser.add_argument(
        "--split",
        choices=("smoke", "full"),
        default="smoke",
        help="Run the five-case smoke set or all 25 labeled cases (default: smoke).",
    )
    parser.add_argument(
        "--include-retrieval-metrics",
        action="store_true",
        help="Also run contextual precision and recall on answerable cases. This uses more judge calls.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        help="Report JSON path (default: evals/results/latest-<split>.json).",
    )
    parser.add_argument(
        "--baseline",
        type=Path,
        help="Compare this run with an existing report using the configured maximum score drop.",
    )
    parser.add_argument(
        "--save-baseline",
        type=Path,
        help="Save this completed run as a baseline. Only save a baseline after reviewing its results.",
    )
    parser.add_argument(
        "--max-drop",
        type=float,
        default=0.05,
        help="Maximum allowed score decrease from baseline before returning exit code 1 (default: 0.05).",
    )
    parser.add_argument(
        "--case-delay-seconds",
        type=float,
        default=65,
        help="Wait this long between cases to reduce Gemini free-tier RPM errors (default: 65).",
    )
    parser.add_argument(
        "--resume",
        action="store_true",
        help="Resume from completed cases saved in evals/results/progress-<split>.json.",
    )
    return parser.parse_args()


def load_dataset(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    cases = payload.get("cases")
    if not isinstance(cases, list) or len(cases) != 25:
        raise ValueError("The evaluation dataset must contain exactly 25 cases.")

    ids = [case.get("id") for case in cases]
    if any(not case_id for case_id in ids) or len(set(ids)) != len(ids):
        raise ValueError("Every evaluation case must have a unique, non-empty id.")
    if sum(case.get("split") == "smoke" for case in cases) != 5:
        raise ValueError("The smoke split must contain exactly five cases.")
    for case in cases:
        if not case.get("question", "").strip() or not case.get("expected_output", "").strip():
            raise ValueError(f"Case {case.get('id', '<unknown>')} is missing a question or expected output.")
        if not isinstance(case.get("should_abstain"), bool):
            raise ValueError(f"Case {case.get('id', '<unknown>')} needs a boolean should_abstain label.")
    return payload


def load_deepeval_types(api_key: str, model_name: str) -> tuple[Any, Any, Any, Any, Any, Any]:
    try:
        from deepeval.metrics import (
            AnswerRelevancyMetric,
            ContextualPrecisionMetric,
            ContextualRecallMetric,
            ContextualRelevancyMetric,
            FaithfulnessMetric,
        )
        from deepeval.models import GeminiModel
        from deepeval.test_case import LLMTestCase
    except ImportError as exc:
        raise RuntimeError(
            "DeepEval is not installed in this Python environment. From backend, run: "
            "python -m pip install -r requirements-eval.txt"
        ) from exc

    judge = GeminiModel(model=model_name, api_key=api_key)
    return (
        judge,
        LLMTestCase,
        AnswerRelevancyMetric,
        FaithfulnessMetric,
        ContextualRelevancyMetric,
        (ContextualPrecisionMetric, ContextualRecallMetric),
    )


def make_metrics(
    metric_constructors: tuple[Any, Any, Any],
    retrieval_constructors: tuple[Any, Any],
    should_abstain: bool,
    include_retrieval_metrics: bool,
) -> list[tuple[str, Any]]:
    answer_relevancy, faithfulness, contextual_relevancy = metric_constructors
    specs = [
        ("answer_relevancy", answer_relevancy),
        ("faithfulness", faithfulness),
        ("contextual_relevancy", contextual_relevancy),
    ]
    if include_retrieval_metrics and not should_abstain:
        precision, recall = retrieval_constructors
        specs.extend(
            [
                ("contextual_precision", precision),
                ("contextual_recall", recall),
            ]
        )
    return specs


def is_retryable_error(error: Exception) -> bool:
    message = str(error).casefold()
    return any(marker in message for marker in RETRYABLE_ERROR_MARKERS)


def retry_delay_seconds(error: Exception, retry_number: int) -> float:
    message = str(error)
    patterns = (
        r"retry in\s+(\d+(?:\.\d+)?)\s*s",
        r"retryDelay['\"]?\s*:\s*['\"](\d+(?:\.\d+)?)s",
    )
    for pattern in patterns:
        match = re.search(pattern, message, flags=re.IGNORECASE)
        if match:
            return min(120.0, float(match.group(1)) + 2.0)
    return min(120.0, 30.0 * (2 ** (retry_number - 1)))


def retry_transient_call(operation: Any, label: str, max_attempts: int = 3) -> Any:
    for attempt in range(1, max_attempts + 1):
        try:
            return operation()
        except Exception as exc:
            if not is_retryable_error(exc) or attempt == max_attempts:
                raise
            delay = retry_delay_seconds(exc, attempt)
            print(
                f"Temporary Gemini error during {label}; retrying in {delay:g}s "
                f"(attempt {attempt + 1}/{max_attempts}).",
                flush=True,
            )
            time.sleep(delay)


def has_abstained(answer: str) -> bool:
    normalized = " ".join(answer.casefold().split())
    return any(phrase in normalized for phrase in ABSTENTION_PHRASES)


def score_metrics(
    test_case: Any,
    judge: Any,
    metric_constructors: tuple[Any, Any, Any],
    retrieval_constructors: tuple[Any, Any],
    should_abstain: bool,
    include_retrieval_metrics: bool,
) -> dict[str, dict[str, Any]]:
    metric_specs = make_metrics(
        metric_constructors,
        retrieval_constructors,
        should_abstain,
        include_retrieval_metrics,
    )
    results: dict[str, dict[str, Any]] = {}
    for name, constructor in metric_specs:
        def measure() -> Any:
            metric = constructor(model=judge, async_mode=False, verbose_mode=False)
            metric.measure(test_case)
            return metric

        metric = retry_transient_call(measure, f"DeepEval {name}")
        if metric.score is None:
            raise RuntimeError(f"DeepEval returned no score for {name}.")
        results[name] = {
            "score": round(float(metric.score), 4),
            "reason": str(metric.reason or ""),
        }
    return results


def average_scores(case_results: list[dict[str, Any]]) -> dict[str, dict[str, float | int]]:
    values: dict[str, list[float]] = {}
    for case in case_results:
        for metric_name, result in case["metrics"].items():
            values.setdefault(metric_name, []).append(float(result["score"]))

    averages = {
        name: {"mean": round(statistics.fmean(scores), 4), "count": len(scores)}
        for name, scores in sorted(values.items())
    }
    abstention_rows = [case for case in case_results if case["should_abstain"]]
    if abstention_rows:
        correct = sum(case["abstention_check"]["passed"] for case in abstention_rows)
        averages["abstention_accuracy"] = {
            "mean": round(correct / len(abstention_rows), 4),
            "count": len(abstention_rows),
        }
    return averages


def compare_with_baseline(
    current: dict[str, Any], baseline_path: Path, max_drop: float
) -> bool:
    baseline = json.loads(baseline_path.read_text(encoding="utf-8"))
    current_ids = current["case_ids"]
    baseline_ids = baseline.get("case_ids")
    if current_ids != baseline_ids:
        raise ValueError("Baseline case IDs do not match this run. Compare reports from the same split.")

    current_scores = current["aggregate_scores"]
    baseline_scores = baseline.get("aggregate_scores", {})
    if set(current_scores) != set(baseline_scores):
        raise ValueError("Baseline metric names do not match this run. Use the same metric options.")

    failed = False
    print(f"\nBaseline comparison (maximum allowed drop: {max_drop:.3f})")
    for name, current_value in sorted(current_scores.items()):
        baseline_value = float(baseline_scores[name]["mean"])
        current_mean = float(current_value["mean"])
        delta = current_mean - baseline_value
        print(f"  {name}: {baseline_value:.3f} -> {current_mean:.3f} ({delta:+.3f})")
        if delta < -max_drop:
            failed = True
            print(f"    REGRESSION: score dropped by more than {max_drop:.3f}")
    return failed


def write_json(path: Path, report: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def load_progress(
    path: Path,
    selected_cases: list[dict[str, Any]],
    split: str,
    dataset_version: str,
    model_name: str,
    include_retrieval_metrics: bool,
) -> list[dict[str, Any]]:
    if not path.exists():
        print("No saved progress found; starting from the first case.")
        return []

    progress = json.loads(path.read_text(encoding="utf-8"))
    expected_ids = [case["id"] for case in selected_cases]
    completed = progress.get("cases", [])
    completed_ids = [case.get("id") for case in completed]
    if (
        progress.get("split") != split
        or progress.get("dataset_version") != dataset_version
        or progress.get("model") != model_name
        or progress.get("include_retrieval_metrics") != include_retrieval_metrics
        or progress.get("case_ids") != expected_ids
        or completed_ids != expected_ids[: len(completed_ids)]
    ):
        raise ValueError("Saved progress does not match this dataset/model/options. Remove it to start fresh.")
    print(f"Resuming after {len(completed)} completed case(s).")
    return completed


def run() -> int:
    args = parse_args()
    if not 0 <= args.max_drop <= 1:
        raise ValueError("--max-drop must be between 0 and 1.")
    if args.case_delay_seconds < 0:
        raise ValueError("--case-delay-seconds cannot be negative.")
    if args.baseline:
        baseline_path = args.baseline.resolve()
        output_path = args.output.resolve() if args.output else None
        save_baseline_path = args.save_baseline.resolve() if args.save_baseline else None
        if baseline_path in {output_path, save_baseline_path}:
            raise ValueError("The baseline input path must differ from the report and saved-baseline paths.")

    dataset = load_dataset(DEFAULT_DATASET)
    selected_cases = (
        [case for case in dataset["cases"] if case["split"] == "smoke"]
        if args.split == "smoke"
        else dataset["cases"]
    )
    settings = get_settings()
    tracing_enabled = configure_langsmith(settings)
    if not settings.gemini_api_key:
        raise RuntimeError("Set GEMINI_API_KEY in backend/.env before running an evaluation.")

    (
        judge,
        test_case_type,
        answer_relevancy_metric,
        faithfulness_metric,
        contextual_relevancy_metric,
        retrieval_metric_types,
    ) = load_deepeval_types(settings.gemini_api_key, settings.gemini_model)
    core_metric_types = (
        answer_relevancy_metric,
        faithfulness_metric,
        contextual_relevancy_metric,
    )

    fixture_path = DATA_DIR / dataset["transcript"]
    transcript = fixture_path.read_text(encoding="utf-8")
    segments, has_timestamps = parse_transcript(transcript, transcript_format="srt")

    print(f"Split: {args.split} ({len(selected_cases)} cases)")
    print(f"Generator and judge model: {settings.gemini_model}")
    print(f"Retriever mode: {settings.retrieval_mode}")
    print(f"LangSmith tracing: {'enabled' if tracing_enabled else 'disabled'}")
    print("DeepEval metric execution: sequential")
    print(f"Delay between cases: {args.case_delay_seconds:g}s")

    progress_path = EVAL_DIR / "results" / f"progress-{args.split}.json"
    case_results = (
        load_progress(
            progress_path,
            selected_cases,
            args.split,
            str(dataset["dataset_version"]),
            settings.gemini_model,
            args.include_retrieval_metrics,
        )
        if args.resume
        else []
    )
    with tempfile.TemporaryDirectory(prefix="youtube-rag-eval-") as temporary_dir:
        eval_settings = settings.model_copy(
            update={
                "index_dir": Path(temporary_dir) / "indexes",
                "chunk_size": int(dataset["chunk_size"]),
                "chunk_overlap": int(dataset["chunk_overlap"]),
            }
        )
        storage = IndexStorage(eval_settings.index_dir)
        pipeline = RAGPipeline(settings=eval_settings, storage=storage)
        video_id = "rooftop-garden-eval"
        pipeline.build_index(
            video_id,
            segments,
            "Rooftop Garden Demonstration (evaluation fixture)",
            source_type="evaluation_fixture",
            has_timestamps=has_timestamps,
        )
        answerer = GeminiAnswerer(settings)

        for index, case in enumerate(selected_cases, start=1):
            if index <= len(case_results):
                continue
            if case_results and args.case_delay_seconds:
                print(f"Waiting {args.case_delay_seconds:g}s for Gemini's request window to cool down...", flush=True)
                time.sleep(args.case_delay_seconds)
            print(f"[{index}/{len(selected_cases)}] {case['id']}: generating answer", flush=True)
            retrieved = pipeline.retrieve(video_id, case["question"], int(dataset["top_k"]))
            retrieval_context = [item.chunk.text for item in retrieved]
            answer = retry_transient_call(
                lambda: answerer.answer(case["question"], retrieved),
                "answer generation",
            )
            if not answer:
                raise RuntimeError(f"The app returned an empty answer for {case['id']}.")

            deep_eval_case = test_case_type(
                input=case["question"],
                actual_output=answer,
                expected_output=case["expected_output"],
                retrieval_context=retrieval_context,
            )
            metric_results = score_metrics(
                deep_eval_case,
                judge,
                core_metric_types,
                retrieval_metric_types,
                bool(case["should_abstain"]),
                args.include_retrieval_metrics,
            )
            abstained = has_abstained(answer)
            case_result = {
                "id": case["id"],
                "question": case["question"],
                "should_abstain": case["should_abstain"],
                "answer": answer,
                "retrieved_chunk_ids": [item.chunk.chunk_id for item in retrieved],
                "metrics": metric_results,
                "abstention_check": {
                    "detected_abstention": abstained,
                    "passed": abstained == bool(case["should_abstain"]),
                    "type": "deterministic phrase check; scope/abstention only",
                },
            }
            case_results.append(case_result)
            write_json(
                progress_path,
                {
                    "schema_version": 1,
                    "split": args.split,
                    "dataset_version": dataset["dataset_version"],
                    "model": settings.gemini_model,
                    "include_retrieval_metrics": args.include_retrieval_metrics,
                    "case_ids": [item["id"] for item in selected_cases],
                    "cases": case_results,
                },
            )
            score_text = ", ".join(
                f"{name}={result['score']:.2f}" for name, result in metric_results.items()
            )
            if case["should_abstain"]:
                score_text += f", abstention={'pass' if abstained else 'fail'}"
            print(f"    {score_text}")

    aggregate_scores = average_scores(case_results)
    report = {
        "schema_version": 1,
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "split": args.split,
        "dataset_version": dataset["dataset_version"],
        "model": settings.gemini_model,
        "retriever": {
            "mode": settings.retrieval_mode,
            "embedding_model": settings.embedding_model,
            "chunk_size": int(dataset["chunk_size"]),
            "chunk_overlap": int(dataset["chunk_overlap"]),
            "top_k": int(dataset["top_k"]),
        },
        "metrics": [
            "answer_relevancy",
            "faithfulness",
            "contextual_relevancy",
            *(
                ["contextual_precision", "contextual_recall"]
                if args.include_retrieval_metrics
                else []
            ),
            "abstention_accuracy",
        ],
        "aggregate_scores": aggregate_scores,
        "case_ids": [case["id"] for case in selected_cases],
        "cases": case_results,
    }

    output_path = args.output or EVAL_DIR / "results" / f"latest-{args.split}.json"
    write_json(output_path, report)
    print("\nAggregate means:")
    for name, result in sorted(aggregate_scores.items()):
        print(f"  {name}: {result['mean']:.3f} (n={result['count']})")
    print(f"Report saved to: {output_path}")

    if args.save_baseline:
        write_json(args.save_baseline, report)
        print(f"Baseline saved to: {args.save_baseline}")

    if args.baseline:
        regression = compare_with_baseline(report, args.baseline, args.max_drop)
        progress_path.unlink(missing_ok=True)
        return 1 if regression else 0
    progress_path.unlink(missing_ok=True)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(run())
    except (ValueError, RuntimeError, OSError, json.JSONDecodeError) as exc:
        print(f"Evaluation stopped: {exc}", file=sys.stderr)
        raise SystemExit(2) from exc
    except Exception as exc:
        print(f"Evaluation failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        raise SystemExit(2) from exc
