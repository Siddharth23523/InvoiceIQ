import csv,io
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter

def safe(v):
    return "'"+v if isinstance(v,str) and v.lstrip().startswith(('=','+','-','@')) else v

def csv_report(rows):
    buf=io.StringIO(); w=csv.DictWriter(buf,fieldnames=list(rows[0])); w.writeheader(); w.writerows([{k:safe(v) for k,v in r.items()} for r in rows]); return buf.getvalue()

def excel_report(rows):
    wb=Workbook(); ws=wb.active; ws.title='Invoice results'; keys=list(rows[0]); ws.append(keys)
    for r in rows:
        values=[safe(r.get(k)) for k in keys]
        if 'Amount' in keys:
            j=keys.index('Amount')
            try:
                x=float(values[j]); values[j]=x if abs(x)<1e15 else values[j]
            except (TypeError,ValueError): pass
        ws.append(values)
    for c in ws[1]: c.fill=PatternFill('solid',fgColor='17365D'); c.font=Font(color='FFFFFF',bold=True)
    for row in ws.iter_rows(min_row=2):
        for c in row: c.alignment=Alignment(vertical='top',wrap_text=True)
        if 'Decision' in keys:
            c=row[keys.index('Decision')]; color={'Approved':'DCFCE7','Needs review':'FEF3C7','Rejected':'FEE2E2'}.get(c.value,'E5E7EB'); c.fill=PatternFill('solid',fgColor=color)
        if 'Amount' in keys: row[keys.index('Amount')].number_format='#,##0.00'
        ws.row_dimensions[row[0].row].height=45
    for i,k in enumerate(keys,1): ws.column_dimensions[get_column_letter(i)].width={'File':32,'Reason':70,'Vendor':28,'Extraction':32}.get(k,21)
    ws.freeze_panes='A2'; ws.auto_filter.ref=ws.dimensions
    out=io.BytesIO(); wb.save(out); return out.getvalue()
