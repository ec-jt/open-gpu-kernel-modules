#!/usr/bin/env python3
"""Run offline checks on a patched NVIDIA source tree. Does not open a GPU."""
from pathlib import Path
import os
import subprocess
import sys
import tempfile

root = Path(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).resolve().parents[2]).resolve()
kernel = root / 'kernel-open'
uvm = kernel / 'nvidia-uvm'
rm = (root / 'src/nvidia/src/kernel/gpu/rc/kernel_rc_notification.c').read_text()
rm = rm[rm.index('NV_STATUS krcErrorSetNotifier_IMPL'):]
gpu = (uvm / 'uvm_gpu.c').read_text()
channel = (uvm / 'uvm_channel.c').read_text()
va = (uvm / 'uvm_va_space.c').read_text()
common = (uvm / 'uvm_common.c').read_text()


def cut(s, start, stop):
    i = s.index(start)
    return s[i:s.index(stop, i)]


def function(s, start):
    return cut(s, start, '\n}') + '\n}\n'


def ordered(s, *strings):
    for token in strings:
        s = s[s.index(token) + len(token):]


ordered((kernel / 'nvidia/nv.c').read_text(), 'nvUvmInterfaceLabLossState(', 'nvl->nv_state.is_external_gpu', 'return NULL;', 'return &nvl->lab_uvm_loss;')
assert 'lab_pair_excluded' not in gpu
ordered(gpu, 'static NV_STATUS parent_peers_discover_static_link(', 'nv_lab_lost(other_parent_gpu->lab_loss)', 'continue;', 'status = parent_peers_init(')
ordered(gpu, 'nv_lab_pair_open(parent_gpu0->lab_loss', 'create_parent_p2p_object(parent_gpu0', 'link_type != UVM_GPU_LINK_PCIE_BAR1', 'nv_lab_share(parent_gpu0->lab_loss)')
ordered(gpu, 'draining peer handles', 'parent_peers_destroy_static_link(parent_gpu)', 'peer teardown', 'if (!empty)')
ordered(channel, 'nv_lab_pair_open(manager->gpu->parent->lab_loss', 'return NV_ERR_GPU_IS_LOST;')
ordered(rm, 'if (pKernelChannel->bUvmOwned)', 'nv_lab_uvm_contain_lost_channel(',
        'krcErrorWriteNotifier_HAL(', '0xffff /* notifierStatus */', 'if (bLabLocal && status != NV_OK)')
ordered(va, 'NV_STATUS uvm_va_space_register_gpu(', 'uvm_va_space_down_write(va_space)',
        'nv_lab_va_hold(domain)', 'uvm_hmm_is_enabled(va_space)',
        'uvm_processor_mask_set(&va_space->registered_gpus, gpu->id)')
ordered(va, 'nv_lab_va_put(lab_release)', 'uvm_gpu_release_locked(gpu)')
ordered(gpu, 'nv_lab_disarm(parent_gpu->lab_loss)', 'parent_gpu->pci_dev = NULL;',
        'nvUvmInterfaceUnregisterGpu(')
ordered(gpu, 'nvUvmInterfaceRegisterGpu(gpu_uuid, &gpu_platform_info)',
        'nv_lab_lost(nvUvmInterfaceLabLossState(gpu_platform_info.pci_dev))', 'goto error_unregister;')
ordered(channel, 'NV_STATUS uvm_channel_check_errors(', 'nv_lab_local_channel_error(',
        'return NV_ERR_GPU_IS_LOST;', 'uvm_global_set_fatal_error(status);')
ordered((uvm / 'uvm_tracker.c').read_text(), 'nv_lab_share(', 'uvm_global_set_fatal_error(NV_ERR_RC_ERROR);')
assert (uvm / 'uvm_api.h').read_text().count('uvm_lab_va_lost(uvm_fd_va_space(filp))') == 2
print('PASS source ordering and ioctl guards', flush=True)

