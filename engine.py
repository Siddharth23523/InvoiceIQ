import re,sqlite3,json,os
from pathlib import Path
from datetime import datetime,timezone
from decimal import Decimal
import fitz
DB=Path(os.environ.get('INVOICEIQ_DB',str(Path(__file__).parent/'runs.db')))
POS={p['po']:p for p in [dict(po='PO-1001',vendor='Aster Supplies',currency='INR',amount=50000),dict(po='PO-1002',vendor='Aster Supplies',currency='INR',amount=100000),dict(po='PO-1003',vendor='Nova Services',currency='INR',amount=50000)]}
POS.update({p["po"]:p for p in [{'po': 'PO-2101', 'vendor': 'Aster Supplies', 'currency': 'INR', 'amount': 50000}, {'po': 'PO-2103', 'vendor': 'Cobalt Interiors', 'currency': 'INR', 'amount': 100000}, {'po': 'PO-2105', 'vendor': 'Meridian Tools', 'currency': 'INR', 'amount': 50000}, {'po': 'PO-2106', 'vendor': 'Crescent Transport', 'currency': 'INR', 'amount': 18000}, {'po': 'PO-2107', 'vendor': 'Lumen Electrical', 'currency': 'INR', 'amount': 32000}, {'po': 'PO-2109', 'vendor': 'Nova Services', 'currency': 'INR', 'amount': 42000}, {'po': 'PO-2110', 'vendor': 'Pinecrest Paper', 'currency': 'INR', 'amount': 12500}, {'po': 'PO-2111', 'vendor': 'Summit Networks', 'currency': 'INR', 'amount': 36000}, {'po': 'PO-2112', 'vendor': 'Orchid Facilities', 'currency': 'INR', 'amount': 24000}, {'po': 'PO-2113', 'vendor': 'Bluebell Packaging', 'currency': 'INR', 'amount': 18000}, {'po': 'PO-2114', 'vendor': 'Atlas Safety', 'currency': 'INR', 'amount': 27500}, {'po': 'PO-2115', 'vendor': 'Silverline Systems', 'currency': 'INR', 'amount': 46000}, {'po': 'PO-2116', 'vendor': 'Meadow Printworks', 'currency': 'INR', 'amount': 9600}, {'po': 'PO-2117', 'vendor': 'Oakridge Electronics', 'currency': 'INR', 'amount': 38500}]})
def connect():
 c=sqlite3.connect(DB,timeout=15); c.row_factory=sqlite3.Row; c.execute('CREATE TABLE IF NOT EXISTS runs (id INTEGER PRIMARY KEY, timestamp TEXT, invoice TEXT, vendor TEXT, po TEXT, amount TEXT, decision TEXT, reason TEXT, fields TEXT)'); c.execute('CREATE TABLE IF NOT EXISTS demo_resets (id INTEGER PRIMARY KEY, timestamp TEXT NOT NULL, cutoff INTEGER NOT NULL)'); c.commit(); return c
def reset_cutoff(c):
 return c.execute('SELECT COALESCE(MAX(cutoff),0) FROM demo_resets').fetchone()[0]
def reset_demo():
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  cutoff=c.execute('SELECT COALESCE(MAX(id),0) FROM runs').fetchone()[0]
  c.execute('INSERT INTO demo_resets(timestamp,cutoff) VALUES (?,?)',(datetime.now(timezone.utc).isoformat(),cutoff))
  c.commit()
def history():
 with connect() as c:
  c.execute('BEGIN')
  cutoff=reset_cutoff(c)
  return [dict(r)|{'fields':json.loads(r['fields']), 'demo_cycle':'Current' if r['id']>cutoff else 'Archived'} for r in c.execute('SELECT * FROM runs ORDER BY id DESC')]
