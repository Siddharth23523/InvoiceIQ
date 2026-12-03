import streamlit as st
import altair as alt
import pandas as pd
from engine import process, history, POS, reset_demo
from pathlib import Path
from decimal import Decimal
import os, csv, io, zipfile
from batch import collect_uploads, run_batch, natural_key
from reports import excel_report, csv_report
st.set_page_config(page_title='Invoice IQ',page_icon='📄',layout='wide')
st.markdown('''<style>[data-testid="stMetric"] {border:1px solid #64748b55;border-radius:12px;padding:16px;} .stButton button {border-radius:8px;} </style>''',unsafe_allow_html=True)
st.title('Invoice IQ')
st.caption('Intelligent invoice verification, simplified.')
metrics=st.container()
with metrics:
 st.caption('Current run')
 metric_slots=[col.empty() for col in st.columns(5)]
 st.divider()
labels=['Total','Approved','Needs review','Rejected','Processing error']
STATUS_COLORS={'Approved':('#15803D','#DCFCE7'), 'Needs review':('#854D0E','#FEF08A'), 'Rejected':('#B91C1C','#FEE2E2'), 'Processing error':('#475569','#E2E8F0')}
def decision_style(value):
 color,bg=STATUS_COLORS.get(value,('inherit','transparent'))
 return f'color: {color}; background-color: {bg}; font-weight: bold;'
def styled_records(records,column):
 frame=pd.DataFrame(records)
 if column not in frame.columns: return frame
 return frame.style.map(decision_style,subset=[column]) if hasattr(frame.style,'map') else frame.style.applymap(decision_style,subset=[column])
def decision_badge(value):
 if value=='Approved': st.success(value)
 elif value=='Rejected': st.error(value)
 elif value=='Needs review': st.warning(value)
 else: st.info(value)
def run_counts(results):
 return [len(results)]+[sum(r['Decision']==label for r in results) for label in labels[1:]]
def show_metrics(results):
 for slot,label,value in zip(metric_slots,labels,run_counts(results)):
  if label not in STATUS_COLORS: slot.metric(label,value)
  else:
   color,bg=STATUS_COLORS[label]
   slot.markdown(f'<div style="border:1px solid {color}40;background:{bg};color:{color};border-radius:12px;padding:16px;"><div style="font-size:14px;font-weight:600;">{label}</div><div style="font-size:32px;font-weight:600;line-height:1.6;">{value}</div></div>',unsafe_allow_html=True)
show_metrics(st.session_state.get('batch_results',[]))
run,dash,orders=st.tabs(['Process invoices','Run history & analytics','Purchase orders'])
def clear_uploads():
 st.session_state['upload_generation'] = st.session_state.get('upload_generation', 0) + 1
 st.session_state['demo_choices'] = []

