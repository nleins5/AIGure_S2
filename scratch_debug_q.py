import json
import re
from question_parser import QuestionParser
from report_retriever import ReportRetriever
from table_extractor import TableExtractor
from financial_calculator import FinancialCalculator
from pipeline import ViFinQAPipeline

parser = QuestionParser()
retriever = ReportRetriever()
calculator = FinancialCalculator()
pipeline = ViFinQAPipeline()

failed_ids = [8, 12, 15, 19, 20]
all_qs = parser.parse_all()

with open("debug_failed_questions.txt", "w", encoding="utf-8") as out:
    for pq in all_qs:
        if pq.id in failed_ids:
            out.write(f"\n==================================================\n")
            out.write(f"Question ID: {pq.id}\n")
            out.write(f"Question: {pq.question}\n")
            out.write(f"Parsed: tickers={pq.tickers}, years={pq.years}, report_type={pq.report_type}, unit={pq.target_unit}, complexity={pq.complexity}\n")
            
            retrievals = retriever.retrieve_for_question(pq)
            out.write(f"Retrievals: {len(retrievals)} reports found.\n")
            for r in retrievals:
                out.write(f"  Ticker: {r.ticker}, Year: {r.year}, Type: {r.report_type}, Success: {r.success}, Error: {r.error}\n")
                if r.success:
                    out.write(f"  Total tables retrieved: {len(r.relevant_tables)}\n")
                    # Try to extract the item
                    item_name = pipeline._extract_financial_item(pq.question)
                    out.write(f"  Extracted financial item name: '{item_name}'\n")
                    
                    # Check what tables match the keyword/category
                    for idx, t in enumerate(r.relevant_tables):
                        if t.dataframe is not None:
                            df_str = t.dataframe.to_string().lower()
                            # We want to check if any relevant terms are in this table
                            contains_keywords = any(kw in df_str for kw in ["lương", "phần", "thù lao", "biểu quyết", "chu thị bình", "visorutex", "vốn cổ phần"])
                            is_standard = t.category in ("income_statement", "balance_sheet", "cash_flow")
                            if contains_keywords or is_standard:
                                out.write(f"    Table {t.table_index} (Line {t.line_number}) Category: {t.category}, Title: {t.title[:100]}\n")
                                out.write(f"      Columns: {list(t.dataframe.columns)}\n")
                                # write the dataframe to file
                                out.write(t.dataframe.to_string())
                                out.write("\n")
                                # Try to check if we can find value
                                val = calculator.find_value_in_table(t, item_name or "", str(r.year) if r.year else None)
                                out.write(f"      Calculated Value for '{item_name}': {val}\n\n")
