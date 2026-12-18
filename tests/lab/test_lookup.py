"""Compile the RM unmap function with a missing GPU or replacement GPU."""
from pathlib import Path
import subprocess,sys,tempfile
root=Path(sys.argv[1]) if len(sys.argv)>1 else Path(__file__).resolve().parents[2]
src=(root/'src/nvidia/arch/nvalloc/unix/src/os.c').read_text()
a=src.index('void\nosIovaUnmap\n')
b=src.index('\n}',a)+2
txt=r"""
#include <assert.h>
#include <stdio.h>
#define NV_PRINTF(...)
#define NV_ASSERT assert
#define MEMDESC_FLAGS_PEER_IO_MEM 1
#define MEMDESC_FLAGS_EXT_PAGE_ARRAY_MEM 2
#define MEMDESC_FLAGS_GUEST_ALLOCATED 4
#define NV_RM_PAGE_SIZE 4096
#define os_page_size 4096
#define NV_RM_PAGES_TO_OS_PAGES(n) (n)
#define IS_DISCONTIG_AND_DYNGRAN_ENABLED(md) 0
#define NV_GET_NV_STATE(g) (g)
#define NV_OK 0
#define AT_CPU 0
#define memdescGetFlag(md,f) ((md)->flags&(f))
#define memdescIsCarveoutMemory(md) 0
#define memdescGetContiguity(md,t) 1
#define RmDeflateRmToOsPageArray(a,b)
#define RmInflateOsToRmPageArray(a,b)
#define skipIovaMappingForTegra(m,nv) 0
typedef int NV_STATUS,NvBool;
typedef unsigned long long NvU64;
typedef struct {int *dma_dev;} OBJGPU,nv_state_t;
typedef struct {int flags;NvU64 PageCount,pageArrayGranularity;} MD;
typedef struct {int iovaspaceId;MD *pPhysMemDesc;void *pOsData;NvU64 iovaArray[1];} M,*PIOVAMAPPING;
static int mmio,peer,normal,absent,token;
static OBJGPU *gpu;
static OBJGPU *gpumgrGetGpuFromId(int i){return gpu;}
static void nv_dma_unmap_mmio(int *dev,NvU64 count,NvU64 va){assert(dev);mmio++;}
static void nv_dma_unmap_peer(int *dev,NvU64 count,NvU64 va){assert(dev);peer++;}
static int nv_dma_unmap_alloc(int *dev,NvU64 count,NvU64 *va,void **priv){
 assert(count==2&&*priv==&token);if(dev)normal++;else absent++;return 0;}
"""+src[a:b]+r"""
int main(void){
 MD md={0,2,4096}; M rec={1,&md,&token,{0}};
 osIovaUnmap(NULL);osIovaUnmap(&rec);osIovaUnmap(&rec);
 assert(absent==1&&!rec.pOsData&&!mmio&&!peer);
 rec.pOsData=&token;md.flags=1;osIovaUnmap(&rec);
 md.flags=4;osIovaUnmap(&rec);assert(absent==1&&!mmio&&!peer&&rec.pOsData);
 OBJGPU replacement={&token};gpu=&replacement;md.flags=0;
 osIovaUnmap(&rec);assert(normal==1&&rec.pOsData==NULL);
 osIovaUnmap(&rec);md.flags=1;osIovaUnmap(&rec);
 assert(absent==1&&normal==1&&peer==1&&mmio==1);
 puts("PASS allocation unmap once without a GPU, no missing-device peer/MMIO unmap, guest skipped, normal dispatch intact");
}
"""
with tempfile.TemporaryDirectory() as d:
 c=Path(d)/'t.c';c.write_text(txt)
 exe=Path(d)/'check'
 subprocess.run(['cc','-Wall','-Werror','-fsanitize=address,undefined',str(c),'-o',str(exe)],check=True)
 subprocess.run([str(exe)],check=True)
