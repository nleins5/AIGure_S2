"""
ViFinQA Question Parser
──────────────────────────────────────────────────────────────
Extracts structured metadata from Vietnamese financial questions:
  - Ticker(s)           : Company stock code(s)
  - Year(s)             : Fiscal year(s)
  - Report Type         : consolidated / separate
  - Target Unit         : đồng / triệu đồng / tỷ đồng / % / lần / …
  - Question Complexity : simple / comparative / multi-company / time-series
"""

import re
import json
import pandas as pd
from typing import List, Optional, Tuple
from dataclasses import dataclass, field, asdict
from config import (
    CODE_STOCK_PATH, QUESTIONS_PATH,
    CONSOLIDATED_KEYWORDS, SEPARATE_KEYWORDS,
    UNIT_MAP, REPORT_CONSOLIDATED, REPORT_SEPARATE,
)


# ── Alias Map: Nicknames / Brands → Ticker ──
ALIAS_MAP = {
    # Banks
    "vietcombank": "VCB", "ngoại thương": "VCB",
    "quân đội": "MBB", "mb": "MBB", "mbbank": "MBB",
    "việt nam thịnh vượng": "VPB", "vpbank": "VPB",
    "công thương": "CTG", "vietinbank": "CTG",
    "đầu tư và phát triển": "BID", "bidv": "BID",
    "á châu": "ACB",
    "phát triển thành phố hồ chí minh": "HDB", "hdbank": "HDB",
    "sài gòn - hà nội": "SHB", "sài gòn hà nội": "SHB",
    "đông nam á": "SSB", "seabank": "SSB",
    "quốc tế việt nam": "VIB",
    "hàng hải": "MSB",
    "phương đông": "OCB",
    "nam á": "NAB",
    "quốc dân": "NVB",
    "sài gòn tài lộc": "STB", "sacombank": "STB",
    "xuất nhập khẩu": "EIB", "eximbank": "EIB",
    "an bình": "ABB", "abbank": "ABB",
    "việt á": "VAB",
    "bắc á": "BAB",
    "kiên long": "KLB",
    "sài gòn công thương": "SGB",
    # Corporate
    "hòa phát": "HPG",
    "vingroup": "VIC",
    "cao su việt nam": "GVR",
    "cảng hàng không": "ACV",
    "điện lực dầu khí": "POW",
    "ssi": "SSI",
    "khí việt nam": "GAS", "pvgas": "GAS",
    "nova": "NVL", "no va": "NVL", "novaland": "NVL",
    "vincom retail": "VRE",
    "sữa việt nam": "VNM", "vinamilk": "VNM",
    "fpt": "FPT",
    "thế giới di động": "MWG",
    "masan": "MSN",
    "gelex": "GEX",
    "masan consumer": "MCH", "hàng tiêu dùng masan": "MCH",
    "xăng dầu": "PLX", "petrolimex": "PLX",
    "bia - rượu - nước giải khát sài gòn": "SAB", "sabeco": "SAB",
    "bluemarq": "DXG", "đất xanh group": "DXG",
    "hoàng anh gia lai": "HAG",
    "nông nghiệp quốc tế hoàng anh gia lai": "HNG",
    "masan high-tech materials": "MSR",
    "tasco": "HUT",
    "chứng khoán mb": "MBS",
    "phát đạt": "PDR",
    "phát triển đô thị kinh bắc": "KBC", "kinh bắc": "KBC",
    "hoa sen": "HSG",
    "đầu tư phát triển xây dựng": "DIG", "dic corp": "DIG",
    "hàng không vietjet": "VJC", "vietjet": "VJC",
    "tài chính tổng hợp cổ phần điện lực": "EVF",
    "bảo việt": "BVH",
    "viễn thông fpt": "FOX",
    "điện lực tkv": "DTK",
    "phân bón và hóa chất dầu khí": "DPM", "đạm phú mỹ": "DPM",
    "điện lực gelex": "GEE",
    "phát triển hạ tầng kỹ thuật": "IJC",
    "dịch vụ bất động sản đất xanh": "DXS",
    "c.e.o": "CEO",
    "đèo cả": "HHV",
    "phân bón dầu khí cà mau": "DCM", "đạm cà mau": "DCM",
    "vàng bạc đá quý phú nhuận": "PNJ", "phú nhuận jewelry": "PNJ",
    "nhiệt điện hải phòng": "HND",
    "dệt may việt nam": "VGT",
    "lương thực miền nam": "VSF",
    "thép nam kim": "NKG",
    "đầu tư nam long": "NLG", "nam long": "NLG",
    "vận tải dầu khí": "PVT",
    "bất động sản thế kỷ": "CRE",
    "sông đà": "SJG",
    "khải hoàn land": "KHG",
    "viglacera": "VGC",
    "hoàng huy": "HHS",
    "dabaco": "DBC",
    "địa ốc sài gòn thương tín": "SCR",
    "thủy điện đa nhim": "DNH", "đa nhim - hàm thuận - đa mi": "DNH",
    "pc1": "PC1", "tập đoàn pc1": "PC1",
    "sao mai": "ASM",
    "hà đô": "HDG",
    "sam holdings": "SAM",
    "thủy sản minh phú": "MPC", "minh phú": "MPC",
    "nhựa an phát xanh": "AAA", "an phát": "AAA",
    "kỹ nghệ gỗ trường thành": "TTF", "trường thành": "TTF",
    "xi măng vicem hà tiên": "HT1", "hà tiên": "HT1",
    "chứng khoán fpt": "FTS",
    "phát triển khu công nghiệp": "SNZ",
    "điện gia lai": "GEG",
    "sunshine homes": "SSH",
    "container việt nam": "VSC",
    "đường quảng ngãi": "QNS",
    "nông nghiệp baf": "BAF", "baf việt nam": "BAF",
    "lâm nghiệp việt nam": "VIF",
    "xây dựng hòa bình": "HBC", "hòa bình": "HBC",
    "masan meatlife": "MML", "meatlife": "MML",
    "f.i.t": "FIT",
    "văn phú": "VPI",
    "hải phát": "HPX",
    "đại dương": "OGC", "ocean group": "OGC",
    "sản xuất - xuất nhập khẩu bình dương": "PRT", "protrade": "PRT",
    "đức long gia lai": "DLG",
    "lọc hóa dầu": "BSR", "bsr": "BSR",
}


