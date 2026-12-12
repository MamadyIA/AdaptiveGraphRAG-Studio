# Linux only: recovery reader for this specific frozen archive. Run without -O.
import struct,zipfile,io
from thrift.transport.TTransport import TMemoryBuffer
from thrift.protocol.TCompactProtocol import TCompactProtocol
from thrift.Thrift import TType

def val(p,t):
 if t==TType.STRUCT:
  p.readStructBegin(); d={}
  while True:
   _,tp,i=p.readFieldBegin()
   if tp==TType.STOP:break
   d[i]=val(p,tp);p.readFieldEnd()
  p.readStructEnd();return d
 if t==TType.LIST or t==TType.SET:
  q,n=(p.readListBegin() if t==TType.LIST else p.readSetBegin());r=[val(p,q) for _ in range(n)];(p.readListEnd() if t==TType.LIST else p.readSetEnd());return r
 if t==TType.MAP:
  k,v,n=p.readMapBegin();r={val(p,k):val(p,v) for _ in range(n)};p.readMapEnd();return r
 return {TType.BOOL:p.readBool,TType.BYTE:p.readByte,TType.I16:p.readI16,TType.I32:p.readI32,TType.I64:p.readI64,TType.DOUBLE:p.readDouble,TType.STRING:p.readBinary}[t]()
def read(b):
 tr=TMemoryBuffer(b);d=val(TCompactProtocol(tr),TType.STRUCT);return d,tr.cstringio_buf.tell()

import argparse
parser=argparse.ArgumentParser(description="Read the original frozen Snappy Parquet archive")
parser.add_argument("archive")
parser.add_argument("output")
args=parser.parse_args()
if not __debug__: raise RuntimeError("Assertions required")
import ctypes, json, hashlib
z=zipfile.ZipFile(args.archive);b=z.read(next(n for n in z.namelist() if n.endswith('/chunks.parquet')));assert b[:4]==b[-4:]==b'PAR1';n=struct.unpack('<I',b[-8:-4])[0];meta,_=read(b[-8-n:-8]);assert len(meta[4])==1 and meta[3]==4319
lib=ctypes.CDLL('libsnappy.so.1');lib.snappy_uncompress.argtypes=[ctypes.c_char_p,ctypes.c_size_t,ctypes.c_void_p,ctypes.POINTER(ctypes.c_size_t)];lib.snappy_uncompress.restype=ctypes.c_int
def unpack_page(offset):
 h,hl=read(b[offset:offset+16384]);v=b[offset+hl:offset+hl+h[3]];out=ctypes.create_string_buffer(h[2]);size=ctypes.c_size_t(h[2]);assert lib.snappy_uncompress(v,len(v),out,ctypes.byref(size))==0 and size.value==h[2];return h,out.raw,offset+hl+h[3]
def varint(v,i):
 x=0;k=0
 while True:
  byte=v[i];i+=1;x|=(byte&127)<<k
  if byte<128:return x,i
  k+=7

def hybrid(v,width,n):
 i=0;out=[]
 while len(out)<n:
  header,i=varint(v,i);assert header>0
  if header&1:
   count=(header>>1)*8;length=(header>>1)*width;packed=int.from_bytes(v[i:i+length],'little');i+=length;out.extend((packed>>(j*width))&((1<<width)-1) for j in range(count))
  else:
   length=(width+7)//8;x=int.from_bytes(v[i:i+length],'little');i+=length;out.extend([x]*(header>>1))
 assert len(out)-n<8 and i==len(v);return out[:n]
def plain(v,t,n):
 if t==2:
  assert len(v)==8*n;return list(struct.unpack('<'+'q'*n,v))
 assert t==6;out=[];i=0
 for j in range(n):
  size=struct.unpack_from('<I',v,i)[0];i+=4;out.append(v[i:i+size].decode('utf-8'));i+=size
 assert i==len(v);return out
cols={}
for c in meta[4][0][1]:
 m=c[3];assert m[4]==1 and m[5]==4319 and m[1] in (2,6);name=m[3][0].decode();h,v,off=unpack_page(m[11]);assert h[1]==2 and h[7][2]==0 and off==m[9];d=plain(v,m[1],h[7][1]);out=[]
 while off<m[11]+m[7]:
  h,v,off=unpack_page(off);assert h[1]==0 and h[5][3]==3 and h[5][4]==3;num=h[5][1];size=struct.unpack_from('<I',v)[0];assert hybrid(v[4:4+size],1,num)==[1]*num;v=v[4+size:]
  if h[5][2]==8:out.extend(d[i] for i in hybrid(v[1:],v[0],num))
  else:assert h[5][2]==0;out.extend(plain(v,m[1],num))
 assert off==m[11]+m[7] and len(out)==4319;cols[name]=out
rows=[dict(zip(cols,values)) for values in zip(*cols.values())];byid={r['chunk_id']:r for r in rows};assert len(byid)==4319
records=[r for n in z.namelist() if '/shards/batch_' in n and n.endswith('.json') for r in json.loads(z.read(n))['records']];assert set(byid)=={r['chunk_id'] for r in records}
counts=[0,0];errors=[]
for r in records:
 t=byid[r['chunk_id']]['text'];assert r['domain']==byid[r['chunk_id']]['domain'] and r['source']==byid[r['chunk_id']]['source'];assert len(t)==byid[r['chunk_id']]['end_char']-byid[r['chunk_id']]['start_char']
 for i,m in enumerate(r['mentions']):
  counts[0]+=1
  if t[m['start_char']:m['end_char']]!=m['entity']:errors.append((r['chunk_id'],'mention',i))
 for i,m in enumerate(r['relations']):
  counts[1]+=1
  if t[m['start_char']:m['end_char']]!=m['evidence']:errors.append((r['chunk_id'],'relation',i))
contexts=0
for n in z.namelist():
 if n.endswith('/contexts.json'):
  for c in json.loads(z.read(n)):
   for s in c['sources']:
    assert s['text']==byid[s['chunk_id']]['text'];contexts+=1
print('corpus',len(rows),'offset checks',counts,'errors',len(errors),errors[:4],'context matches',contexts,'parquet sha',hashlib.sha256(b).hexdigest());assert not errors
open(args.output,'w',encoding='utf-8').write(json.dumps(rows,ensure_ascii=False))
