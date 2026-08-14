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
                print(f"  Tables retrieved: {len(r.relevant_tables)}")
                for t in r.relevant_tables:
                    print(f"    Table {t.table_index} (Line {t.line_number}) Category: {t.category}, Title: {t.title[:60]}")
                    if t.dataframe is not None:
                        print(f"      Columns: {list(t.dataframe.columns)}")
                        # Print first few rows of dataframe
                        print(t.dataframe.head(3).to_string())
                    else:
                        print(f"      DataFrame is None")
