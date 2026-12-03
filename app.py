import streamlit as st
from engine import process, history, POS
from pathlib import Path
import time
import os
st.set_page_config(page_title='InvoiceIQ',page_icon='📄',layout='wide')
st.title('InvoiceIQ | Accounts payable')
st.caption('PDF to decision · Review recommendations, not payment authorization')
metric_area=st.container()
st.divider()
a,b=st.columns([1,1]); samples=Path(__file__).parent/'samples'
with a:
 st.subheader('New invoice')
 mode=st.radio('Extraction method',['Gemini AI','Local PDF text'])
 if mode=='Gemini AI':
  st.caption('PDF is sent to Google Gemini. Use synthetic invoices only. AI-only fields require manual confirmation.')
  if not os.getenv('GEMINI_API_KEY'): st.warning('Gemini API key not configured in this terminal.')
 f=st.file_uploader('Upload invoice PDF',type=['pdf'])
 choice=st.selectbox('Or choose a demo invoice',['None']+[p.name for p in sorted(samples.glob('*.pdf'))])
 if choice!='None': st.download_button('Download selected sample',(samples/choice).read_bytes(),choice,'application/pdf')
 if st.button('Process invoice',type='primary',disabled=not f and choice=='None'):
  progress=st.status('Processing invoice…',expanded=True)
  def show(msg): progress.write(msg)
  try:
   result=process(f.getvalue() if f else (samples/choice).read_bytes(),show,mode="ai" if mode=="Gemini AI" else "local")
   progress.update(label=result['decision'],state='complete'); st.session_state['result']=result
  except Exception as e: progress.update(label='Processing failed',state='error'); st.error("Processing failed. Check local setup and try again.")
 if 'result' in st.session_state:
  r=st.session_state['result']; st.subheader(r['decision']); st.write(r['reason']); st.json(r['fields'])
with b:
 st.subheader('Purchase order master'); st.dataframe(list(POS.values()),hide_index=True)
 st.caption('Demo policy: exact vendor and currency match; no overbilling tolerance; partial invoices allowed.')
rows=history()
with metric_area:
 cols=st.columns(4)
 for col,label,val in zip(cols,['Total runs','Approved','Needs review','Rejected'],[len(rows)]+[sum(r['decision']==s for r in rows) for s in ['Approved','Needs review','Rejected']]): col.metric(label,val)
st.subheader('Run history'); st.dataframe([{k:v for k,v in r.items() if k!='fields'} for r in rows],hide_index=True)
if rows:
 import csv,io
 buf=io.StringIO(); w=csv.DictWriter(buf,fieldnames=[k for k in rows[0] if k!='fields']); w.writeheader(); w.writerows([{k:v for k,v in r.items() if k!='fields'} for r in rows]); st.download_button('Export audit log',buf.getvalue(),'audit.csv','text/csv')
