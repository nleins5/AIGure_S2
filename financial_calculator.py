"""
ViFinQA Financial Calculator
──────────────────────────────────────────────────────────────
Deterministic execution framework for financial calculations.
Generates and executes Pandas code to answer financial queries.
"""

import re
import pandas as pd
from io import StringIO
from typing import List, Dict, Optional, Any, Tuple
from dataclasses import dataclass
from table_extractor import TableExtractor, ExtractedTable
from config import UNIT_MAP


@dataclass
class CalculationResult:
    """Result of a financial calculation."""
    question_id: int
    answer: Optional[float] = None
    raw_value: Optional[float] = None
    unit: str = ""
    pandas_code: str = ""
    success: bool = False
    error: str = ""
    debug_info: Dict[str, Any] = None

    def __post_init__(self):
        if self.debug_info is None:
            self.debug_info = {}


class FinancialCalculator:
    """Executes financial calculations from extracted table data."""

    def __init__(self):
        self.extractor = TableExtractor()

        # Row label patterns for common financial items
        self.ITEM_PATTERNS = {
            # Balance Sheet
            "tổng tài sản": [
                r"tổng\s*(cộng\s+)?tài\s+sản",
                r"total\s+assets",
            ],
            "tài sản ngắn hạn": [
                r"tài\s+sản\s+ngắn\s+hạn.*\b100\b",
                r"tài\s+sản\s+ngắn\s+hạn",
            ],
            "tài sản dài hạn": [
                r"tài\s+sản\s+dài\s+hạn",
            ],
            "nợ ngắn hạn": [
                r"nợ\s+ngắn\s+hạn",
            ],
            "nợ dài hạn": [
                r"nợ\s+dài\s+hạn",
            ],
            "tổng nợ phải trả": [
                r"nợ\s+phải\s+trả",
            ],
            "vốn chủ sở hữu": [
                r"vốn\s+chủ\s+sở\s+hữu",
            ],
            "hàng tồn kho": [
                r"hàng\s+tồn\s+kho",
            ],
            "tiền và các khoản tương đương tiền": [
                r"tiền\s+và\s+các\s+khoản\s+tương\s+đương\s+tiền",
            ],
            "cho vay khách hàng": [
                r"cho\s+vay\s+khách\s+hàng",
            ],
            "phải thu ngắn hạn": [
                r"phải\s+thu\s+ngắn\s+hạn",
            ],

            # Income Statement
            "doanh thu thuần": [
                r"doanh\s+thu\s+thuần",
                r"doanh\s+thu\s+thuần\s+về\s+bán\s+hàng",
            ],
            "doanh thu bán hàng": [
                r"doanh\s+thu\s+bán\s+hàng\s+và\s+cung\s+cấp\s+dịch\s+vụ",
                r"doanh\s+thu\s+bán\s+hàng",
            ],
            "giá vốn hàng bán": [
                r"giá\s+vốn\s+hàng\s+bán",
            ],
            "lợi nhuận gộp": [
                r"lợi\s+nhuận\s+gộp",
            ],
            "chi phí bán hàng": [
                r"chi\s+phí\s+bán\s+hàng",
            ],
            "chi phí quản lý doanh nghiệp": [
                r"chi\s+phí\s+quản\s+lý\s+doanh\s+nghiệp",
            ],
            "chi phí tài chính": [
                r"chi\s+phí\s+tài\s+chính",
            ],
            "lợi nhuận thuần từ hoạt động kinh doanh": [
                r"lợi\s+nhuận\s+thuần\s+từ\s+hoạt\s+động\s+kinh\s+doanh",
            ],
            "lợi nhuận trước thuế": [
                r"lợi\s+nhuận\s+(kế\s+toán\s+)?trước\s+thuế",
            ],
            "lợi nhuận sau thuế": [
                r"lợi\s+nhuận\s+sau\s+thuế",
            ],
            "thu nhập lãi thuần": [
                r"thu\s+nhập\s+lãi\s+thuần",
            ],
            "chi phí dự phòng": [
                r"chi\s+phí\s+dự\s+phòng",
            ],
            "chi phí lãi vay": [
                r"chi\s+phí\s+lãi\s+vay",
                r"trong\s+đó:\s+chi\s+phí\s+lãi\s+vay",
            ],
            "thu nhập khác": [
                r"thu\s+nhập\s+khác",
            ],
            "chi phí khác": [
                r"chi\s+phí\s+khác",
            ],

            # Cash Flow
            "lưu chuyển tiền thuần từ hoạt động kinh doanh": [
                r"lưu\s+chuyển\s+tiền\s+thuần\s+từ\s+.*hoạt\s+động\s*(?:kinh\s+doanh|kinhdoanh)",
                r"lưu\s+chuyển\s+tiền\s+thuần\s+từ\s+các\s+hoạt\s+động\s*kinh\s+doanh",
            ],
            "lưu chuyển tiền thuần từ hoạt động đầu tư": [
                r"lưu\s+chuyển\s+tiền\s+thuần\s+từ\s+.*hoạt\s+động\s*đầu\s+tư",
            ],
            "lưu chuyển tiền thuần từ hoạt động tài chính": [
                r"lưu\s+chuyển\s+tiền\s+thuần\s+từ\s+.*hoạt\s+động\s*tài\s+chính",
            ],
            "lãi tiền gửi": [
                r"lãi\s+tiền\s+gửi",
                r"tiền\s+thu\s+lãi\s+tiền\s+gửi",
            ],
        }

    def find_value_in_table(
        self,
        table: ExtractedTable,
        item_name: str,
        year_col_hint: Optional[str] = None,
    ) -> Optional[float]:
        """Find a specific financial item's value in a table.
        
        Args:
            table: The extracted table to search
            item_name: The financial item to look for (e.g., "lãi tiền gửi")
            year_col_hint: Hint for which column contains the target year's data
        
        Returns:
            The numeric value, or None if not found
        """
        if table.dataframe is None or table.dataframe.empty:
            return None

        df = table.dataframe
        item_lower = item_name.lower()

        # Get patterns for this item
        patterns = self.ITEM_PATTERNS.get(item_lower, [])
        if not patterns:
            # Generate a basic pattern from the item name
            patterns = [re.escape(item_lower)]

        # Search across ALL columns for the label (not just column 0)
        # Financial tables may have labels in col 0, col 1, or elsewhere
        matched_row = None
        label_col_idx = None

        for col_idx in range(min(3, len(df.columns))):  # Check first 3 columns
            col = df.columns[col_idx]
            col_series = df[col].astype(str).str.lower()

            for pattern in patterns:
                for idx, label in col_series.items():
                    if re.search(pattern, label, re.IGNORECASE):
                        matched_row = idx
                        label_col_idx = col_idx
                        break
                if matched_row is not None:
                    break
            if matched_row is not None:
                break

        if matched_row is None:
            # Fuzzy fallback: try substring match across columns
            for col_idx in range(min(3, len(df.columns))):
                col = df.columns[col_idx]
                col_series = df[col].astype(str).str.lower()
                for idx, label in col_series.items():
                    if item_lower in label:
                        matched_row = idx
                        label_col_idx = col_idx
                        break
                if matched_row is not None:
                    break

        if matched_row is None:
            return None

        # Determine the value column
        value_col = self._find_value_column(df, year_col_hint)
        if value_col is None:
            return None

        raw_value = str(df.at[matched_row, value_col])
        return self.extractor.parse_numeric(raw_value)

    def _find_value_column(
        self, df: pd.DataFrame, year_hint: Optional[str] = None
    ) -> Optional[Any]:
        """Find the column containing the target year's financial values."""
        if len(df.columns) <= 1:
            return None

        # If year hint is provided, look for it in column headers
        if year_hint:
            for col in df.columns:
                col_str = str(col).lower()
                if year_hint in col_str:
                    return col
            # Also check first TWO rows for year headers
            for row_idx in range(min(2, len(df))):
                for col in df.columns:
                    cell_val = str(df.iloc[row_idx][col]).lower()
                    if year_hint in cell_val:
                        return col

        # Heuristic: for financial tables with pattern [label, code, note, current_year, prev_year]
        # the current year data is in the second-to-last column
        # Try to find the first column from the right that has numeric-looking data
        numeric_cols = []
        for col_idx in range(len(df.columns) - 1, 0, -1):
            col = df.columns[col_idx]
            # Check if column has numeric-looking data (skip first 2 rows which might be headers)
            start_row = min(2, len(df))
            sample = df[col].iloc[start_row:].dropna().astype(str)
            if len(sample) == 0:
                continue
            numeric_count = sum(
                1 for v in sample
                if re.match(r"^[\d.,()\\-]+$", v.strip()) and len(v.strip()) > 0
            )
            if numeric_count > len(sample) * 0.3:
                numeric_cols.append(col)

        # Return the second numeric column from the right (current year)
        # or the first if there's only one
        if len(numeric_cols) >= 2:
            return numeric_cols[-1]  # second-to-last (current year)
        elif numeric_cols:
            return numeric_cols[0]

        # Fallback: return the second-to-last column
        if len(df.columns) >= 3:
            return df.columns[-2]
        return df.columns[-1] if len(df.columns) > 1 else None

    def extract_item_from_tables(
        self,
        tables: List[ExtractedTable],
        item_name: str,
        year: Optional[int] = None,
    ) -> Optional[float]:
        """Extract a financial item's value from a list of tables.
        
        Searches through all tables to find the item.
        """
        year_hint = str(year) if year else None

        for table in tables:
            value = self.find_value_in_table(table, item_name, year_hint)
            if value is not None:
                return value

        return None

    def convert_to_unit(
        self, value: float, target_unit: str, unit_type: str
    ) -> float:
        """Convert a raw value to the target unit.
        
        Raw values from reports are typically in VND (đồng).
        Target unit might be "triệu đồng", "tỷ đồng", etc.
        """
        if unit_type == "absolute":
            divisor = UNIT_MAP.get(target_unit, 1)
            if isinstance(divisor, int) and divisor > 0:
                return value / divisor
        return value

    def compute_ratio(
        self,
        numerator: float,
        denominator: float,
        as_percent: bool = False,
    ) -> Optional[float]:
        """Compute a financial ratio safely."""
        if denominator == 0:
            return None
        result = numerator / denominator
        if as_percent:
            result *= 100
        return result