@dataclass
class ParsedQuestion:
    """Structured representation of a parsed financial question."""
    id: int
    question: str
    tickers: List[str] = field(default_factory=list)
    years: List[int] = field(default_factory=list)
    report_type: str = ""           # "consolidated" | "separate" | ""
    target_unit: str = ""           # raw unit string from question
    unit_type: str = ""             # "absolute" | "percent" | "ratio" | "count" | "year"
    complexity: str = "simple"      # "simple" | "comparative" | "multi_company" | "time_series"
    year_range: Optional[Tuple[int, int]] = None  # for "giai đoạn 2016-2020"

    def to_dict(self):
        d = asdict(self)
        return d


class QuestionParser:
    """Parse Vietnamese financial questions into structured metadata."""

    def __init__(self):
        # Load code_stock.csv
        self.code_stock = pd.read_csv(CODE_STOCK_PATH)
        self.ticker_set = set(self.code_stock["Mã CK"].tolist())

        # Build name→ticker map from code_stock (normalize to lowercase)
        self.name_to_ticker = {}
        for _, row in self.code_stock.iterrows():
            name_lower = row["Tên công ty"].lower()
            ticker = row["Mã CK"]
            self.name_to_ticker[name_lower] = ticker
            # Strip common prefixes
            for prefix in ["ctcp ", "ngân hàng tmcp ", "tổng công ty cổ phần ",
                           "tổng công ty ", "tập đoàn ", "công ty tài chính "]:
                if name_lower.startswith(prefix):
                    stripped = name_lower[len(prefix):].strip()
                    if stripped:
                        self.name_to_ticker[stripped] = ticker

        # Merge alias map
        for alias, ticker in ALIAS_MAP.items():
            self.name_to_ticker[alias.lower()] = ticker

        # Pre-compile patterns
        self._year_pattern = re.compile(r"\b(20[0-2]\d)\b")
        self._year_range_pattern = re.compile(r"giai đoạn\s+(20[0-2]\d)\s*[-–]\s*(20[0-2]\d)")
        self._ticker_pattern = re.compile(r"\b([A-Z][A-Z0-9]{1,3})\b")
        self._ticker_in_parens = re.compile(r"\(([A-Z][A-Z0-9]{1,3})\)")

    def parse(self, qid: int, question: str) -> ParsedQuestion:
        """Parse a single question into structured metadata."""
        pq = ParsedQuestion(id=qid, question=question)

        # 1. Extract tickers
        pq.tickers = self._extract_tickers(question)

        # 2. Extract years & year range
        pq.years, pq.year_range = self._extract_years(question)

        # 3. Determine report type
        pq.report_type = self._extract_report_type(question)

        # 4. Extract target unit
        pq.target_unit, pq.unit_type = self._extract_unit(question)

        # 5. Determine complexity
        pq.complexity = self._classify_complexity(pq)

        return pq

    def _extract_tickers(self, question: str) -> List[str]:
        """Extract all stock tickers from the question."""
        tickers = []
        seen = set()

        # Strategy 1: Explicit ticker in parentheses (most reliable) e.g., "(VJC)"
        for m in self._ticker_in_parens.finditer(question):
            t = m.group(1)
            if t in self.ticker_set and t not in seen:
                tickers.append(t)
                seen.add(t)

        # Strategy 2: Standalone uppercase tickers
        for m in self._ticker_pattern.finditer(question):
            t = m.group(1)
            if t in self.ticker_set and t not in seen:
                tickers.append(t)
                seen.add(t)

        # Strategy 3: Match against company names/aliases (only if no tickers yet)
        if not tickers:
            q_lower = question.lower()
            # Sort aliases by length descending so longer matches win
            for alias in sorted(self.name_to_ticker.keys(), key=len, reverse=True):
                if alias in q_lower:
                    t = self.name_to_ticker[alias]
                    if t not in seen:
                        tickers.append(t)
                        seen.add(t)
                    break  # Take first (longest) match

        # Strategy 4: For multi-company questions with explicit ticker lists
        # e.g., "nhóm cổ phiếu CEO, HPX, KBC, SNZ, VIC, VPI và VRE"
        group_match = re.search(
            r"nhóm (?:mã )?(?:cổ phiếu\s+)?([A-Z]{2,4}(?:\s*[,và\s]+\s*[A-Z]{2,4})+)",
            question
        )
        if group_match:
            group_text = group_match.group(1)
            for m in re.finditer(r"[A-Z]{2,4}", group_text):
                t = m.group(0)
                if t in self.ticker_set and t not in seen:
                    tickers.append(t)
                    seen.add(t)

        # Also match "Xét các doanh nghiệp ... (GVR, DPM, DCM, PRT)"
        group_match2 = re.search(
            r"\(([A-Z]{2,4}(?:\s*,\s*[A-Z]{2,4})+)\)",
            question
        )
        if group_match2:
            group_text = group_match2.group(1)
            for t in re.findall(r"[A-Z]{2,4}", group_text):
                if t in self.ticker_set and t not in seen:
                    tickers.append(t)
                    seen.add(t)

        # Also handle "nhóm MSN, MCH, DBC, ASM và OGC"
        group_match3 = re.search(
            r"(?:nhóm|các công ty|các doanh nghiệp)\s+([A-Z][A-Z0-9]{1,3}(?:\s*[,và\s]+\s*[A-Z][A-Z0-9]{1,3})+)",
            question
        )
        if group_match3:
            group_text = group_match3.group(1)
            for t in re.findall(r"[A-Z][A-Z0-9]{1,3}", group_text):
                if t in self.ticker_set and t not in seen:
                    tickers.append(t)
                    seen.add(t)

        # Also handle lowercase tickers in parentheses or after keywords
        # e.g., "gồm các công ty hpx,kbc,nvl,vic,vpi,vre"
        group_match4 = re.search(
            r"(?:gồm\s+(?:các\s+)?(?:công ty\s+)?|gồm\s+các\s+mã\s+)([a-z][a-z0-9]{1,3}(?:\s*[,và\s]+\s*[a-z][a-z0-9]{1,3})+)",
            question.lower()
        )
        if group_match4:
            group_text = group_match4.group(1)
            for t in re.findall(r"[a-z][a-z0-9]{1,3}", group_text):
                t_upper = t.upper()
                if t_upper in self.ticker_set and t_upper not in seen:
                    tickers.append(t_upper)
                    seen.add(t_upper)

        return tickers

    def _extract_years(self, question: str) -> Tuple[List[int], Optional[Tuple[int, int]]]:
        """Extract fiscal years and optional year range."""
        years = []
        year_range = None

        # Check for year range first (e.g., "giai đoạn 2016-2020")
        rm = self._year_range_pattern.search(question)
        if rm:
            start_year = int(rm.group(1))
            end_year = int(rm.group(2))
            year_range = (start_year, end_year)
            years = list(range(start_year, end_year + 1))
        else:
            # Extract individual years
            for m in self._year_pattern.finditer(question):
                y = int(m.group(1))
                if y not in years:
                    years.append(y)

            # Also handle "cả hai năm 2020 và 2021", "ba năm 2022–2024"
            range_match2 = re.search(r"(20[0-2]\d)\s*[-–]\s*(20[0-2]\d)", question)
            if range_match2:
                start_year = int(range_match2.group(1))
                end_year = int(range_match2.group(2))
                year_range = (start_year, end_year)
                for y in range(start_year, end_year + 1):
                    if y not in years:
                        years.append(y)

        years.sort()
        return years, year_range

    def _extract_report_type(self, question: str) -> str:
        """Determine if the question asks for consolidated or separate report."""
        q_lower = question.lower()

        for kw in SEPARATE_KEYWORDS:
            if kw in q_lower:
                return REPORT_SEPARATE

        for kw in CONSOLIDATED_KEYWORDS:
            if kw in q_lower:
                return REPORT_CONSOLIDATED

        return ""  # Not specified → try both

    def _extract_unit(self, question: str) -> Tuple[str, str]:
        """Extract the target output unit from the question."""
        q_lower = question.lower()

        # Check from longest to shortest unit strings
        for unit_str in sorted(UNIT_MAP.keys(), key=len, reverse=True):
            # Match "là bao nhiêu {unit}" or "bằng bao nhiêu {unit}"
            pattern = rf"(?:là|bằng|bao nhiêu)\s+(?:bao nhiêu\s+)?{re.escape(unit_str)}"
            if re.search(pattern, q_lower):
                unit_val = UNIT_MAP[unit_str]
                if isinstance(unit_val, int):
                    return unit_str, "absolute"
                elif unit_val == "percent":
                    return unit_str, "percent"
                elif unit_val == "ratio":
                    return unit_str, "ratio"
                elif unit_val == "pct_point":
                    return unit_str, "pct_point"
                elif unit_val == "count":
                    return unit_str, "count"
                elif unit_val == "year":
                    return unit_str, "year"

        # Fallback: check for unit at end of question
        end_match = re.search(
            r"bao nhiêu\s+(triệu đồng|tỷ đồng|trăm tỷ đồng|nghìn tỷ đồng|đồng|phần trăm|lần|điểm phần trăm|doanh nghiệp|công ty)\s*\??\s*$",
            q_lower
        )
        if end_match:
            unit_str = end_match.group(1)
            unit_val = UNIT_MAP.get(unit_str, 1)
            if isinstance(unit_val, int):
                return unit_str, "absolute"
            return unit_str, str(unit_val)

        return "", "unknown"

    def _classify_complexity(self, pq: ParsedQuestion) -> str:
        """Classify question complexity level."""
        q_lower = pq.question.lower()

        # Multi-company with filtering logic
        if len(pq.tickers) > 2:
            if any(kw in q_lower for kw in ["trung vị", "bình quân", "tỷ trọng", "bao nhiêu doanh nghiệp", "bao nhiêu công ty"]):
                return "multi_company_aggregate"
            return "multi_company"

        # Comparative across years
        if pq.year_range or len(pq.years) >= 3:
            return "time_series"

        # Two-year comparison
        if len(pq.years) == 2:
            if any(kw in q_lower for kw in ["tăng trưởng", "thay đổi", "chênh lệch", "so với"]):
                return "comparative"

        # Single lookup
        if len(pq.tickers) == 1 and len(pq.years) == 1:
            return "simple"

        # Conditional multi-step
        if any(kw in q_lower for kw in [
            "cfo dương", "cfo âm", "vốn lưu động ròng âm",
            "duy trì", "đồng thời ghi nhận", "có hệ số",
            "thấp hơn", "cao hơn", "trên mức",
        ]):
            return "conditional"

        return "complex"

    def parse_all(self) -> List[ParsedQuestion]:
        """Parse all questions from the JSONL file."""
        results = []
        with open(QUESTIONS_PATH, "r", encoding="utf-8") as f:
            for line in f:
                if not line.strip():
                    continue
                obj = json.loads(line)
                pq = self.parse(obj["id"], obj["question"])
                results.append(pq)
        return results


