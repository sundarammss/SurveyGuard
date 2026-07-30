#!/usr/bin/env python3
"""
scripts/evaluate_fraud_detection.py

CLI script to run the synthetic fraud injection evaluation harness for SurveyGuard.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone

# Ensure project root / backend is in sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.database import SessionLocal
from app.services.fraud_detection.evaluation.harness import run_evaluation


def main():
    parser = argparse.ArgumentParser(description="SurveyGuard Fraud Detection Evaluation Harness CLI")
    parser.add_argument("--survey-id", type=int, default=1, help="Survey ID to evaluate (default: 1)")
    parser.add_argument("--injection-rate", type=float, default=0.1, help="Fraction of responses to corrupt (default: 0.1)")
    parser.add_argument("--seed", type=int, default=42, help="Random seed for reproducibility (default: 42)")
    parser.add_argument("--contamination", type=float, default=0.1, help="IsolationForest contamination parameter (default: 0.1)")
    args = parser.parse_args()

    print("=" * 70)
    print(" SURVEYGUARD FRAUD DETECTION EVALUATION HARNESS")
    print("=" * 70)
    print(f" Survey ID       : {args.survey_id}")
    print(f" Injection Rate  : {args.injection_rate * 100:.1f}%")
    print(f" Random Seed     : {args.seed}")
    print(f" Contamination   : {args.contamination}")
    print("-" * 70)

    # Initialize DB session
    session = None
    try:
        session = SessionLocal()
        print(" Connected to database session.")
    except Exception as exc:
        print(f" [!] Database connection unavailable ({exc}). Using synthetic population.")

    report = run_evaluation(
        survey_id=args.survey_id,
        injection_rate=args.injection_rate,
        session=session,
        seed=args.seed,
        contamination=args.contamination,
    )

    if session:
        session.close()

    print("\n" + "=" * 70)
    print(" EVALUATION RESULTS SUMMARY")
    print("=" * 70)
    print(f" Total Responses Evaluated : {report.n_responses}")
    print(f" Clean Responses          : {report.n_clean}")
    print(f" Injected Fraud Responses : {report.n_injected}")
    print("-" * 70)
    print(f" Overall Precision        : {report.precision:.4f} ({report.precision * 100:.1f}%)")
    print(f" Overall Recall           : {report.recall:.4f} ({report.recall * 100:.1f}%)")
    print(f" Overall F1 Score         : {report.f1_score:.4f}")
    print("-" * 70)

    print("\n Precision @ K:")
    for k_metric, val in report.precision_at_k.items():
        print(f"   {k_metric:<8} : {val:.4f} ({val * 100:.1f}%)")

    print("\n Per-Fraud-Type Recall Breakdown:")
    print(f"   {'Fraud Type':<20} | {'Injected Count':<14} | {'Recall':<8}")
    print("   " + "-" * 48)
    for ftype, rec in report.recall_by_fraud_type.items():
        count = report.injected_counts_by_type.get(ftype, 0)
        print(f"   {ftype:<20} | {count:<14} | {rec:.4f} ({rec * 100:.1f}%)")

    # Save JSON report
    reports_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "evaluation_reports"))
    os.makedirs(reports_dir, exist_ok=True)

    timestamp_str = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    out_filename = f"eval_{args.survey_id}_{timestamp_str}.json"
    out_path = os.path.join(reports_dir, out_filename)

    with open(out_path, "w") as f:
        json.dump(report.to_dict(), f, indent=2)

    print("\n" + "=" * 70)
    print(f" Saved full JSON report to: {out_path}")
    print("=" * 70)


if __name__ == "__main__":
    main()
