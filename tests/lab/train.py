"""Single CUDA context. No reinitialization or reconnect on error."""
import ctypes as ct
import gzip,json, os, sys, time
from pathlib import Path
base=Path(__file__).resolve().parent
if len(sys.argv)!=3:raise SystemExit('usage: train.py GPU-UUID PCI-BDF')
uid,bdf=sys.argv[1:]
assert os.environ['CUDA_VISIBLE_DEVICES']==uid and uid.startswith('GPU-') and ',' not in uid
os.environ.update(CUDA_DEVICE_MAX_CONNECTIONS='1',CUDA_DEVICE_MAX_COPY_CONNECTIONS='1',CUDA_MODULE_LOADING='LAZY',CUDA_CACHE_DISABLE='1')
if not __debug__:
 raise SystemExit('Use Python without optimization to keep all validation checks')
ctx=ct.c_void_p()
copies=0
worst=0.0
def log(tag,**values):
 print(json.dumps(dict(pid=os.getpid(),stamp=time.monotonic(),utc=time.time(),uuid=uid,bdf=bdf,
       context=ctx.value,copies=copies,worst=worst,tag=tag,**values)),flush=True)
lib=ct.CDLL('libcuda.so.1')
def cu(name,*a):
 code=getattr(lib,name)(*a)
 if code:raise RuntimeError((name,code))
try:
 cu('cuInit',0)
 n=ct.c_int()
 cu('cuDeviceGetCount',ct.byref(n))
 assert n.value==1,n.value
 dev=ct.c_int()
 cu('cuDeviceGetByPCIBusId',ct.byref(dev),bdf.encode())
 uuid=ct.create_string_buffer(16)
 cu('cuDeviceGetUuid_v2',uuid,dev)
 assert uuid.raw.hex()==uid[4:].replace('-','')
 cu('cuCtxCreate_v2',ct.byref(ctx),0,dev)
 size=256*1024
 src=ct.create_string_buffer(bytes(range(256))*1024,size)
 dst=ct.create_string_buffer(size)
 ptr=ct.c_uint64()
 sz=ct.c_size_t(size)
 cu('cuMemAlloc_v2',ct.byref(ptr),sz)
 a,b=ct.cast(src,ct.c_void_p),ct.cast(dst,ct.c_void_p)
 def payload(part):
  files=[base/'mnist'/(n+'-'+part+'.gz') for n in ('train','t10k')]
  return b''.join(gzip.decompress(f.read_bytes())[16 if part.startswith('images') else 8:] for f in files)
 images=payload('images-idx3-ubyte')
 labels=payload('labels-idx1-ubyte')
 assert len(images)==784*70000 and len(labels)==70000 and max(labels)==9
 model=ct.CDLL(str(base/'classifier.so'))
 def nn(op,*args):
  rc=getattr(model,op)(*args)
  if rc:raise RuntimeError((op,rc))
 nn('start_model',labels)
 metrics=(ct.c_int*2)()
 last=time.monotonic()
 while copies<32:
  tick=time.monotonic()
  nn('epoch',images,copies,int(uid[4:7],16),metrics)
  assert metrics[1]==0 and 8100<=metrics[0]<=10000,tuple(metrics)
  if copies%16>=8:assert metrics[0]>=9300,tuple(metrics)
  current=ct.c_void_p()
  cu('cuCtxGetCurrent',ct.byref(current))
  assert current.value==ctx.value
  ct.c_uint64.from_buffer(src).value=copies+1
  cu('cuMemcpyHtoD_v2',ptr,a,sz)
  cu('cuMemcpyDtoH_v2',b,ptr,sz)
  assert src.raw==dst.raw
  copies+=1
  now=time.monotonic()
  worst=max(worst,now-last)
  last=now
  log('ok',correct=metrics[0],epoch=(copies-1)%16+1,seconds=now-tick)
  time.sleep(.12)
 nn('end_model')
 cu('cuMemFree_v2',ptr)
 cu('cuCtxDestroy_v2',ctx)
 log('closed')
except BaseException as exc:
 log('failed',error=str(exc))
 os._exit(1)