# ── CLI Entry Point ──
if __name__ == "__main__":
    parser = QuestionParser()
    parsed = parser.parse_all()

    # Summary stats
    from collections import Counter
    complexity_counts = Counter(p.complexity for p in parsed)
    unit_counts = Counter(p.unit_type for p in parsed)
    ticker_counts = Counter(len(p.tickers) for p in parsed)
    year_counts = Counter(len(p.years) for p in parsed)
    type_counts = Counter(p.report_type for p in parsed)

    print(f"Total questions: {len(parsed)}")
    print(f"\nComplexity distribution:")
    for k, v in complexity_counts.most_common():
        print(f"  {k}: {v}")
    print(f"\nUnit type distribution:")
    for k, v in unit_counts.most_common():
        print(f"  {k}: {v}")
    print(f"\nTickers per question:")
    for k, v in sorted(ticker_counts.items()):
        print(f"  {k} tickers: {v}")
    print(f"\nYears per question:")
    for k, v in sorted(year_counts.items()):
        print(f"  {k} years: {v}")
    print(f"\nReport type:")
    for k, v in type_counts.most_common():
        print(f"  '{k}': {v}")

    # Show unmatched (no ticker found)
    unmatched = [p for p in parsed if not p.tickers]
    if unmatched:
        print(f"\n⚠ Unmatched questions ({len(unmatched)}):")
        for p in unmatched[:10]:
            print(f"  [{p.id}] {p.question[:120]}...")