with run:
 heading, clear = st.columns([8, 1], vertical_alignment='center')
 with heading:
  st.subheader('Upload invoices')
 with clear:
  st.button('✕', key='clear_uploads', help='Remove all uploaded files and selected demo invoices', on_click=clear_uploads, use_container_width=True)
 st.caption('Drag and drop files into the box below, or click Browse files. One PDF, multiple PDFs, or a ZIP of an invoice folder. Up to 30 invoices, 10 MB each, 50 MB combined. Documents are processed in filename order.')
 st.caption('Uploaded PDFs are sent to Google Gemini for extraction.')
 uploads=st.file_uploader('Drag and drop PDF or ZIP files',type=['pdf','zip'],accept_multiple_files=True,key=f"invoice_upload_{st.session_state.get('upload_generation',0)}")
 samples=Path(__file__).parent/'samples'
 choices=st.multiselect('Or select demo invoices',sorted([p.name for p in samples.glob('*.pdf')],key=natural_key),disabled=bool(uploads),key='demo_choices')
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
  st.session_state['batch_results']=[]
  st.session_state['traces']={}
  show_metrics([])
  live_results=[]
  current=[0]
  def start(i,name):
   current[0]=i; traces[i]=[]; status.write(f'Invoice {i}/{len(files)} — {name}')
  def stage(msg):
   traces[current[0]].append(msg); status.write(msg)
  def done(i,row):
   live_results.append(row); show_metrics(live_results)
   status.write(row['Decision']+' — '+row['Reason']); bar.progress(i/len(files),text=f'{i}/{len(files)} processed')
  st.session_state['batch_results']=run_batch(files,'ai',start,stage,done)
  st.session_state['traces']=traces
  status.update(label='Processing complete',state='complete',expanded=False)
 results=st.session_state.get('batch_results',[])
 if results:
  st.subheader('Latest results')
  filt=st.selectbox('Filter results',['All','Approved','Needs review','Rejected','Processing error'])
  st.dataframe(styled_records([r for r in results if filt=='All' or r['Decision']==filt],'Decision'),hide_index=True,use_container_width=True)
  i=st.selectbox('Inspect invoice',list(range(len(results))),format_func=lambda i: f"{results[i]['File']} — {results[i]['Decision']}")
  r=results[i]; decision_badge(r['Decision']); st.write(r['Reason']); st.json(r)
  with st.expander('Execution trace'):
   for msg in st.session_state.get('traces',{}).get(i+1,[]): st.write(msg)
  c1,c2=st.columns(2)
  c1.download_button('Download report (CSV)',csv_report(results),'invoice_batch_report.csv','text/csv')
  c2.download_button('Download report (Excel)',excel_report(results),'invoice_batch_report.xlsx','application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
rows=history()
counts=dict(zip(labels[1:],run_counts(results)[1:]))
with dash:
 st.subheader('Current run — processing outcomes')
 if sum(counts.values()):
  chart_total=sum(counts.values())
  chart_data=[{'Decision':k,'Runs':v,'Share':v/chart_total,'Order':i,
               'Label':f'{v} ({v/chart_total:.1%})'}
              for i,(k,v) in enumerate(counts.items()) if v]
  base=alt.Chart(alt.Data(values=chart_data)).encode(
   theta=alt.Theta('Runs:Q',stack=True),
   order=alt.Order('Order:Q',sort='ascending')
  )
  pie=base.mark_arc(stroke='white',strokeWidth=1,outerRadius=130).encode(
   color=alt.Color('Decision:N',scale=alt.Scale(domain=labels[1:],range=['#16A34A','#EAB308','#DC2626','#64748B']),legend=alt.Legend(title='Decision',orient='bottom')),
   tooltip=[alt.Tooltip('Decision:N'),alt.Tooltip('Runs:Q'),alt.Tooltip('Share:Q',format='.1%')]
  )
  text=base.mark_text(radius=87,fontSize=13,fontWeight='bold',color='#111827',stroke='white',strokeWidth=0.3).encode(text='Label:N')
  st.altair_chart((pie+text).properties(height=330),use_container_width=True)
  st.caption(' · '.join(f'{k}: {v} ({v/chart_total:.1%})' for k,v in counts.items()))
 else:
  st.info('No invoices processed in this session yet.')
 st.subheader('Historical audit records')
 st.caption('Past runs are retained for audit. Only current demo-cycle approvals affect duplicate detection and PO balances; archived records are excluded.')
 status=st.selectbox('Filter by decision',['All',*counts]); visible=[r for r in rows if status=='All' or r['decision']==status]
 st.dataframe(styled_records([{k:v for k,v in r.items() if k!='fields'} for r in visible],'decision'),hide_index=True,use_container_width=True)
 if visible:
  record=st.selectbox('Inspect audit record',visible,format_func=lambda r:f"Run #{r['id']} — {r['invoice'] or 'Unknown'} — {r['decision']}")
  decision_badge(record['decision']); st.write(record['reason']); st.json(record['fields'])
  buf=io.StringIO(); w=csv.DictWriter(buf,fieldnames=[k for k in visible[0] if k!='fields']); w.writeheader(); w.writerows([{k:v for k,v in r.items() if k!='fields'} for r in visible]); st.download_button('Export filtered audit log',buf.getvalue(),'audit.csv','text/csv')
with orders:
 st.subheader('Purchase order utilization')
 st.caption('Sorted by utilization: least used first, fully exhausted last.')
 with st.expander('Reset demo balances'):
  st.warning('Demo only: resets ALL purchase orders to 0% utilization and starts fresh duplicate checks for everyone using this shared app. Previous audit records are retained as archived. Do not use with real financial records or while another batch is processing.')
  confirmed=st.checkbox('I confirm that I want to reset all demo purchase orders and duplicate checks.',key='confirm_demo_reset')
  if st.button('Reset all PO balances',type='primary',disabled=not confirmed):
   reset_demo()
   st.session_state['batch_results']=[]
   st.session_state['traces']={}
   st.session_state['demo_reset_notice']=True
   st.rerun()
 if st.session_state.pop('demo_reset_notice',False): st.success('All demo PO balances restored. Previous audit records are archived.')
 query=st.text_input('Search purchase orders',placeholder='Enter PO number or supplier name',key='po_search').strip().casefold()
 po_rows=[]
 for po in POS.values():
  used=sum((Decimal(r['amount']) for r in rows if r['decision']=='Approved' and r['demo_cycle']=='Current' and r['po']==po['po']),Decimal(0))
  total=Decimal(po['amount']); remaining=total-used
  utilization=used/total if total>0 else Decimal(1)
  po_rows.append((utilization,po,used,total,remaining))
 po_rows.sort(key=lambda item:(item[0],item[1]['po']))
 visible_pos=[item for item in po_rows if not query or query in item[1]['po'].casefold() or query in item[1]['vendor'].casefold()]
 st.caption(f'{len(visible_pos)} of {len(po_rows)} purchase orders')
 if not visible_pos: st.info('No purchase orders match your search.')
 for utilization,po,used,total,remaining in visible_pos:
  st.markdown(f"**{po['po']} · {po['vendor']}**")
  c1,c2,c3=st.columns(3); c1.metric('Authorized',f'₹{total:,.2f}'); c2.metric('Approved invoices',f'₹{used:,.2f}'); c3.metric('Remaining',f'₹{remaining:,.2f}')
  st.progress(max(0.,min(1.,float(utilization))),text=f'{utilization:.1%} utilized'+(' · Exhausted' if remaining<=0 else ''))
 st.caption('Approved invoice amounts are reserved against the PO. No payment is executed.')
