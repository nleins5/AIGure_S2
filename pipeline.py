"""
ViFinQA Pipeline Orchestrator
──────────────────────────────────────────────────────────────
End-to-end pipeline that:
  1. Parses questions
  2. Retrieves relevant financial reports + tables
  3. Extracts values and computes answers
  4. Formats submissions
"""

import json
import os
import time
import re
from typing import List, Dict, Optional, Any
from dataclasses import dataclass, asdict
from collections import defaultdict

from config import (
    QUESTIONS_PATH, OUTPUT_DIR, SUBMISSION_PATH, EVAL_DIR, UNIT_MAP
)
from question_parser import QuestionParser, ParsedQuestion
from report_retriever import ReportRetriever, RetrievalResult
from table_extractor import TableExtractor, ExtractedTable
from financial_calculator import FinancialCalculator, CalculationResult


@dataclass
class PipelineResult:
    """Result for a single question through the full pipeline."""
    question_id: int
    question: str
    parsed: Optional[Dict] = None
    answer: Optional[float] = None
    formatted_answer: Optional[str] = None
    pandas_code: str = ""
    retrieval_success: bool = False
    calculation_success: bool = False
    error: str = ""
    timing_ms: float = 0.0


class ViFinQAPipeline:
    """Main pipeline orchestrator."""

    def __init__(self, verbose: bool = False):
        self.parser = QuestionParser()
        self.retriever = ReportRetriever()
        self.calculator = FinancialCalculator()
        self.verbose = verbose

        # Ensure output dirs exist
        os.makedirs(OUTPUT_DIR, exist_ok=True)
        os.makedirs(EVAL_DIR, exist_ok=True)

    def run_single(self, qid: int, question: str) -> PipelineResult:
        """Process a single question through the full pipeline."""
        start = time.time()
        result = PipelineResult(question_id=qid, question=question)

        # ── Step 1: Parse the question ──
        parsed = self.parser.parse(qid, question)
        result.parsed = parsed.to_dict()

        if self.verbose:
            print(f"  [Parse] tickers={parsed.tickers}, years={parsed.years}, "
                  f"type={parsed.report_type}, unit={parsed.target_unit}, "
                  f"complexity={parsed.complexity}")

        # ── Step 2: Retrieve relevant tables ──
        retrievals = self.retriever.retrieve_for_question(parsed)
        result.retrieval_success = any(r.success for r in retrievals)

        if not result.retrieval_success:
            result.error = "No relevant tables found"
            result.timing_ms = (time.time() - start) * 1000
            return result

        # ── Step 3: Calculate the answer ──
        try:
            answer = self._compute_answer(parsed, retrievals)
            if answer is not None:
                result.answer = answer
                result.formatted_answer = self._format_answer(answer, parsed)
                result.calculation_success = True
            else:
                result.error = "Could not compute answer from available data"
        except Exception as e:
            result.error = f"Calculation error: {str(e)}"

        result.timing_ms = (time.time() - start) * 1000
        return result

    def _compute_answer(
        self, parsed: ParsedQuestion, retrievals: List[RetrievalResult]
    ) -> Optional[float]:
        """Compute the answer based on question complexity."""
        q_lower = parsed.question.lower()

        if parsed.complexity == "simple":
            return self._compute_simple(parsed, retrievals)
        elif parsed.complexity == "comparative":
            return self._compute_comparative(parsed, retrievals)
        elif parsed.complexity in ("multi_company", "multi_company_aggregate"):
            return self._compute_multi_company(parsed, retrievals)
        elif parsed.complexity == "time_series":
            return self._compute_time_series(parsed, retrievals)
        elif parsed.complexity == "conditional":
            return self._compute_conditional(parsed, retrievals)
        else:
            # Try simple extraction as fallback
            return self._compute_simple(parsed, retrievals)

    def _compute_simple(
        self, parsed: ParsedQuestion, retrievals: List[RetrievalResult]
    ) -> Optional[float]:
        """Handle simple single-value lookups."""
        # Identify the financial item being asked about
        item_name = self._extract_financial_item(parsed.question)
        if not item_name:
            return None

        for retrieval in retrievals:
            if not retrieval.success:
                continue

            year = retrieval.year
            tables = retrieval.relevant_tables

            value = self.calculator.extract_item_from_tables(
                tables, item_name, year
            )

            if value is not None:
                # Convert to target unit
                if parsed.unit_type == "absolute":
                    return self.calculator.convert_to_unit(
                        value, parsed.target_unit, parsed.unit_type
                    )
                return value

        return None

    def _compute_comparative(
        self, parsed: ParsedQuestion, retrievals: List[RetrievalResult]
    ) -> Optional[float]:
        """Handle two-year comparison questions."""
        item_name = self._extract_financial_item(parsed.question)
        if not item_name:
            return None

        q_lower = parsed.question.lower()
        values = {}

        for retrieval in retrievals:
            if not retrieval.success:
                continue
            value = self.calculator.extract_item_from_tables(
                retrieval.relevant_tables, item_name, retrieval.year
            )
            if value is not None:
                values[retrieval.year] = value

        if len(values) < 2:
            return None

        years = sorted(values.keys())

        # Determine what type of comparison
        if "tăng trưởng" in q_lower or "growth" in q_lower:
            # Growth rate
            old_val = values[years[0]]
            new_val = values[years[-1]]
            if old_val == 0:
                return None
            growth = (new_val - old_val) / abs(old_val) * 100
            return growth

        elif "chênh lệch" in q_lower or "thay đổi" in q_lower:
            # Absolute change
            old_val = values[years[0]]
            new_val = values[years[-1]]
            change = new_val - old_val
            if parsed.unit_type == "absolute":
                return self.calculator.convert_to_unit(
                    change, parsed.target_unit, parsed.unit_type
                )
            return change

        return None

    def _compute_multi_company(
        self, parsed: ParsedQuestion, retrievals: List[RetrievalResult]
    ) -> Optional[float]:
        """Handle multi-company analysis questions."""
        # This is where LLM-generated pandas code would be most valuable
        # For now, implement deterministic logic for common patterns
        q_lower = parsed.question.lower()
        item_name = self._extract_financial_item(parsed.question)

        # Group retrievals by ticker
        ticker_data = defaultdict(dict)
        for retrieval in retrievals:
            if not retrieval.success:
                continue
            if item_name:
                value = self.calculator.extract_item_from_tables(
                    retrieval.relevant_tables, item_name, retrieval.year
                )
                if value is not None:
                    if retrieval.year not in ticker_data[retrieval.ticker]:
                        ticker_data[retrieval.ticker][retrieval.year] = {}
                    ticker_data[retrieval.ticker][retrieval.year][item_name] = value

        if not ticker_data:
            return None

        # Count questions: "có bao nhiêu doanh nghiệp"
        if parsed.unit_type == "count" or "bao nhiêu doanh nghiệp" in q_lower or "bao nhiêu công ty" in q_lower:
            # Need to evaluate conditions for each company
            # This requires more complex logic
            return float(len(ticker_data))

        return None

    def _compute_time_series(
        self, parsed: ParsedQuestion, retrievals: List[RetrievalResult]
    ) -> Optional[float]:
        """Handle time-series analysis questions."""
        q_lower = parsed.question.lower()
        item_name = self._extract_financial_item(parsed.question)
        if not item_name:
            return None

        values = {}
        for retrieval in retrievals:
            if not retrieval.success:
                continue
            value = self.calculator.extract_item_from_tables(
                retrieval.relevant_tables, item_name, retrieval.year
            )
            if value is not None:
                values[retrieval.year] = value

        if not values:
            return None

        # CAGR calculation
        if "cagr" in q_lower:
            years = sorted(values.keys())
            if len(years) >= 2:
                start_val = values[years[0]]
                end_val = values[years[-1]]
                n = years[-1] - years[0]
                if start_val > 0 and n > 0:
                    cagr = ((end_val / start_val) ** (1 / n) - 1) * 100
                    return cagr

        # Find year with highest/lowest value
        if "cao nhất" in q_lower or "lớn nhất" in q_lower:
            max_year = max(values, key=values.get)
            return values[max_year]
        if "thấp nhất" in q_lower or "nhỏ nhất" in q_lower:
            min_year = min(values, key=values.get)
            return values[min_year]

        return None

    def _compute_conditional(
        self, parsed: ParsedQuestion, retrievals: List[RetrievalResult]
    ) -> Optional[float]:
        """Handle conditional/filtered questions."""
        # Complex conditional logic - placeholder for LLM integration
        return None

    def _extract_financial_item(self, question: str) -> Optional[str]:
        """Extract the primary financial item being queried from a question."""
        q_lower = question.lower()

        # Search for known items from longest to shortest
        for item in sorted(
            self.calculator.ITEM_PATTERNS.keys(), key=len, reverse=True
        ):
            if item in q_lower:
                return item

        # Additional pattern matching for items not in the dict
        item_patterns = [
            (r"(lãi\s+tiền\s+gửi(?:\s+và\s+cho\s+vay)?)", "lãi tiền gửi"),
            (r"(doanh\s+thu\s+thuần)", "doanh thu thuần"),
            (r"(lợi\s+nhuận\s+sau\s+thuế)", "lợi nhuận sau thuế"),
            (r"(lợi\s+nhuận\s+trước\s+thuế)", "lợi nhuận trước thuế"),
            (r"(lợi\s+nhuận\s+gộp)", "lợi nhuận gộp"),
            (r"(tổng\s+tài\s+sản)", "tổng tài sản"),
            (r"(vốn\s+chủ\s+sở\s+hữu)", "vốn chủ sở hữu"),
            (r"(chi\s+phí\s+dự\s+phòng)", "chi phí dự phòng"),
            (r"(cho\s+vay\s+khách\s+hàng)", "cho vay khách hàng"),
            (r"(hàng\s+tồn\s+kho)", "hàng tồn kho"),
            (r"(nợ\s+ngắn\s+hạn)", "nợ ngắn hạn"),
            (r"(nợ\s+dài\s+hạn)", "nợ dài hạn"),
            (r"(tài\s+sản\s+ngắn\s+hạn)", "tài sản ngắn hạn"),
        ]

        for pattern, name in item_patterns:
            if re.search(pattern, q_lower):
                return name

        # Fallback: Extract the key financial phrase from the question
        # Typically: "[Item] của [company] năm [year] là bao nhiêu..."
        # or: "[Item] năm [year] của [company] là bao nhiêu..."
        extract_patterns = [
            # "Số dư X của ..."
            r"(?:số\s+dư\s+)([\w\s]+?)(?:\s+của\s+|\s+cuối\s+|\s+đầu\s+)",
            # "X của company mẹ ..." 
            r"^([\w\s,]+?)(?:\s+của\s+)",
            # "X năm YYYY ..."
            r"^([\w\s,]+?)(?:\s+năm\s+\d{4})",
            # "X trong năm YYYY ..."
            r"^([\w\s,]+?)(?:\s+trong\s+năm\s+\d{4})",
        ]

        for pattern in extract_patterns:
            m = re.search(pattern, q_lower)
            if m:
                candidate = m.group(1).strip()
                # Clean up: remove leading articles
                candidate = re.sub(r"^(tổng|số dư|giá trị)\s+", "", candidate, count=0)
                if len(candidate) > 3 and len(candidate) < 60:
                    return candidate

        return None

    def _format_answer(self, value: float, parsed: ParsedQuestion) -> str:
        """Format the answer to the appropriate precision."""
        if parsed.unit_type in ("percent", "pct_point"):
            return f"{value:.2f}"
        elif parsed.unit_type == "ratio":
            return f"{value:.2f}"
        elif parsed.unit_type == "count":
            return f"{int(value)}"
        elif parsed.unit_type == "year":
            return f"{int(value)}"
        else:
            # Check if the value is a whole number
            if value == int(value):
                return f"{int(value)}"
            return f"{value:.2f}"

    def run_all(self) -> List[PipelineResult]:
        """Process all questions and return results."""
        parsed_questions = self.parser.parse_all()
        results = []

        for i, pq in enumerate(parsed_questions):
            if self.verbose:
                print(f"\n[{i + 1}/{len(parsed_questions)}] Q{pq.id}: {pq.question[:80]}...")

            result = self.run_single(pq.id, pq.question)
            results.append(result)

            if self.verbose:
                status = "✓" if result.calculation_success else "✗"
                ans = result.formatted_answer or "N/A"
                print(f"  [{status}] Answer: {ans} | {result.timing_ms:.0f}ms")
                if result.error:
                    print(f"  ⚠ {result.error}")

        return results

    def generate_submission(self, results: List[PipelineResult]) -> Dict:
        """Generate the competition submission JSON."""
        submission = {}
        for r in results:
            answer = r.formatted_answer if r.formatted_answer else "0"
            submission[str(r.question_id)] = answer

        # Save submission
        with open(SUBMISSION_PATH, "w", encoding="utf-8") as f:
            json.dump(submission, f, ensure_ascii=False, indent=2)

        return submission

    def generate_report(self, results: List[PipelineResult]) -> str:
        """Generate a human-readable evaluation report."""
        total = len(results)
        retrieved = sum(1 for r in results if r.retrieval_success)
        calculated = sum(1 for r in results if r.calculation_success)
        avg_time = sum(r.timing_ms for r in results) / max(total, 1)

        # Breakdown by complexity
        from collections import Counter
        complexity_stats = Counter()
        complexity_success = Counter()
        for r in results:
            if r.parsed:
                cx = r.parsed.get("complexity", "unknown")
                complexity_stats[cx] += 1
                if r.calculation_success:
                    complexity_success[cx] += 1

        report = f"""
╔══════════════════════════════════════════════════╗
║           ViFinQA Pipeline Report                ║
╚══════════════════════════════════════════════════╝

Total Questions:     {total}
Retrieval Success:   {retrieved}/{total} ({retrieved / total * 100:.1f}%)
Calculation Success: {calculated}/{total} ({calculated / total * 100:.1f}%)
Avg Time/Question:   {avg_time:.0f}ms

── Breakdown by Complexity ──
"""
        for cx in sorted(complexity_stats.keys()):
            ct = complexity_stats[cx]
            cs = complexity_success[cx]
            pct = cs / ct * 100 if ct > 0 else 0
            report += f"  {cx:25s}: {cs:>4}/{ct:>4} ({pct:5.1f}%)\n"

        # Show failed questions
        failed = [r for r in results if not r.calculation_success]
        if failed:
            report += f"\n── Failed Questions ({len(failed)}) ──\n"
            for r in failed[:20]:
                report += f"  [Q{r.question_id}] {r.error[:60]}\n"
                report += f"     {r.question[:80]}...\n"

        # Save report
        report_path = os.path.join(EVAL_DIR, "pipeline_report.txt")
        with open(report_path, "w", encoding="utf-8") as f:
            f.write(report)

        return report


# ── CLI Entry Point ──
if __name__ == "__main__":
    import sys

    verbose = "--verbose" in sys.argv or "-v" in sys.argv
    test_mode = "--test" in sys.argv

    pipeline = ViFinQAPipeline(verbose=verbose)

    if test_mode:
        # Run on first 20 questions for quick testing
        parser = QuestionParser()
        all_qs = parser.parse_all()

        results = []
        for pq in all_qs[:20]:
            result = pipeline.run_single(pq.id, pq.question)
            results.append(result)

        report = pipeline.generate_report(results)
        print(report)
    else:
        # Full run
        results = pipeline.run_all()
        submission = pipeline.generate_submission(results)
        report = pipeline.generate_report(results)
        print(report)
        print(f"\n✓ Submission saved to: {SUBMISSION_PATH}")
        print(f"✓ Report saved to: {os.path.join(EVAL_DIR, 'pipeline_report.txt')}")