src = r"""
#include <stdbool.h>
#include <stdatomic.h>
#include <stdint.h>
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
typedef atomic_int atomic_t;
static inline int atomic_cmpxchg(atomic_t *v, int old, int next) {
    atomic_compare_exchange_strong(v, &old, next);
    return old;
}
#define atomic_read atomic_load
enum { NV_OK=0, NV_TRUE=1, NV_FALSE=0, NV_ERR_RC_ERROR=0x60, NV_ERR_GPU_IS_LOST=2000,
       NV_ERR_ECC_ERROR, ROBUST_CHANNEL_GPU_HAS_FALLEN_OFF_THE_BUS=79,
       PDB_PROP_GPU_IS_LOST=0, PDB_PROP_GPU_IS_CONNECTED=1, RC_NOTIFIER_SCOPE_CHANNEL=1 };
#include "nv-uvm-lab-loss.h"
typedef int NvBool;
typedef int NV_STATUS;
typedef uint16_t u16, NvU16;
typedef struct { unsigned char uuid[16]; } NvProcessorUuid;
typedef struct { unsigned int status, info32; } NvNotification;
struct pci_dev { int vendor, device, is_virtfn, type; const char *name; struct pci_dev *up; atomic_t *state; };
typedef struct {
    struct pci_dev *pci_dev; int virt_mode, is_integrated_gpu;
    struct { int enabled; } smc; struct { int isSimulated; } rm_info;
    NvProcessorUuid uuid; atomic_t *lab_loss;
} uvm_parent_gpu_t;
typedef struct {
    uvm_parent_gpu_t *parent;
    struct { struct {int enabled;} numa; } mem_info;
    struct {int peer_gpu_mask;} peer_info;
    struct {int enabled; int *error_notifier;} ecc;
} uvm_gpu_t;
typedef struct {
    uvm_gpu_t *gpu; int proxy_mode;
    struct {NvNotification *errorNotifier;} channel_info;
    struct {struct {NvNotification *shadowErrorNotifier;} channel_info;} proxy;
} uvm_channel_t;
#define UVM_PARENT_GPU_UUID_STRING_LENGTH 41
#define UVM_PARENT_GPU_UUID_PREFIX "GPU-"
#define UVM_VIRT_MODE_NONE 0
static uvm_gpu_t *mock_other; static int mock_link;
#define uvm_assert_mutex_locked(x) ((void)0)
#define UVM_GPU_LINK_PCIE_BAR1 2
#define uvm_parent_gpu_peer_link_type(a,b) mock_link
#define for_each_gpu_in_mask(g,mask) for ((g)=*(mask)?mock_other:NULL; (g); (g)=NULL)
#define uvm_processor_mask_empty(x) (!*(x))
#define pci_name(p) ((p)->name)
#define pci_upstream_bridge(p) ((p)->up)
#define pci_pcie_type(p) ((p)->type)
#define PCI_EXP_TYPE_DOWNSTREAM 6
#define PCI_EXP_DPC_CTL 6
#define PCI_EXP_DPC_CTL_EN_FATAL 1
#define PCI_EXP_DPC_CTL_EN_NONFATAL 2
#define PCI_EXP_DPC_CTL_INT_EN 8
#define PCI_EXP_DPC_STATUS 8
#define PCI_EXP_DPC_STATUS_TRIGGER 1
#define pci_find_ext_capability(p,id) (pos_dpc)
#define WRITE_ONCE(x,y) ((x)=(y))
#define READ_ONCE(x) (x)
#define smp_rmb() atomic_thread_fence(memory_order_acquire)
#define pr_warn(...) ((void)0)
#define pr_info(...) ((void)0)
#define pr_warn_ratelimited(...) ((void)0)
#define uvm_channel_get_gpu(c) ((c)->gpu)
#define uvm_channel_is_proxy(c) ((c)->proxy_mode)
static int pos_dpc, control_dpc, status_dpc, read_err, uvm_enable_builtin_tests;
static struct { int conf_computing_enabled; } g_uvm_global;
static char *uvm_lab_loss_target;
static int pci_read_config_word(struct pci_dev *p, int offset, u16 *v) {
    (void)p;
    *v = offset == pos_dpc+6 ? control_dpc : status_dpc;
    return read_err == offset;
}
atomic_t *nvUvmInterfaceLabLossState(struct pci_dev *pdev) { return pdev->state; }
""" + function(common, 'static char uvm_digit_to_hex(') + function(common, 'void uvm_uuid_string(') + \
    function(gpu, 'static void uvm_parent_gpu_uuid_string(') + function(gpu, 'static bool lab_passive_bar1(') + function(gpu, 'static void lab_arm_loss(') + r"""
""" + function(gpu, 'static const char *lab_loss_name(') + r"""
#include <stdbool.h>
typedef struct {
    atomic_t *lab_peer_hold; int lab_check_loss;
    uvm_gpu_t *existing;
    struct { int migrations_enabled; } pageable;
    int hmm;
} uvm_va_space_t;
#define for_each_va_space_gpu(g, v) for ((g)=(v)->existing;(g);(g)=NULL)
#define uvm_hmm_is_enabled(v) ((v)->hmm)
#define uvm_va_space_down_read(v) ((void)0)
#define uvm_va_space_up_read(v) ((void)0)
""" + function(va, 'static bool lab_va_lost_locked(') + function(va,'bool uvm_lab_va_lost(') + r"""
static int admit(uvm_va_space_t *va_space, uvm_gpu_t *gpu) {
    bool lab_acquired=false; NV_STATUS status=NV_OK;
""" + cut(va, '    // Decide before publishing the new GPU.', '    if (!uvm_processor_mask_get_gpu_count(') + \
    cut(va,'    // Do not attempt containment for pageable migrations', "    // The VA space's mm is being torn down") + r"""
done:
    if (status != NV_OK && lab_acquired) {
        nv_lab_va_put(va_space->lab_peer_hold);
        va_space->lab_peer_hold=NULL;
    }
    return status;
}
struct fake_gpu {int (*getProperty)(struct fake_gpu *,int); int flags[2]; atomic_t *pOsGpuInfo;};
static int get_flag(struct fake_gpu *p, int i) { return p->flags[i]; }
#define nv_lab_uvm_contain_lost_channel nv_lab_claim_loss
#define sysSetRecoveryOsRebootRequired(p,v) (reboot=(v))
static int rm_reboot(atomic_t *s, int owned, int exceptType, int scope, int gone, int connected, int status) {
    struct {int bUvmOwned;} ch={owned}, *pKernelChannel=&ch;
    struct fake_gpu fake={get_flag,{gone,connected},s}, *pGpu=&fake;
    int reboot=0;
    NvBool bLabLocal=NV_FALSE;
""" + cut(rm, '    if (pKernelChannel->bUvmOwned)', '    // WAR bug 200326278') + \
    cut(rm, '    if (bLabLocal && status != NV_OK)', '    if (bNewListCreated)') + r"""
    return reboot;
}
""" + function(channel,'NV_STATUS uvm_channel_get_status(') + r"""
static int global_error;
static int check_channel(uvm_channel_t *channel) {
""" + cut(channel[channel.index('NV_STATUS uvm_channel_check_errors('):],
          '    NV_STATUS status = uvm_channel_get_status(channel);', '    UVM_ERR_PRINT(') + r"""
    global_error=status;  /* model stock escalation, omitting the diagnostic print */
    return status;
}
static unsigned checks;
#define CHECK(x) do { ++checks; if (!(x)) { fprintf(stderr,"failed line %d: %s\n",__LINE__,#x); exit(1); } } while(0)
static atomic_t device, gate;
static struct pci_dev port, endpoint;
static uvm_parent_gpu_t parent;
static uvm_gpu_t gpu;
static uvm_channel_t ch;
static NvNotification note;
static int ecc;
static void init(void) {
    atomic_store(&device,NV_LAB_OFF);
    uvm_lab_loss_target="GPU-00112233-4455-6677-8899-aabbccddeeff@0000:21:00.0/0000:20:00.0";
    port=(struct pci_dev){.vendor=0x11f8,.device=0x4052,.type=6,.name="0000:20:00.0"};
    endpoint=(struct pci_dev){.vendor=0x10de,.device=0x2b85,.name="0000:21:00.0",.up=&port,.state=&device};
    parent=(uvm_parent_gpu_t){.pci_dev=&endpoint,
        .uuid={{0x00,0x11,0x22,0x33,0x44,0x55,0x66,0x77,0x88,0x99,0xaa,0xbb,0xcc,0xdd,0xee,0xff}}};
    gpu=(uvm_gpu_t){.parent=&parent,.ecc={1,&ecc}};
    ch=(uvm_channel_t){.gpu=&gpu,.channel_info={&note},.proxy={{&note}}};
    pos_dpc=0x400; control_dpc=9; status_dpc=0x26;
    ecc=read_err=uvm_enable_builtin_tests=g_uvm_global.conf_computing_enabled=global_error=0;
    note=(NvNotification){0xffff,79};
}
static int won;
static void *race(void *arg) {
    (void)arg;
    atomic_fetch_add(&gate,1);
    while (atomic_load(&gate)<2) {}
    won=nv_lab_claim_loss(&device);
    return NULL;
}
int main(void) {
    uvm_parent_gpu_t other={0}; uvm_gpu_t peer={.parent=&other};
    mock_other=&peer;
#define REFUSE(action) do { init(); action; lab_arm_loss(&gpu); CHECK(!parent.lab_loss && device==NV_LAB_OFF); } while (0)
    REFUSE(uvm_lab_loss_target=NULL);
    REFUSE(parent.uuid.uuid[6]^=1);
    REFUSE(endpoint.name="0000:c4:00.0");
    REFUSE(port.name="0000:c2:04.0");
    REFUSE(endpoint.device=0); REFUSE(endpoint.vendor=0);
    REFUSE(port.vendor=0); REFUSE(port.device=0); REFUSE(port.type=4);
    REFUSE(parent.pci_dev=NULL); REFUSE(endpoint.up=NULL); REFUSE(endpoint.state=NULL);
    REFUSE(endpoint.is_virtfn=1); REFUSE(parent.smc.enabled=1); REFUSE(parent.virt_mode=1);
    REFUSE(parent.is_integrated_gpu=1); REFUSE(gpu.mem_info.numa.enabled=1); REFUSE(parent.rm_info.isSimulated=1);
    REFUSE(g_uvm_global.conf_computing_enabled=1); REFUSE(uvm_enable_builtin_tests=1);
    REFUSE(gpu.peer_info.peer_gpu_mask=1); REFUSE(pos_dpc=0); REFUSE(read_err=pos_dpc+6);
    REFUSE(read_err=pos_dpc+8); REFUSE(control_dpc=8); REFUSE(control_dpc=1);
    REFUSE(control_dpc=11); REFUSE(status_dpc=0x27);
    printf("PASS %u refused arming cases\n",checks);
    init();
    CHECK(!nv_lab_claim_loss(NULL) && !nv_lab_lost(NULL) && nv_lab_share(NULL));
    CHECK(rm_reboot(&device,1,79,1,1,0,0));
    CHECK(check_channel(&ch)==NV_ERR_RC_ERROR && global_error);
    init(); lab_arm_loss(&gpu);
    CHECK(parent.lab_loss==&device && device==NV_LAB_INDEPENDENT);
    CHECK(!rm_reboot(&device,0,79,1,1,0,0));
    CHECK(rm_reboot(&device,1,79,2,1,0,0));
    CHECK(rm_reboot(&device,1,79,1,0,0,0));
    CHECK(rm_reboot(&device,1,79,1,1,1,0));
    CHECK(rm_reboot(&device,1,31,1,1,0,0));
    CHECK(!nv_lab_lost(&device));
    CHECK(check_channel(&ch)==NV_ERR_RC_ERROR && global_error);
    CHECK(nv_lab_share(&device) && device==NV_LAB_SHARED);
    CHECK(rm_reboot(&device,1,79,1,1,0,0));
    nv_lab_disarm(&device);
    CHECK(device==NV_LAB_LOST_SHARED);
    CHECK(!nv_lab_pair_open(&device,NULL));
    CHECK(check_channel(&ch)==NV_ERR_RC_ERROR);
    init(); gpu.peer_info.peer_gpu_mask=1; mock_link=2; lab_arm_loss(&gpu);
    CHECK(device==NV_LAB_INDEPENDENT && nv_lab_pair_open(&device,NULL));
    CHECK(nv_lab_va_hold(&device) && device==NV_LAB_VA_FIRST);
    CHECK(nv_lab_va_hold(&device) && device==NV_LAB_VA_FIRST+1);
    nv_lab_va_put(&device); CHECK(device==NV_LAB_VA_FIRST);
    nv_lab_va_put(&device); CHECK(device==NV_LAB_INDEPENDENT);
    CHECK(nv_lab_claim_loss(&device) && !nv_lab_va_hold(&device));
    init(); lab_arm_loss(&gpu);
    CHECK(rm_reboot(&device,1,79,1,1,0,1));
    init(); lab_arm_loss(&gpu);
    note.status=0;
    CHECK(check_channel(&ch)==NV_OK && !global_error);
    CHECK(!rm_reboot(&device,1,79,1,1,0,0));
    CHECK(check_channel(&ch)==NV_ERR_GPU_IS_LOST && !global_error);
    note.status=0xffff;
    CHECK(check_channel(&ch)==NV_ERR_GPU_IS_LOST && !global_error);
    CHECK(!rm_reboot(&device,1,79,1,1,0,0));
    CHECK(!nv_lab_share(&device));
    nv_lab_disarm(&device);
    CHECK(nv_lab_lost(&device));
    CHECK(rm_reboot(&device,1,31,1,1,0,0));
    ecc=1; CHECK(check_channel(&ch)==NV_ERR_ECC_ERROR && global_error==NV_ERR_ECC_ERROR);
    ecc=global_error=0; ch.proxy_mode=1;
    CHECK(check_channel(&ch)==NV_ERR_RC_ERROR && global_error);
    ch.proxy_mode=global_error=0; note.info32=31;
    CHECK(check_channel(&ch)==NV_ERR_RC_ERROR && global_error);
    global_error=0; note.info32=79; note.status=1;
    CHECK(check_channel(&ch)==NV_ERR_RC_ERROR && global_error);
    global_error=0;
    CHECK(!nv_lab_pair_open(&device,NULL) && !nv_lab_pair_open(NULL,&device));
    CHECK(nv_lab_pair_open(NULL,NULL));
    ch.gpu=&peer; note.status=0;
    CHECK(check_channel(&ch)==NV_OK && !global_error);
    note.status=0xffff;
    CHECK(check_channel(&ch)==NV_ERR_RC_ERROR && global_error);
    init(); lab_arm_loss(&gpu);
    CHECK(device==NV_LAB_INDEPENDENT);
    CHECK(!strcmp(lab_loss_name(NULL),"off"));
    CHECK(!strcmp(lab_loss_name(&device),"independent"));
    uvm_va_space_t va={0}, independent={.existing=&peer};
    CHECK(admit(&va,&gpu)==NV_OK && va.lab_check_loss);
    va.existing=&gpu;
    CHECK(!uvm_lab_va_lost(&va));
    CHECK(nv_lab_claim_loss(&device));
    CHECK(!strcmp(lab_loss_name(&device),"lost"));
    CHECK(uvm_lab_va_lost(&va) && !uvm_lab_va_lost(&independent));
    CHECK(admit(&va,&peer)==NV_ERR_GPU_IS_LOST);
    CHECK(admit(&independent,&gpu)==NV_ERR_GPU_IS_LOST);
    init(); lab_arm_loss(&gpu);
    CHECK(admit(&va,&peer)==NV_OK && device==NV_LAB_VA_FIRST);
    CHECK(!strcmp(lab_loss_name(&device),"peer-active"));
    CHECK(!nv_lab_claim_loss(&device));
    init(); lab_arm_loss(&gpu);
    CHECK(admit(&independent,&gpu)==NV_OK && device==NV_LAB_VA_FIRST);
    init(); lab_arm_loss(&gpu);
    va=(uvm_va_space_t){.hmm=1,.pageable={1}};
    CHECK(admit(&va,&gpu)==NV_OK && device==NV_LAB_SHARED);
    CHECK(!nv_lab_claim_loss(&device));
    init(); lab_arm_loss(&gpu);
    va=(uvm_va_space_t){.hmm=1,.pageable={0}};
    CHECK(admit(&va,&gpu)==NV_OK && device==NV_LAB_INDEPENDENT);
    printf("PASS %u deterministic checks total including RM, UVM, ECC, proxy, peer, VA, HMM, readback and latch\n", checks);
    for(int k=0;k<500;++k) {
        pthread_t t;
        atomic_store(&device,NV_LAB_INDEPENDENT);
        atomic_store(&gate,0);
        CHECK(!pthread_create(&t,NULL,race,NULL));
        atomic_fetch_add(&gate,1);
        while (atomic_load(&gate)<2) {}
        int allowed=(k%2)?nv_lab_share(&device):nv_lab_va_hold(&device);
        CHECK(!pthread_join(t,NULL));
        CHECK(allowed!=won && device==(won?NV_LAB_LOST:NV_LAB_LOST_SHARED));
    }
    puts("PASS 500 concurrent share vs bus-loss trials");
}
"""
with tempfile.TemporaryDirectory() as location:
    path = Path(location)
    (path / 'test.c').write_text(src)
    subprocess.run([os.getenv('CC', 'cc'), '-std=c11', '-O2', '-pthread', '-Wall', '-Werror',
                    '-I', str(kernel / 'common/inc'), str(path / 'test.c'), '-o', str(path / 'test')], check=True)
    subprocess.run([str(path / 'test')], check=True)
