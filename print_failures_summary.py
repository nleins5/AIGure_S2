import re

with open("debug_failed_questions.txt", "r", encoding="utf-8") as f:
    content = f.read()

output_lines = []

blocks = content.split("==================================================")
for block in blocks:
    if not block.strip():
        continue
    # Extract Question ID
    qid_match = re.search(r"Question ID:\s*(\d+)", block)
    if not qid_match:
        continue
    qid = int(qid_match.group(1))
    
    # Extract Question
    q_match = re.search(r"Question:\s*(.*)", block)
    q = q_match.group(1) if q_match else ""
    
    # Extract Parsed details
    parsed_match = re.search(r"Parsed:\s*(.*)", block)
    parsed = parsed_match.group(1) if parsed_match else ""
    
    output_lines.append(f"\n==================================================")
    output_lines.append(f"Question ID: {qid}")
    output_lines.append(f"Question: {q}")
    output_lines.append(f"Parsed: {parsed}")
    
    # Find all table prints in this block
    # A table block in debug_failed_questions.txt looks like:
    #     Table X (Line Y) Category: ... Title: ...
    #       Columns: ...
    #       [dataframe print]
    #       Calculated Value for 'item': ...
    table_blocks = re.split(r"    Table ", block)
    
    output_lines.append(f"Found {len(table_blocks)-1} table blocks in debug output:")
    for tb in table_blocks[1:]:
        tb_lines = tb.strip().split("\n")
        header_line = tb_lines[0] # contains table index, line, category, title
        t_id_match = re.match(r"^(\d+)", header_line)
        t_id = t_id_match.group(1) if t_id_match else "unknown"
        
        # Let's extract the category and title
        cat_match = re.search(r"Category:\s*(\w+)", header_line)
        cat = cat_match.group(1) if cat_match else "unknown"
        title_match = re.search(r"Title:\s*(.*)", header_line)
        title = title_match.group(1) if title_match else "unknown"
        
        output_lines.append(f"\n  - Table {t_id} ({cat}): {title[:100]}")
        
        # Look for the calculated value line
        calc_val = "None"
        for line in tb_lines:
            if "Calculated Value for" in line:
                calc_val = line.strip()
                break
        output_lines.append(f"    {calc_val}")
        
        # Print column headers
        cols_line = ""
        for line in tb_lines:
            if "Columns:" in line:
                cols_line = line.strip()
                break
        output_lines.append(f"    {cols_line}")
        
        # Filter dataframe rows to match keywords
        kws = []
        if qid == 8:
            kws = ["lương", "phí", "nhân viên"]
        elif qid == 12:
            kws = ["vốn", "phát hành", "cổ phần"]
        elif qid == 15:
            kws = ["thù lao", "bình", "chu"]
        elif qid == 19:
            kws = ["biểu quyết", "quyền"]
        elif qid == 20:
            kws = ["visorutex", "liên doanh", "xí nghiệp"]
            
        output_lines.append("    Matching Rows:")
        # Let's find dataframe rows
        df_started = False
        df_rows = []
        for line in tb_lines:
            if "Columns:" in line:
                df_started = True
                continue
            if "Calculated Value for" in line:
                df_started = False
                continue
            if df_started:
                df_rows.append(line)
        
        # print first 2 rows of dataframe as headers
        if len(df_rows) > 0:
            output_lines.append(f"      [H] {df_rows[0]}")
        if len(df_rows) > 1:
            output_lines.append(f"      [H] {df_rows[1]}")
            
        for line in df_rows[2:]:
            line_lower = line.lower()
            if any(kw in line_lower for kw in kws):
                output_lines.append(f"      [M] {line}")

with open("failures_processed_summary.txt", "w", encoding="utf-8") as f:
    f.write("\n".join(output_lines))
print("Wrote summary to failures_processed_summary.txt")
