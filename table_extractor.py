"""
ViFinQA Table Extractor
──────────────────────────────────────────────────────────────
Extracts, classifies, and converts HTML tables from OCR-extracted
financial report text files into clean Pandas DataFrames.
"""

import os
import re
import glob
import pandas as pd
from io import StringIO
from bs4 import BeautifulSoup
from typing import List, Dict, Optional, Tuple
from dataclasses import dataclass, field
from config import FS_DIR


# ── Table Category Detection Keywords ──
TABLE_CATEGORIES = {
    "balance_sheet": [
        "cân đối kế toán", "bảng cân đối", "tài sản", "nguồn vốn",
    ],
    "income_statement": [
        "kết quả hoạt động kinh doanh", "kết quả kinh doanh",
        "báo cáo kết quả", "doanh thu bán hàng",
    ],
    "cash_flow": [
        "lưu chuyển tiền tệ", "lưu chuyển tiền", "cash flow",
    ],
    "notes": [
        "thuyết minh", "thuyết minh báo cáo tài chính",
    ],
}


@dataclass
class ExtractedTable:
    """Represents a single table extracted from a financial report."""
    table_index: int        # Position in the document
    line_number: int        # Line number where table starts
    category: str           # balance_sheet, income_statement, cash_flow, notes
    title: str              # Context/title extracted from preceding text
    raw_html: str           # Original HTML
    dataframe: Optional[pd.DataFrame] = None
    column_headers: List[str] = field(default_factory=list)
    num_rows: int = 0
    num_cols: int = 0


