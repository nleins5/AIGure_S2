"""
ViFinQA Pipeline Configuration
"""
import os

# ── Paths ──
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATASET_DIR = os.path.join(BASE_DIR, "dataset_cache")
FS_DIR = os.path.join(DATASET_DIR, "financial_statements")
QUESTIONS_PATH = os.path.join(DATASET_DIR, "questions", "questions.jsonl")
CODE_STOCK_PATH = os.path.join(DATASET_DIR, "code_stock.csv")
OUTPUT_DIR = os.path.join(BASE_DIR, "output")
SUBMISSION_PATH = os.path.join(OUTPUT_DIR, "submission.json")
EVAL_DIR = os.path.join(OUTPUT_DIR, "eval")

# ── Report Type Keywords ──
CONSOLIDATED_KEYWORDS = ["hợp nhất", "consolidated", "tập đoàn"]
SEPARATE_KEYWORDS = ["công ty mẹ", "riêng", "separate", "mother company"]

# ── Unit Conversion Map ──
UNIT_MAP = {
    "đồng": 1,
    "nghìn đồng": 1_000,
    "triệu đồng": 1_000_000,
    "tỷ đồng": 1_000_000_000,
    "trăm tỷ đồng": 100_000_000_000,
    "nghìn tỷ đồng": 1_000_000_000_000,
    "phần trăm": "percent",
    "%": "percent",
    "lần": "ratio",
    "điểm phần trăm": "pct_point",
    "doanh nghiệp": "count",
    "công ty": "count",
    "năm": "year",
}

# ── Report Type Constants ──
REPORT_CONSOLIDATED = "consolidated"
REPORT_SEPARATE = "separate"
