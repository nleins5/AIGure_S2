"""
ViFinQA Report Retriever
──────────────────────────────────────────────────────────────
Maps parsed questions to the correct financial report files
and retrieves the relevant tables for each query.
"""

import os
import glob
from typing import List, Dict, Optional, Tuple
from dataclasses import dataclass, field
from question_parser import ParsedQuestion
from table_extractor import TableExtractor, ExtractedTable
from config import FS_DIR, REPORT_CONSOLIDATED, REPORT_SEPARATE


# ── Financial Metric → Table Category Mapping ──
METRIC_TO_CATEGORY = {
    # Balance Sheet Items
    "tài sản": "balance_sheet",
    "nợ phải trả": "balance_sheet",
    "vốn chủ sở hữu": "balance_sheet",
    "tiền và các khoản tương đương tiền": "balance_sheet",
    "hàng tồn kho": "balance_sheet",
    "đầu tư tài chính": "balance_sheet",
    "tài sản ngắn hạn": "balance_sheet",
    "tài sản dài hạn": "balance_sheet",
    "nợ ngắn hạn": "balance_sheet",
    "nợ dài hạn": "balance_sheet",
    "tổng tài sản": "balance_sheet",
    "tổng nợ": "balance_sheet",
    "vốn lưu động": "balance_sheet",
    "cho vay khách hàng": "balance_sheet",
    "tiền gửi khách hàng": "balance_sheet",
    "phải thu": "balance_sheet",
    "phải trả": "balance_sheet",

    # Income Statement Items
    "doanh thu": "income_statement",
    "doanh thu thuần": "income_statement",
    "lợi nhuận": "income_statement",
    "lợi nhuận gộp": "income_statement",
    "lợi nhuận thuần": "income_statement",
    "lợi nhuận trước thuế": "income_statement",
    "lợi nhuận sau thuế": "income_statement",
    "chi phí bán hàng": "income_statement",
    "chi phí quản lý": "income_statement",
    "chi phí tài chính": "income_statement",
    "chi phí lãi vay": "income_statement",
    "giá vốn": "income_statement",
    "thu nhập lãi": "income_statement",
    "chi phí lãi": "income_statement",
    "chi phí dự phòng": "income_statement",
    "biên lợi nhuận gộp": "income_statement",
    "biên lợi nhuận ròng": "income_statement",
    "thu nhập khác": "income_statement",
    "chi phí khác": "income_statement",

    # Cash Flow Items
    "lưu chuyển tiền": "cash_flow",
    "dòng tiền": "cash_flow",
    "cfo": "cash_flow",
    "tiền thuần từ hoạt động kinh doanh": "cash_flow",
    "tiền thuần từ hoạt động đầu tư": "cash_flow",
    "tiền thuần từ hoạt động tài chính": "cash_flow",
    "lãi tiền gửi": "cash_flow",
    "tiền chi mua sắm": "cash_flow",
    "tiền lãi vay đã trả": "cash_flow",
}


@dataclass
class RetrievalResult:
    """Result of retrieving relevant data for a question."""
    question_id: int
    ticker: str
    year: int
    report_type: str
    report_path: Optional[str] = None
    relevant_tables: List[ExtractedTable] = field(default_factory=list)
    success: bool = False
    error: str = ""


