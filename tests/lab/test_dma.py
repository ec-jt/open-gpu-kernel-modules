"""Compile the pilot's real owner/map/unmap functions using counted DMA stubs."""
from pathlib import Path
import subprocess,tempfile,sys
source=Path(sys.argv[1]) if len(sys.argv)>1 else Path(__file__).resolve().parents[2]
code=(source/'kernel-open/nvidia/nv-dma.c').read_text()
def part(first,last):
 start=code.index(first)
 return code[start:code.index(last,start)]
assert code.count('get_device(dma_dev->dev)')==1 and code.count('put_device(owner);')==1
assert code.count('nv_dma_map_new(dma_dev, &dma_map);')==2
assert code.count('nv_dma_map_delete(dma_map, NV_TRUE);')==2
assert code.count('nv_dma_map_delete(dma_map, NV_FALSE);')==2
for call in ('dma_map_page_attrs','dma_unmap_page_attrs','dma_map_sg','dma_unmap_sg'):
 assert call+'(dma_map->dev,' in code
text=r"""
#include <assert.h>
#include <stdint.h>
#include <stdlib.h>
#include <stdio.h>
#define NV_API_CALL
#define NV_OK 0
#define NV_TRUE 1
#define NV_FALSE 0
#define NV_ERR_INVALID_ARGUMENT 11
#define NV_ERR_INVALID_STATE 12
#define NV_ERR_INVALID_REQUEST 13
#define NV_ERR_NOT_SUPPORTED 14
#define PAGE_SIZE 4096
#define NV_DMA_DEV_PRINTF(...)
typedef int NvBool,NV_STATUS;
typedef uint32_t NvU32;
typedef uint64_t NvU64;
struct list_head {int active;};
int live,nv_lab_dma_orphan;
#define spin_lock_irqsave(lock,flags) ((flags)=0)
#define spin_unlock_irqrestore(lock,flags) ((void)flags)
#define list_add(link,list) ((link)->active=1,live++)
#define list_del(link) (assert((link)->active), (link)->active=0,live--)
#define atomic64_inc_return(p) (++*(p))
struct device { int registered, refs, outstanding; };
struct page { int unused; };
struct sg_table { int unused; };
typedef struct {struct device *dev;} nv_dma_device_t;
typedef struct {struct list_head lab_link; NvU64 lab_seq;struct device *dev;struct page **pages;struct sg_table *import_sgt;
 NvU64 page_count, page_granularity;NvU32 cache_type;NvBool contiguous,bReadOnlyDeviceMap;
 struct {struct {NvU32 submap_count;}discontig;}mapping;} nv_dma_map_t;
int nv_lab_dma_acquired,nv_lab_dma_released,nv_lab_dma_detached,nv_lab_dma_rollback;
int failed_map,failed_alloc,failed_pin,balance;
void atomic64_inc(int *p){++*p;}
int device_is_registered(struct device *p){assert(p->refs>0);return p->registered;}
struct device *get_device(struct device *p){if(failed_pin)return NULL;assert(p->refs>0);p->refs++;return p;}
void put_device(struct device *p){assert(p->refs>0);p->refs--;assert(p->refs>=p->outstanding);}
int os_alloc_mem(void **p,size_t size){if(failed_alloc)return 9;*p=malloc(size);balance++;return 0;}
void os_free_mem(void *p){free(p);--balance;}
NvU64 get_num_physpages(void){return 100000;}
struct device *expected;
int nv_dma_map_contig(nv_dma_device_t *d,nv_dma_map_t *m,NvU64 *va){
 assert(m->dev==d->dev&&d->dev->refs>1);
 if(failed_map)return 10;
 m->dev->outstanding++;return 0;
}
void nv_dma_unmap_contig(nv_dma_map_t *m){
 assert(m->dev==expected && m->dev->refs>0 && m->dev->outstanding>0);
 m->dev->outstanding--;
}
#define nv_dma_map_scatterlist nv_dma_map_contig
#define nv_dma_unmap_scatterlist nv_dma_unmap_contig
"""
text+=part('static NV_STATUS nv_dma_map_new(', 'NV_STATUS   nv_create_dma_map_scatterlist')
text+=part('NV_STATUS NV_API_CALL nv_dma_map_sgt(', '/*\n * Wrappers used for DMA-remapping')
text+=part('NV_STATUS NV_API_CALL nv_dma_unmap_alloc\n', 'static NvBool nv_dma_use_map_resource')
text+=r"""
int main(void){
 struct device original={1,1,0},replacement={1,1,0};expected=&original;
 nv_dma_device_t orig={&original},other={&replacement};
 NvU64 va[2]={0};
 void *p=NULL,*q=NULL,*r=NULL;struct sg_table sgt;
 failed_alloc=1;assert(nv_dma_map_pages(&orig,1,va,0,0,4096,0,&p)==9);
 failed_alloc=0;failed_pin=1;assert(nv_dma_map_sgt(&orig,2,va,0,0,&q)==12);
 failed_pin=0;failed_map=1;
 assert(nv_dma_map_pages(&orig,1,va,0,0,4096,0,&p)==10);
 assert(nv_dma_map_pages(&orig,2,va,0,0,4096,0,&p)==10);
 assert(nv_dma_map_sgt(&orig,2,va,0,0,&q)==10);
 assert(!p&&!q&&balance==0&&original.refs==1);
 failed_map=0;
 os_alloc_mem(&p,sizeof(void*));os_alloc_mem(&r,2*sizeof(void*));q=&sgt;
 assert(!nv_dma_map_pages(&orig,1,va,0,0,4096,0,&p));
 assert(!nv_dma_map_pages(&orig,2,va,0,0,4096,0,&r));
 assert(!nv_dma_map_sgt(&orig,2,va,0,0,&q));
 assert(original.refs==4&&original.outstanding==3);
 assert(nv_dma_unmap_alloc(&orig,2,va,&p)==13&&original.refs==4);
 assert(!nv_dma_unmap_alloc(&orig,2,va,&r));
 original.registered=0;put_device(&original);
 assert(!nv_dma_unmap_alloc(&other,1,va,&p)&&original.refs==1);
 assert(!nv_dma_unmap_alloc(NULL,2,va,&q)&&original.refs==0);
 assert(!balance && replacement.refs==1&&original.outstanding==0);
 assert(live==0 && nv_lab_dma_orphan==1);assert(nv_lab_dma_acquired==6&&nv_lab_dma_released==6);
 assert(nv_lab_dma_rollback==3&&nv_lab_dma_detached==2);
 puts("PASS mapping failure, allocation failure, pin failure, size mismatch, normal SG, delayed page and imported SG, replacement and missing device, balanced references");
}
"""
with tempfile.TemporaryDirectory() as tmp:
 c=Path(tmp)/'t.c';c.write_text(text)
 exe=Path(tmp)/'test'
 subprocess.run(['cc','-Wall','-Werror','-fsanitize=address,undefined',str(c),'-o',str(exe)],check=True)
 subprocess.run([str(exe)],check=True)