class TableExtractor:
    """Extracts and processes HTML tables from financial report files."""

    def __init__(self):
        self._report_cache: Dict[str, List[ExtractedTable]] = {}

    def get_report_path(
        self, ticker: str, year: int, report_type: str = ""
    ) -> Optional[str]:
        """Find the report file path for a given ticker, year, and type."""
        base = os.path.join(FS_DIR, ticker, str(year))
        if not os.path.exists(base):
            return None

        # List subdirectories
        subdirs = [d for d in os.listdir(base) if os.path.isdir(os.path.join(base, d))]

        if report_type == "separate":
            candidates = [d for d in subdirs if "separate" in d]
        elif report_type == "consolidated":
            candidates = [d for d in subdirs if "consolidated" in d]
        else:
            # Prefer consolidated, fallback to separate
            candidates = [d for d in subdirs if "consolidated" in d]
            if not candidates:
                candidates = [d for d in subdirs if "separate" in d]

        if not candidates:
            candidates = subdirs  # fallback to any

        if not candidates:
            return None

        report_dir = os.path.join(base, candidates[0])
        txt_files = glob.glob(os.path.join(report_dir, "*extracted.txt"))
        return txt_files[0] if txt_files else None

    def extract_tables(self, filepath: str) -> List[ExtractedTable]:
        """Extract all HTML tables from a report file."""
        if filepath in self._report_cache:
            return self._report_cache[filepath]

        with open(filepath, "r", encoding="utf-8") as f:
            content = f.read()

        lines = content.split("\n")
        tables = []
        table_idx = 0

        for i, line in enumerate(lines):
            if "<table>" not in line:
                continue

            # Get context: preceding non-empty, non-HTML lines as title
            title = ""
            for j in range(i - 1, max(0, i - 15), -1):
                candidate = lines[j].strip()
                if candidate and "<" not in candidate and len(candidate) > 5:
                    title = candidate
                    break

            # Classify the table category
            category = self._classify_table(line, title, lines, i)

            # Parse to DataFrame
            df = self._parse_table_html(line)

            table = ExtractedTable(
                table_index=table_idx,
                line_number=i + 1,
                category=category,
                title=title[:200],
                raw_html=line,
                dataframe=df,
                column_headers=list(df.columns) if df is not None else [],
                num_rows=len(df) if df is not None else 0,
                num_cols=len(df.columns) if df is not None else 0,
            )
            tables.append(table)
            table_idx += 1

        self._report_cache[filepath] = tables
        return tables

    def _classify_table(
        self, html: str, title: str, lines: List[str], line_idx: int
    ) -> str:
        """Classify a table into a financial statement category."""
        # Check the table content and surrounding context
        context = title.lower()
        # Also check 20 lines before the table
        for j in range(max(0, line_idx - 20), line_idx):
            context += " " + lines[j].lower()

        for category, keywords in TABLE_CATEGORIES.items():
            for kw in keywords:
                if kw in context:
                    return category

        # Check the HTML content itself
        html_lower = html.lower()
        if "tài sản" in html_lower and "nguồn vốn" in html_lower:
            return "balance_sheet"
        if "doanh thu" in html_lower and "lợi nhuận" in html_lower:
            return "income_statement"
        if "lưu chuyển tiền" in html_lower or "tiền thuần" in html_lower:
            return "cash_flow"

        return "notes"

    def _parse_table_html(self, html: str) -> Optional[pd.DataFrame]:
        """Parse an HTML string into a clean Pandas DataFrame."""
        try:
            dfs = pd.read_html(StringIO(html))
            if not dfs:
                return None

            df = dfs[0]

            # Clean the DataFrame
            df = self._clean_dataframe(df)
            return df

        except Exception:
            # Fallback: manual parsing with BeautifulSoup
            try:
                return self._manual_parse(html)
            except Exception:
                return None

    def _clean_dataframe(self, df: pd.DataFrame) -> pd.DataFrame:
        """Clean and standardize a financial DataFrame."""
        # Drop rows where all values are NaN
        df = df.dropna(how="all")

        # Drop columns where all values are NaN
        df = df.dropna(axis=1, how="all")

        # Reset index
        df = df.reset_index(drop=True)

        return df

    def _manual_parse(self, html: str) -> Optional[pd.DataFrame]:
        """Manually parse HTML table using BeautifulSoup."""
        soup = BeautifulSoup(html, "html.parser")
        table = soup.find("table")
        if not table:
            return None

        rows = []
        for tr in table.find_all("tr"):
            cells = [td.get_text(strip=True) for td in tr.find_all(["td", "th"])]
            if cells:
                rows.append(cells)

        if not rows:
            return None

        # Determine max columns
        max_cols = max(len(r) for r in rows)
        # Pad rows
        for r in rows:
            while len(r) < max_cols:
                r.append("")

        df = pd.DataFrame(rows[1:], columns=rows[0] if rows else None)
        return df

    def get_tables_by_category(
        self, filepath: str, category: str
    ) -> List[ExtractedTable]:
        """Get tables of a specific category from a report."""
        tables = self.extract_tables(filepath)
        return [t for t in tables if t.category == category]

    def search_table_content(
        self, filepath: str, keyword: str
    ) -> List[ExtractedTable]:
        """Search for tables containing a specific keyword."""
        tables = self.extract_tables(filepath)
        keyword_lower = keyword.lower()
        results = []
        for t in tables:
            if t.dataframe is not None:
                # Search in all string columns
                for col in t.dataframe.columns:
                    col_str = t.dataframe[col].astype(str)
                    if col_str.str.lower().str.contains(keyword_lower, na=False).any():
                        results.append(t)
                        break
            elif keyword_lower in t.raw_html.lower():
                results.append(t)
        return results

    def parse_numeric(self, value: str) -> Optional[float]:
        """Parse a Vietnamese-formatted number string to float.
        
        Examples:
            "16.727.030.230.311" → 16727030230311.0
            "(174.500.000.000)" → -174500000000.0
            "1.234,56" → 1234.56
            "-" → 0.0
        """
        if not isinstance(value, str):
            try:
                return float(value)
            except (ValueError, TypeError):
                return None

        s = value.strip()
        if not s or s == "-" or s == "–":
            return 0.0

        # Handle parenthesized negatives: (174.500.000.000) → negative
        negative = False
        if s.startswith("(") and s.endswith(")"):
            negative = True
            s = s[1:-1].strip()

        # Remove any non-numeric chars except . , -
        s = re.sub(r"[^\d.,-]", "", s)

        if not s:
            return None

        # Vietnamese format: dots as thousands, comma as decimal
        if "," in s:
            # "1.234.567,89" → "1234567.89"
            s = s.replace(".", "").replace(",", ".")
        else:
            # "16.727.030.230.311" → all dots are thousands separators
            # Heuristic: if more than one dot, they're thousands separators
            dot_count = s.count(".")
            if dot_count > 1:
                s = s.replace(".", "")
            elif dot_count == 1:
                # Could be thousands or decimal - check position
                parts = s.split(".")
                if len(parts[1]) == 3:
                    # Likely thousands separator (1.234 = 1234)
                    s = s.replace(".", "")
                # else keep as decimal

        try:
            result = float(s)
            return -result if negative else result
        except ValueError:
            return None


# ── CLI Entry Point ──
if __name__ == "__main__":
    import sys

    extractor = TableExtractor()

    # Test with VJC 2018 separate
    path = extractor.get_report_path("VJC", 2018, "separate")
    if path:
        print(f"Report path: {path}")
        tables = extractor.extract_tables(path)
        print(f"Total tables: {len(tables)}")

        for t in tables[:10]:
            print(f"\n  [{t.table_index}] Line {t.line_number} | {t.category} | {t.num_rows}×{t.num_cols}")
            print(f"      Title: {t.title[:80]}")
            if t.dataframe is not None and len(t.dataframe) > 0:
                print(f"      Cols: {t.column_headers[:5]}")
    else:
        print("Report not found")

    # Test numeric parsing
    print("\n─── Numeric Parsing Tests ───")
    test_values = [
        "16.727.030.230.311",
        "(174.500.000.000)",
        "1.234,56",
        "-",
        "3.045.280.003.467",
        "208.253.201.298",
        "(2.832.636.000)",
    ]
    for v in test_values:
        parsed = extractor.parse_numeric(v)
        print(f"  '{v}' → {parsed:,.0f}" if parsed is not None else f"  '{v}' → None")
