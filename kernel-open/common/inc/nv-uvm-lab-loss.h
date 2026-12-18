// SPDX-License-Identifier: MIT
// Private to the matched lab nvidia + nvidia-uvm pair. Never reuse a
// BDF-indexed flag across PCI removal or call UVM from the RM error path.
#ifndef NV_UVM_LAB_LOSS_H
#define NV_UVM_LAB_LOSS_H

enum nv_lab_loss_state {
    NV_LAB_OFF = 0,
    NV_LAB_INDEPENDENT,
    NV_LAB_SHARED,
    NV_LAB_LOST,
    NV_LAB_LOST_SHARED,
    NV_LAB_VA_FIRST, // one active multi-GPU VA, then one per additional VA
};

// The physical device owns this state. The global UVM lock protects static
// peer object lifetime but cannot serialize the interrupt-level RM callback.
// A multi-GPU VA pins its loss domain before publishing the second GPU and
// drops it only after channel teardown and deferred free. A hardware loss
// racing that registration or release has a single cmpxchg linearization point.
static inline int nv_lab_lost(const atomic_t *state)
{
    int value = state ? atomic_read(state) : NV_LAB_OFF;

    return value == NV_LAB_LOST || value == NV_LAB_LOST_SHARED;
}

static inline int nv_lab_pair_open(const atomic_t *a, const atomic_t *b)
{
    return !nv_lab_lost(a) && !nv_lab_lost(b);
}

static inline int nv_lab_va_hold(atomic_t *state)
{
    int old, next;

    if (!state)
        return 1;

    do {
        old = atomic_read(state);
        if (old == NV_LAB_SHARED)
            return 1;
        if (old == NV_LAB_INDEPENDENT)
            next = NV_LAB_VA_FIRST;
        else if (old >= NV_LAB_VA_FIRST && old < 0x7fffffff)
            next = old + 1;
        else
            return 0;
    } while (atomic_cmpxchg(state, old, next) != old);
    return 1;
}

static inline void nv_lab_va_put(atomic_t *state)
{
    int old, next;

    if (!state)
        return;

    do {
        old = atomic_read(state);
        if (old < NV_LAB_VA_FIRST)
            return;
        next = old == NV_LAB_VA_FIRST ? NV_LAB_INDEPENDENT : old - 1;
    } while (atomic_cmpxchg(state, old, next) != old);
}

// Untracked dependencies and HMM retain the conservative parent-wide hold.
static inline int nv_lab_share(atomic_t *state)
{
    int old;

    if (!state)
        return 1;
    do {
        old = atomic_read(state);
        if (old == NV_LAB_SHARED)
            return 1;
        if (old != NV_LAB_INDEPENDENT && old < NV_LAB_VA_FIRST)
            return 0;
    } while (atomic_cmpxchg(state, old, NV_LAB_SHARED) != old);
    return 1;
}

static inline int nv_lab_claim_loss(atomic_t *state)
{
    int old, next;

    if (!state)
        return 0;
    do {
        old = atomic_read(state);
        if (old == NV_LAB_LOST)
            return 1;
        if (old == NV_LAB_INDEPENDENT)
            next = NV_LAB_LOST;
        else if (old == NV_LAB_SHARED || old >= NV_LAB_VA_FIRST)
            next = NV_LAB_LOST_SHARED;
        else
            return 0;
    } while (atomic_cmpxchg(state, old, next) != old);
    return next == NV_LAB_LOST;
}

static inline void nv_lab_disarm(atomic_t *state)
{
    if (state) {
        atomic_cmpxchg(state, NV_LAB_INDEPENDENT, NV_LAB_OFF);
        atomic_cmpxchg(state, NV_LAB_SHARED, NV_LAB_OFF);
    }
}

static inline int nv_lab_local_channel_error(const atomic_t *state, unsigned int status,
                                             unsigned int notifier_status, unsigned int xid)
{
    return status == NV_ERR_RC_ERROR && notifier_status == 0xffff &&
           xid == 79 && state && atomic_read(state) == NV_LAB_LOST;
}

struct pci_dev;
atomic_t *nvUvmInterfaceLabLossState(struct pci_dev *pdev);
#endif
