"""Exercise the driver's actual guards and final IOVA cleanup in memory."""
from pathlib import Path
import subprocess,tempfile,sys
root=Path(sys.argv[1]) if len(sys.argv)>1 else Path(__file__).resolve().parents[2]
def part(p,a,b):
 s=(root/p).read_text();i=s.index(a);return s[i:s.index(b,i)]
txt=r"""
#include <stdlib.h>
#include <stdio.h>
#include <assert.h>
#include <stdbool.h>
#define NV_API_CALL
#define NV_FALSE 0
#define NV_TRUE 1
#define NV_LAB_LOST 3
#define NV_GET_NVL_FROM_NV_STATE(nv) ((nv)->linux_priv)
#define NV_STATE_PTR(nvl) ((nvl)->nv)
#define dev_name(n) "target"
#define pr_warn(...) (warnings++)
#define API_GPU_ATTACHED_SANITY_CHECK(g) ((g)->attached)
#define RMCFG_FEATURE_PLATFORM_GSP 0
#define NV_ASSERT(x) assert(x)
#define NV_PRINTF(...)
#define NV_OK 0
typedef int NvBool,NV_STATUS;
typedef unsigned long long NvU64;
typedef struct state nv_state_t;
typedef struct {int lab_uvm_loss,lab_stall_reported;nv_state_t *nv;} nv_linux_state_t;
struct state { nv_linux_state_t *linux_priv; };
typedef struct {int attached;void *pOsGpuInfo;} OBJGPU;
static int atomic_read(int *p){return *p;}
static int atomic_xchg(int *p,int n){int v=*p;*p=n;return v;}
static void atomic64_inc(int *p){++*p;}
int warnings,nv_lab_intr_skips;
"""
txt+=part('kernel-open/nvidia/nv.c','NvBool NV_API_CALL nv_lab_skip_lost_stall(void *os_info);','// The caller has a successful')
txt+=part('src/nvidia/src/kernel/gpu/intr/intr.c','static NvBool\n_labSkipDisconnectedStall','static NV_STATUS\n_intrServiceStallCommonCheckBegin')
txt+=r"""
typedef struct {int mappingCount;} OBJIOVASPACE;
typedef struct {int sub;} MD;
typedef MD *PMEMORY_DESCRIPTOR;
typedef struct map *PIOVAMAPPING;
struct map{
 MD *pPhysMemDesc;
 union {PIOVAMAPPING pChildren,pParent;} link;
 PIOVAMAPPING pNext; unsigned refcount; void *pOsData;
};
int removals,frees,unmaps;
static int memdescIsSubMemoryMemDesc(MD *m){return m->sub;}
static void memdescRemoveIommuMap(MD *m,PIOVAMAPPING p){assert(p->pPhysMemDesc==m);removals++;}
static void portMemFree(PIOVAMAPPING p){frees++;free(p);}
static void osIovaUnmap(PIOVAMAPPING p){assert(!p->pPhysMemDesc->sub&&p->pOsData);unmaps++;}
static OBJIOVASPACE *iovaspaceFromMapping(PIOVAMAPPING p){return NULL;}
static void iovaspaceReleaseMapping(OBJIOVASPACE *o,PIOVAMAPPING p){abort();}
static void iovaspaceDestroyMapping(OBJIOVASPACE *o,PIOVAMAPPING p){abort();}
"""
io='src/nvidia/src/kernel/mem_mgr/io_vaspace.c'
txt+=part(io,'static void _iovaspaceDestroyRootMapping(OBJIOVASPACE *,','static NV_STATUS\n_iovaspaceCreateMapping')
txt+=part(io,'static void\n_iovaspaceDestroyRootMapping','void\niovaspaceDestroyMapping_IMPL')
txt+=part(io,'void iovaMappingDestroy(PIOVAMAPPING pIovaMapping)','\n#endif //')
txt+=r"""
int main(void){
 nv_linux_state_t a={0},b={0}; nv_state_t na={&a},nb={&b};a.nv=&na;b.nv=&nb;
 OBJGPU target={0,&na},other={0,&nb};
 for(int loss=0;loss<=5;loss++){a.lab_uvm_loss=loss;target.attached=1;
 assert(!_labSkipDisconnectedStall(&target));target.attached=0;
 if(loss!=3)assert(!_labSkipDisconnectedStall(&target));}
 a.lab_uvm_loss=3;
 for(int i=0;i<158361;i++){assert(_labSkipDisconnectedStall(&target));assert(!_labSkipDisconnectedStall(&other));}
 assert(warnings==1&&nv_lab_intr_skips==158361&&b.lab_stall_reported==0);
 MD root={0},child={1};
 for(int order=0;order<3;order++){
   PIOVAMAPPING r=calloc(1,sizeof(*r)),c=calloc(1,sizeof(*c)),d=calloc(1,sizeof(*d));
   r->pPhysMemDesc=&root;r->pOsData=r;r->refcount=order==1?2:3;r->link.pChildren=c;
   c->pPhysMemDesc=d->pPhysMemDesc=&child;c->link.pParent=d->link.pParent=r;
   c->pNext=d;c->refcount=d->refcount=1;
   if(order==0)iovaMappingDestroy(r);
   if(order==1){iovaMappingDestroy(d);iovaMappingDestroy(c);}
   if(order==2){iovaMappingDestroy(c);iovaMappingDestroy(r);}
   assert(unmaps==order+1&&frees==3*(order+1)&&removals==frees);
 }
 struct map peer={.pPhysMemDesc=&root,.refcount=1};
 iovaMappingDestroy(&peer);assert(unmaps==3&&frees==9);
 puts("PASS 158361 lost-device polls, 1 log, sibling unchanged, 3 orphan root/child orders, peer untouched");
}
"""
with tempfile.TemporaryDirectory() as td:
 src=Path(td)/'a.c';src.write_text(txt)
 exe=Path(td)/'test'
 subprocess.run(['cc','-Wall','-Werror','-fsanitize=address,undefined',str(src),'-o',str(exe)],check=True)
 subprocess.run([str(exe)],check=True)
