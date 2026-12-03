"""Bounded batch input and sequential processing using the existing engine."""
import io
import re
import zipfile
from pathlib import PurePosixPath
from engine import process
MAX_FILES=30
MAX_FILE=10*1024*1024
MAX_BATCH=50*1024*1024

def natural_key(name):
    return tuple((1,int(x)) if x.isdigit() else (0,x.casefold()) for x in re.split(r"(\d+)",name))

def read_zip(data):
    if len(data)>MAX_BATCH: raise ValueError('ZIP exceeds 50 MB.')
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        entries=[i for i in z.infolist() if not i.is_dir() and i.filename.lower().endswith('.pdf') and not i.filename.startswith('__MACOSX/')]
        if not entries: raise ValueError('No PDFs found in ZIP.')
        if len(entries)>MAX_FILES or sum(i.file_size for i in entries)>MAX_BATCH or any(i.file_size>MAX_FILE for i in entries):
            raise ValueError('Limit: 30 PDFs, 10 MB each, 50 MB combined.')
        # Read in memory; never extract paths to disk.
        return [(i.filename,z.read(i)) for i in sorted(entries,key=lambda i:natural_key(i.filename))]

def validate_files(files):
    if not files or len(files)>MAX_FILES or sum(len(b) for _,b in files)>MAX_BATCH or any(len(b)>MAX_FILE for _,b in files):
        raise ValueError('Limit: 1–30 PDFs, 10 MB each, 50 MB combined.')
    return files

def run_batch(files,mode='local',on_start=lambda i,n:None,on_stage=lambda msg:None,on_done=lambda i,r:None):
    validate_files(files)
    results=[]
    for i,(name,data) in enumerate(files,1):
        on_start(i,name)
        try:
            r=process(data,on_stage,mode=mode)
            f=r['fields']; row={'File':name,'Invoice':f.get('invoice'),'Vendor':f.get('vendor'),'PO':f.get('po'),'Amount':f.get('amount'),'Decision':r['decision'],'Reason':r['reason'],'Extraction':f.get('extraction_method')}
        except Exception:
            row={'File':name,'Invoice':None,'Vendor':None,'PO':None,'Amount':None,'Decision':'Processing error','Reason':'Unexpected processing failure; check run history before retrying.','Extraction':None}
        results.append(row); on_done(i,row)
    return results


def collect_uploads(uploads):
    files=[]
    for name,data in uploads:
        if name.lower().endswith('.zip'):
            files.extend((name+'/'+n,b) for n,b in read_zip(data))
        elif name.lower().endswith('.pdf'):
            files.append((name,data))
        else:
            raise ValueError('Only PDF and ZIP files are supported.')
        validate_files(files)
    return sorted(validate_files(files),key=lambda item:natural_key(item[0]))