# ── CLI Entry Point ──
if __name__ == "__main__":
    from question_parser import QuestionParser
    from report_retriever import ReportRetriever

    parser = QuestionParser()
    retriever = ReportRetriever()
    calculator = FinancialCalculator()

    # Test: Q1 - "Lãi tiền gửi năm 2018 của công ty mẹ CTCP Hàng không Vietjet (VJC)"
    pq = parser.parse(1, "Lãi tiền gửi năm 2018 của công ty mẹ CTCP Hàng không Vietjet (VJC) là bao nhiêu triệu đồng?")
    print(f"Parsed: tickers={pq.tickers}, years={pq.years}, type={pq.report_type}, unit={pq.target_unit}")

    results = retriever.retrieve_for_question(pq)
    for r in results:
        if not r.success:
            continue
        print(f"\nReport: {r.ticker}/{r.year} ({r.report_type})")
        print(f"Relevant tables: {len(r.relevant_tables)}")

        # Try to find "lãi tiền gửi" in cash flow tables
        cf_tables = [t for t in r.relevant_tables if t.category == "cash_flow"]
        print(f"Cash flow tables: {len(cf_tables)}")

        value = calculator.extract_item_from_tables(
            cf_tables, "lãi tiền gửi", 2018
        )
        if value is not None:
            converted = calculator.convert_to_unit(value, pq.target_unit, pq.unit_type)
            print(f"Raw value: {value:,.0f} VND")
            print(f"Converted: {converted:,.2f} {pq.target_unit}")
        else:
            print("Value not found in cash flow tables, searching all tables...")
            value = calculator.extract_item_from_tables(
                r.relevant_tables, "lãi tiền gửi", 2018
            )
            if value is not None:
                converted = calculator.convert_to_unit(value, pq.target_unit, pq.unit_type)
                print(f"Raw value: {value:,.0f} VND")
                print(f"Converted: {converted:,.2f} {pq.target_unit}")
            else:
                print("⚠ Value not found")
