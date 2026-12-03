import streamlit as st
import altair as alt
from engine import process, history, POS
from pathlib import Path
from decimal import Decimal
import os, csv, io, zipfile
from batch import collect_uploads, run_batch, natural_key
from reports import excel_report, csv_report
st.set_page_config(page_title='Invoice IQ',page_icon='📄',layout='wide')
st.markdown('''<style>[data-testid="stMetric"] {border:1px solid #64748b55;border-radius:12px;padding:16px;} .stButton button {border-radius:8px;} </style>''',unsafe_allow_html=True)
st.title('Invoice IQ')
st.caption('Intelligent invoice verification, simplified.')
with st.sidebar:
 st.header('Workspace')
 st.caption('Procurement workspace · INR')
 st.caption('Powered by Gemini AI')
 st.caption('PDF is sent to Google Gemini.')
 st.divider(); st.caption('Policy: exact vendor and currency match; no overbilling tolerance; partial invoices allowed; AI-only fields require manual confirmation.')
metrics=st.container()
run,dash,orders=st.tabs(['Process invoices','Run history & analytics','Purchase orders'])
with run:
 st.subheader('Upload invoices')
 st.caption('One PDF, multiple PDFs, or a ZIP of an invoice folder. Up to 30 invoices, 10 MB each, 50 MB combined. Documents are processed in filename order.')
 uploads=st.file_uploader('Upload PDF or ZIP files',type=['pdf','zip'],accept_multiple_files=True)
 samples=Path(__file__).parent/'samples'
 choices=st.multiselect('Or select demo invoices',sorted([p.name for p in samples.glob('*.pdf')],key=natural_key),disabled=bool(uploads))
 files=[]
 try:
  if uploads: files=collect_uploads([(u.name,u.getvalue()) for u in uploads])
  elif choices: files=collect_uploads([(n,(samples/n).read_bytes()) for n in choices])
 except (ValueError,zipfile.BadZipFile,RuntimeError,NotImplementedError) as e: st.error('Invalid input: '+str(e))
 if files:
  st.write(f'{len(files)} invoice(s) ready')
  with st.expander('Processing order'):
   for i,(name,_) in enumerate(files,1): st.write(f'{i}. {name}')
 if st.button('Process invoices',type='primary',disabled=not files):
  bar=st.progress(0.0,text='Starting'); status=st.status('Processing invoices',expanded=True); traces={}
  current=[0]
  def start(i,name):
   current[0]=i; traces[i]=[]; status.write(f'Invoice {i}/{len(files)} — {name}')
  def stage(msg):
   traces[current[0]].append(msg); status.write(msg)
  def done(i,row):
   status.write(row['Decision']+' — '+row['Reason']); bar.progress(i/len(files),text=f'{i}/{len(files)} processed')
  st.session_state['batch_results']=run_batch(files,'ai',start,stage,done)
  st.session_state['traces']=traces
  status.update(label='Processing complete',state='complete',expanded=False)
 results=st.session_state.get('batch_results',[])
 if results:
  st.subheader('Latest results')
  cols=st.columns(5)
  for col,label in zip(cols,['Total','Approved','Needs review','Rejected','Processing error']): col.metric(label,len(results) if label=='Total' else sum(r['Decision']==label for r in results))
  filt=st.selectbox('Filter results',['All','Approved','Needs review','Rejected','Processing error'])
  st.dataframe([r for r in results if filt=='All' or r['Decision']==filt],hide_index=True,use_container_width=True)
  i=st.selectbox('Inspect invoice',list(range(len(results))),format_func=lambda i: f"{results[i]['File']} — {results[i]['Decision']}")
  r=results[i]; st.write(r['Reason']); st.json(r)
  with st.expander('Execution trace'):
   for msg in st.session_state.get('traces',{}).get(i+1,[]): st.write(msg)
  c1,c2=st.columns(2)
  c1.download_button('Download report (CSV)',csv_report(results),'invoice_batch_report.csv','text/csv')
  c2.download_button('Download report (Excel)',excel_report(results),'invoice_batch_report.xlsx','application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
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
