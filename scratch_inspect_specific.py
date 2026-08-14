import json
from question_parser import QuestionParser
from report_retriever import ReportRetriever
from table_extractor import TableExtractor
from financial_calculator import FinancialCalculator

parser = QuestionParser()
retriever = ReportRetriever()
calculator = FinancialCalculator()

failed_ids = [8, 12, 15, 19, 20]
all_qs = parser.parse_all()

keywords_map = {
    8: ["nhân viên", "lương", "yếu tố"],
    12: ["vốn cổ phần", "phát hành", "cổ phiếu"],
    15: ["chu thị bình", "thù lao", "lương", "thành viên hđqt"],
    19: ["biểu quyết", "quyền biểu quyết", "đèo cả"],
    20: ["visorutex", "biểu quyết"]
}

for pq in all_qs:
    if pq.id in failed_ids:
        print(f"\n==================================================")
        print(f"Question ID: {pq.id}")
        print(f"Question: {pq.question}")
        
        retrievals = retriever.retrieve_for_question(pq)
        for r in retrievals:
            if not r.success:
                continue
            print(f"Ticker: {r.ticker}, Year: {r.year}, Type: {r.report_type}")
            kws = keywords_map[pq.id]
            for t in r.relevant_tables:
                if t.dataframe is not None:
                    df_str = t.dataframe.to_string().lower()
                    if any(kw in df_str for kw in kws):
                        print(f"\n  --- Table {t.table_index} Category: {t.category}, Title: {t.title} ---")
                        print(t.dataframe.to_string())
