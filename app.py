import streamlit as st
import altair as alt
from engine import process, history, POS
from pathlib import Path
from decimal import Decimal
import os, csv, io, zipfile
from batch import read_zip, validate_files, run_batch
st.set_page_config(page_title='Invoice IQ',page_icon='📄',layout='wide')
st.markdown('''<style>[data-testid="stMetric"] {border:1px solid #64748b55;border-radius:12px;padding:16px;} .stButton button {border-radius:8px;} </style>''',unsafe_allow_html=True)
st.title('Invoice IQ')
st.caption('Intelligent invoice verification, simplified.')
with st.sidebar:
 st.header('Workspace')
 st.caption('Synthetic procurement dataset · INR')
 st.caption('Powered by Gemini AI')
 if os.getenv('GEMINI_API_KEY'): st.success('API key configured (connection not verified)')
 else: st.warning('Gemini API key not configured.')
 st.caption('PDF is sent to Google Gemini. Use synthetic invoices only.')
 st.divider(); st.caption('Policy: exact vendor and currency match; no overbilling tolerance; partial invoices allowed; AI-only fields require manual confirmation.')
metrics=st.container()
run,batch_tab,dash,orders=st.tabs(['Process invoice','Batch processing','Run history & analytics','Purchase orders'])
with run:
 a,b=st.columns([1,1])
 with a:
  st.subheader('Submit an invoice')
  samples=Path(__file__).parent/'samples'
  f=st.file_uploader('Upload invoice PDF (10 MB, 20 pages max)',type=['pdf'])
  choice=st.selectbox('Or choose a demo invoice',['None']+[p.name for p in sorted(samples.glob('*.pdf'))])
  if f and choice!='None': st.caption('Uploaded file takes precedence over demo selection.')
  if choice!='None': st.download_button('Download sample',(samples/choice).read_bytes(),choice,'application/pdf')
  if st.button('Process invoice',type='primary',disabled=not f and choice=='None'):
   progress=st.status('Processing invoice…',expanded=True); stages=[]
   def show(msg):
    stages.append(msg); progress.write(msg)
   try:
    result=process(f.getvalue() if f else (samples/choice).read_bytes(),show,mode='ai')
    progress.update(label='Run complete: '+result['decision'],state='complete'); st.session_state['result']=result; st.session_state['stages']=stages
   except Exception:
    progress.update(label='Processing failed',state='error'); st.error('Processing failed. Check local setup and retry.'); st.session_state.pop('result',None)
 with b:
  st.subheader('Latest decision')
  r=st.session_state.get('result')
  if not r: st.info('Submit an invoice to see the decision and extracted fields here.')
  else:
   {'Approved':st.success,'Needs review':st.warning,'Rejected':st.error}[r['decision']](r['decision']+' — '+r['reason'])
   fields=r['fields']; st.caption('Extraction: '+str(fields.get('extraction_method','Not completed')))
   st.dataframe([{'Field':k,'Value':str(v) if v is not None else 'Missing'} for k,v in fields.items()],hide_index=True,use_container_width=True)
   with st.expander('Execution trace',expanded=True):
    for stage in st.session_state.get('stages',[]): st.write(stage)