def process(data,show=lambda x:None,mode="local"):
 show('1. PDF received'); fields={}; error=None
 try:
  if len(data)>10*1024*1024: raise ValueError('File exceeds 10 MB')
  with fitz.open(stream=data,filetype='pdf') as doc:
   if len(doc)>20: raise ValueError('File exceeds 20 pages')
   text='\n'.join(p.get_text() for p in doc)
  show('2. Extracted PDF text')
  labels={'invoice':'Invoice (?:Number|No\\.?|ID)','vendor':'Vendor|Supplier','po':'PO (?:Number|Reference|No\\.?)','date':'Invoice Date','currency':'Currency','amount':'Grand Total|Total Amount|Amount Due'}
  for key,label in labels.items():
   m=re.search(r'^(?:'+label+r')[ \t]*[:#][ \t]*([^\n]+)',text,re.I|re.M); fields[key]=m.group(1).strip() if m else None
  if mode == 'ai':
   show('2a. Sending PDF to Gemini for document extraction')
   from ai_extract import extract
   local_fields=fields.copy()
   fields,model=extract(data)
   fields['extraction_method']='Gemini: '+model
   # Conflicting readable source fields require human review.
   for k,v in local_fields.items():
    if v and fields.get(k):
     if k=='amount':
      same=Decimal(v.replace(',','').strip())==Decimal(fields[k].replace(',','').strip())
     else: same=v.strip().casefold()==fields[k].strip().casefold()
     if not same: raise ValueError('AI and local extraction disagree on '+k)
   show('2b. Gemini extraction completed')
   if any(not local_fields.get(k) for k in labels):
    fields['manual_confirmation_required']=True
  else: fields['extraction_method']='Local PDF text'
  if fields['amount']:
   fields['amount']=str(Decimal(fields['amount'].replace(',','').strip()))
  if fields['date']: datetime.strptime(fields['date'],'%Y-%m-%d')
 except Exception as e:
  error='Extraction or validation failed ('+type(e).__name__+'). Manual verification required.'
  if isinstance(e,ValueError) and str(e).startswith('AI and local'): error=str(e)
  code=getattr(e,'code',None)
  if code in (400,401,403,404,429,500,502,503,504):
   detail={400:'Invalid API request',401:'Authentication failed',403:'API access denied',404:'Model unavailable',429:'API quota or rate limit exceeded',500:'Gemini server error',502:'Gemini gateway error',503:'Gemini temporarily unavailable',504:'Gemini request timed out'}[code]
   error=f'{detail} (HTTP {code}); retry after resolving the service issue.'
  elif isinstance(e,RuntimeError) and str(e)=='Gemini API key is not configured': error='AI extraction unavailable: service credentials not configured.'
  show('Extraction failed; no approval will be issued')
 show('3. Validated required fields and formats')
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  cutoff=reset_cutoff(c)
  decision='Needs review'; reason=error or ''
  if not reason and (not all(fields.get(k) for k in ['invoice','vendor','po','date','currency','amount']) or not Decimal(fields['amount']).is_finite() or Decimal(fields['amount'])<=0): reason='Missing or invalid required fields; manual verification needed.'
  if not reason:
   po=POS.get(fields['po']); show('4. Checked vendor and purchase order')
   dup=c.execute("SELECT 1 FROM runs WHERE lower(vendor)=lower(?) AND lower(invoice)=lower(?) AND decision='Approved' AND id>?",(fields['vendor'],fields['invoice'],cutoff)).fetchone()
   show('5. Checked approved invoice history for duplicates')
   if dup: decision='Rejected'; reason='Duplicate of an approved invoice.'
   elif not po: reason='Purchase order not found.'
   elif fields['vendor'].casefold()!=po['vendor'].casefold() or fields['currency'].upper()!=po['currency']: reason='Vendor or currency does not match purchase order.'
   else:
    used=sum((Decimal(r[0]) for r in c.execute("SELECT amount FROM runs WHERE po=? AND decision='Approved' AND id>?",(fields['po'],cutoff))),Decimal(0)); remaining=Decimal(po['amount'])-used; fields['remaining_before']=str(remaining)
    if Decimal(fields['amount'])>remaining: reason=f'Invoice exceeds remaining PO balance of INR {remaining}.'
    elif fields.get('manual_confirmation_required'): reason='AI extracted fields that could not be independently checked in PDF text. Confirm them manually before approval.'
    else: decision='Approved'; reason=f'All checks passed. Remaining PO balance after invoice: INR {remaining-Decimal(fields["amount"])}.'
  else: show('4–5. Matching skipped: extraction or validation incomplete')
  c.execute('INSERT INTO runs(timestamp,invoice,vendor,po,amount,decision,reason,fields) VALUES (?,?,?,?,?,?,?,?)',(datetime.now(timezone.utc).isoformat(),fields.get('invoice'),fields.get('vendor'),fields.get('po'),fields.get('amount'),decision,reason,json.dumps(fields)))
  c.commit()
 show('6. Decision saved to audit history'); return dict(decision=decision,reason=reason,fields=fields)