class ReportRetriever:
    """Retrieves relevant financial report tables for parsed questions."""

    def __init__(self):
        self.extractor = TableExtractor()
        self._available_reports: Dict[str, Dict[int, List[str]]] = {}
        self._scan_reports()

    def _scan_reports(self):
        """Scan the filesystem to build an index of available reports."""
        if not os.path.exists(FS_DIR):
            return

        for ticker_dir in os.listdir(FS_DIR):
            ticker_path = os.path.join(FS_DIR, ticker_dir)
            if not os.path.isdir(ticker_path):
                continue

            self._available_reports[ticker_dir] = {}

            for year_dir in os.listdir(ticker_path):
                year_path = os.path.join(ticker_path, year_dir)
                if not os.path.isdir(year_path):
                    continue
                try:
                    year = int(year_dir)
                except ValueError:
                    continue

                report_types = []
                for sub in os.listdir(year_path):
                    sub_path = os.path.join(year_path, sub)
                    if os.path.isdir(sub_path):
                        if "consolidated" in sub:
                            report_types.append("consolidated")
                        elif "separate" in sub:
                            report_types.append("separate")

                self._available_reports[ticker_dir][year] = report_types

    def has_report(self, ticker: str, year: int, report_type: str = "") -> bool:
        """Check if a report exists for the given parameters."""
        if ticker not in self._available_reports:
            return False
        if year not in self._available_reports[ticker]:
            return False
        if report_type:
            return report_type in self._available_reports[ticker][year]
        return len(self._available_reports[ticker][year]) > 0

    def get_available_years(self, ticker: str) -> List[int]:
        """Get all available years for a ticker."""
        if ticker not in self._available_reports:
            return []
        return sorted(self._available_reports[ticker].keys())

    def retrieve_for_question(
        self, parsed: ParsedQuestion
    ) -> List[RetrievalResult]:
        """Retrieve all relevant data for a parsed question."""
        results = []

        # For each ticker × year combination, retrieve the right tables
        for ticker in parsed.tickers:
            for year in parsed.years:
                result = self._retrieve_single(
                    parsed.id, ticker, year, parsed.report_type, parsed.question
                )
                results.append(result)

        # If no specific year, try all available years for the tickers
        if not parsed.years and parsed.tickers:
            for ticker in parsed.tickers:
                for year in self.get_available_years(ticker):
                    result = self._retrieve_single(
                        parsed.id, ticker, year, parsed.report_type, parsed.question
                    )
                    results.append(result)

        return results

    def _retrieve_single(
        self,
        qid: int,
        ticker: str,
        year: int,
        report_type: str,
        question: str,
    ) -> RetrievalResult:
        """Retrieve tables from a single report file."""
        result = RetrievalResult(
            question_id=qid,
            ticker=ticker,
            year=year,
            report_type=report_type,
        )

        # Find the report file
        path = self.extractor.get_report_path(ticker, year, report_type)
        if not path:
            # Try the other report type as fallback
            alt_type = "separate" if report_type == "consolidated" else "consolidated"
            path = self.extractor.get_report_path(ticker, year, alt_type)
            if path:
                result.report_type = alt_type

        if not path:
            result.error = f"No report found for {ticker}/{year}"
            return result

        result.report_path = path

        # Extract all tables
        all_tables = self.extractor.extract_tables(path)

        # Determine which table categories are relevant
        relevant_categories = self._identify_relevant_categories(question)

        if relevant_categories:
            # Filter to relevant categories
            result.relevant_tables = [
                t for t in all_tables if t.category in relevant_categories
            ]
        else:
            # If we can't determine category, return major financial tables
            result.relevant_tables = [
                t for t in all_tables
                if t.category in ("balance_sheet", "income_statement", "cash_flow")
            ]

        # Also search by keyword
        keyword_tables = self._keyword_search(all_tables, question)
        for kt in keyword_tables:
            if kt not in result.relevant_tables:
                result.relevant_tables.append(kt)

        result.success = bool(result.relevant_tables)
        return result

    def _identify_relevant_categories(self, question: str) -> List[str]:
        """Identify which table categories are relevant for the question."""
        q_lower = question.lower()
        categories = set()

        for metric, category in METRIC_TO_CATEGORY.items():
            if metric in q_lower:
                categories.add(category)

        # Special handling for financial ratios
        ratio_keywords = {
            "roe": ("income_statement", "balance_sheet"),
            "roa": ("income_statement", "balance_sheet"),
            "d/e": ("balance_sheet",),
            "tỷ số nợ": ("balance_sheet",),
            "hệ số thanh toán": ("balance_sheet",),
            "hệ số khả năng thanh toán": ("balance_sheet", "income_statement"),
            "tỷ số dồn tích": ("income_statement", "cash_flow"),
            "cagr": ("income_statement",),
        }
        for kw, cats in ratio_keywords.items():
            if kw in q_lower:
                categories.update(cats)

        return list(categories)

    def _keyword_search(
        self, tables: List[ExtractedTable], question: str
    ) -> List[ExtractedTable]:
        """Search tables for specific keyword matches from the question."""
        q_lower = question.lower()

        # Extract key financial terms from the question
        search_terms = []
        for term in METRIC_TO_CATEGORY.keys():
            if term in q_lower:
                search_terms.append(term)

        if not search_terms:
            return []

        results = []
        for table in tables:
            if table.dataframe is None:
                continue
            html_lower = table.raw_html.lower()
            for term in search_terms:
                if term in html_lower:
                    results.append(table)
                    break

        return results


# ── CLI Entry Point ──
if __name__ == "__main__":
    from question_parser import QuestionParser

    parser = QuestionParser()
    retriever = ReportRetriever()

    # Test with first few questions
    parsed = parser.parse_all()

    success = 0
    fail = 0
    for pq in parsed[:20]:
        results = retriever.retrieve_for_question(pq)
        has_data = any(r.success for r in results)
        status = "✓" if has_data else "✗"
        if has_data:
            success += 1
        else:
            fail += 1

        total_tables = sum(len(r.relevant_tables) for r in results)
        print(f"  {status} [{pq.id}] {pq.tickers} / {pq.years} / {pq.report_type}")
        print(f"       → {total_tables} relevant tables from {len(results)} reports")
        print(f"       Q: {pq.question[:100]}...")

    print(f"\nSuccess: {success}/{success + fail}")
