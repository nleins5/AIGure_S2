import json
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

for pq in all_qs:
    if pq.id in failed_ids:
        print(f"\n==================================================")
        print(f"Question ID: {pq.id}")
        print(f"Question: {pq.question}")
        print(f"Parsed: tickers={pq.tickers}, years={pq.years}, report_type={pq.report_type}, unit={pq.target_unit}, complexity={pq.complexity}")
        
        retrievals = retriever.retrieve_for_question(pq)
        print(f"Retrievals: {len(retrievals)} reports found.")
        for r in retrievals:
            print(f"  Ticker: {r.ticker}, Year: {r.year}, Type: {r.report_type}, Success: {r.success}, Error: {r.error}")
            if r.success:
                print(f"  Total tables retrieved: {len(r.relevant_tables)}")
                # Try to extract the item
                item_name = pipeline._extract_financial_item(pq.question)
                print(f"  Extracted financial item name: '{item_name}'")
                
                # Check what tables match the keyword/category
                for t in r.relevant_tables:
                    # check if the item or part of it is in the dataframe
                    if t.dataframe is not None:
                        # Let's search if the item name (or parts of it) is in the table
                        df_str = t.dataframe.to_string().lower()
                        # We want to see if the table could be the one
                        contains_keywords = any(kw in df_str for kw in ["lương", "phần", "thù lao", "biểu quyết", "chu thị bình", "visorutex", "vốn cổ phần"])
                        if contains_keywords or t.category in ("income_statement", "balance_sheet", "cash_flow"):
                            print(f"    Table {t.table_index} (Line {t.line_number}) Category: {t.category}, Title: {t.title[:60]}")
                            print(f"      Columns: {list(t.dataframe.columns)}")
                            # print first 5 rows
                            print(t.dataframe.head(10).to_string())
                            # Check what find_value_in_table returns
                            val = calculator.find_value_in_table(t, item_name or "", str(r.year) if r.year else None)
                            print(f"      Calculated Value for '{item_name}': {val}")