with batch_tab:
 st.subheader('Batch invoice verification')
 st.caption('Upload multiple PDFs or a ZIP of an invoice folder. Up to 30 PDFs, 10 MB each, 50 MB combined. Invoices run sequentially; earlier approvals affect later PO balances.')
 source=st.radio('Batch input',['Multiple PDFs','ZIP folder'],horizontal=True)
 files=[]; ready=False
 try:
  if source=='Multiple PDFs':
   uploads=st.file_uploader('Select invoice PDFs',type=['pdf'],accept_multiple_files=True,key='batch_pdfs')
   if uploads: files=validate_files([(u.name,u.getvalue()) for u in uploads]); ready=True
  else:
   archive=st.file_uploader('Upload compressed invoice folder',type=['zip'],key='batch_zip')
   if archive: files=read_zip(archive.getvalue()); ready=True
 except (ValueError,zipfile.BadZipFile,RuntimeError,NotImplementedError) as e: st.error('Invalid batch or ZIP. '+str(e))
 if ready:
  st.write(f'{len(files)} invoices ready · {sum(len(b) for _,b in files)/1024/1024:.2f} MB')
  with st.expander('Processing order'):
   for i,(name,_) in enumerate(files,1): st.write(f'{i}. {name}')
 if st.button('Process batch',type='primary',disabled=not ready):
  bar=st.progress(0.0,text='Starting batch'); status=st.status('Processing batch',expanded=True)
  def start(i,name): status.write(f'Invoice {i}/{len(files)} — {name}')
  def stage(msg): status.write(msg)
  def done(i,row):
   status.write(row['Decision']+' — '+row['Reason']); bar.progress(i/len(files),text=f'{i}/{len(files)} processed')
  st.session_state['batch_results']=run_batch(files,'ai',start,stage,done)
  status.update(label='Batch complete',state='complete',expanded=False)
 results=st.session_state.get('batch_results',[])
 if results:
  st.subheader('Latest batch results')
  cols=st.columns(5)
  for col,label in zip(cols,['Total','Approved','Needs review','Rejected','Processing error']): col.metric(label,len(results) if label=='Total' else sum(r['Decision']==label for r in results))
  filt=st.selectbox('Filter batch results',['All','Approved','Needs review','Rejected','Processing error'])
  st.dataframe([r for r in results if filt=='All' or r['Decision']==filt],hide_index=True,use_container_width=True)
  buf=io.StringIO(); writer=csv.DictWriter(buf,fieldnames=list(results[0])); writer.writeheader()
  # Protect spreadsheet applications from formula injection in user-supplied fields.
  writer.writerows([{k:("'"+v if isinstance(v,str) and v.lstrip().startswith(('=','+','-','@')) else v) for k,v in r.items()} for r in results])
  st.download_button('Download batch report (CSV)',buf.getvalue(),'invoice_batch_report.csv','text/csv')
  st.caption('Batch results stay in this browser session; completed individual runs are also saved in the existing audit database.')
rows=history(); counts={s:sum(r['decision']==s for r in rows) for s in ['Approved','Needs review','Rejected']}
with metrics:
 cols=st.columns(4)
 for col,label,val in zip(cols,['Total runs',*counts],[len(rows),*counts.values()]): col.metric(label,val)
 st.divider()
with dash:
 st.subheader('Processing outcomes')
 if sum(counts.values()):
  chart_data=[{'Decision':k,'Runs':v,'Share':v/sum(counts.values())} for k,v in counts.items()]
  pie=alt.Chart(alt.Data(values=chart_data)).mark_arc(stroke='white',strokeWidth=1).encode(
   theta=alt.Theta('Runs:Q',stack=True),
   color=alt.Color('Decision:N',scale=alt.Scale(domain=['Approved','Needs review','Rejected'],range=['#16A34A','#F59E0B','#DC2626']),legend=alt.Legend(title='Decision',orient='bottom')),
   tooltip=[alt.Tooltip('Decision:N'),alt.Tooltip('Runs:Q'),alt.Tooltip('Share:Q',format='.1%')]
  ).properties(height=300)
  st.altair_chart(pie,use_container_width=True)
 else:
  st.info('No invoice runs yet. Process an invoice to see the outcome breakdown.')
 status=st.selectbox('Filter by decision',['All',*counts]); visible=[r for r in rows if status=='All' or r['decision']==status]
 st.dataframe([{k:v for k,v in r.items() if k!='fields'} for r in visible],hide_index=True,use_container_width=True)
 if visible:
  record=st.selectbox('Inspect audit record',visible,format_func=lambda r:f"Run #{r['id']} — {r['invoice'] or 'Unknown'} — {r['decision']}")
  st.write(record['reason']); st.json(record['fields'])
  buf=io.StringIO(); w=csv.DictWriter(buf,fieldnames=[k for k in visible[0] if k!='fields']); w.writeheader(); w.writerows([{k:v for k,v in r.items() if k!='fields'} for r in visible]); st.download_button('Export filtered audit log',buf.getvalue(),'audit.csv','text/csv')
with orders:
 st.subheader('Purchase order utilization')
 for po in POS.values():
  used=sum((Decimal(r['amount']) for r in rows if r['decision']=='Approved' and r['po']==po['po']),Decimal(0)); total=Decimal(po['amount']); remaining=total-used
  st.markdown(f"**{po['po']} · {po['vendor']}**")
  c1,c2,c3=st.columns(3); c1.metric('Authorized',f'₹{total:,.2f}'); c2.metric('Approved invoices',f'₹{used:,.2f}'); c3.metric('Remaining',f'₹{remaining:,.2f}')
  st.progress(max(0.,min(1.,float(used/total))))
 st.caption('Approved invoice amounts are reserved against the PO. No payment is executed.')
