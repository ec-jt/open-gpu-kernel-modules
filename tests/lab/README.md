# Independent GPU loss experiment

This branch is a hardware-specific experiment based on NVIDIA open modules
615.78.08. It needs the matching user libraries, both rebuilt kernel modules
and a kernel with the selected downstream DPC service. See the companion
[PCI and controller notes](https://github.com/ec-jt/NV-Kernels/blob/auto-recovery/SWITCHTEC-GPU-ISOLATION.md).
Keep a known-good driver and isolated boot fallback. The test used a
temporary module load. It did not install the GDS stack or replace the
default boot image.

## Scope

The read-only UVM parameter `uvm_lab_loss_target` selects one exact
`GPU-uuid@domain:bus:device.function/port-domain:bus:device.function` tuple.
The second address is the immediate downstream bridge, using the same
numeric format as the endpoint. Use verified inventory, never a GPU index.
The opt-in requires the tested NVIDIA endpoint and Switchtec bridge,
fatal DPC with an interrupt enabled and no active containment. Observe
`lab_xid79_scope` and `lab_peer_count` in the UVM device information.

Only an independent target can claim a local Xid 79 loss. Basic BAR1 peer
reachability is retained. Shared VA registrations, cross-GPU dependencies
and an already lost peer limit eligibility. Loss stops new work involving
that device and retires the affected peer state. The failed process must
exit. A replacement context can run after the controller validates the
returning endpoint. A shared training process, active peer traffic at loss,
GDS, arbitrary Xids and an unreachable switch are outside this result.

Allocation DMA mappings hold the original Linux device through unmap.
The missing-device cleanup path uses that reference when an allocation
outlives GPU lookup or its I/O address space. It excludes guest, peer and
MMIO paths without a device. These lifetime and accounting changes affect
the driver even when UVM containment is off. Never release a mapping by
matching the PCI address alone. The same address can have two owners.

## Readback and outstanding issues

Under `/sys/module/nvidia/parameters/`, `lab_dma_stats` counts acquired and
released pins, rollbacks and detached releases. Subtract released from
acquired and compare at equivalent idle points. `lab_dma_owners` groups by
device object. Its columns are name, registration bit, count, oldest live
sequence and newest live sequence. Check overflow and no-GPU unmaps too.
`lab_intr_skips` counts avoided stall polls for the disconnected independent
target. The first skip warns once per driver instance.

In one commanded link interruption during eight independent training jobs,
the seven survivors continued and reported successful CUDA teardown. The target's original job
failed. Fresh training and bidirectional peer copies succeeded after it
returned. No spontaneous Surprise Down was established by that command.

* Seven of nine detached references cleared on survivor exit. Two remained
  on the unregistered instance. Idle pins rose from 328 to 330 and stayed
  there through fresh validation. Two MMU unmap failures also appeared.
  The counts alone cannot associate either failure with a particular pin.
* The guard counted 14,144,798 skipped polls, one warning and no repeats
  of the former stall assertion. Other driver messages remained. The
  polling work still needs investigation.
* Kernel teardown reported one object still allocated in
  `uvm_gpu_chunk_5` at `deinit_chunk_split_cache` in both this test and
  an earlier software DPC test. The suffix is a split level, not a GPU
  index. A successful client exit cannot verify the kernel allocator.
  Trace the outstanding object and both detached owners independently.

## Subsequent uncommanded loss

**Hold deployment.** A real fatal Surprise Down occurred after the
training trial on the same boot and experimental modules. Local DPC
fired. The root port then reported a fatal Completion Timeout about
180 ms later. Both endpoints reported Xid 79 and switch management became
unavailable. The six other GPUs remained visible. Training had already
stopped and the trial was disarmed. This event failed sibling containment.
Workload continuity and automatic recovery were not exercised.

The target's incomplete `GSP_RM_ALLOC` history entry has a `ts_start`
about 3 ms after the first corrected receiver error and before local DPC.
The sibling entry is timestamped after root containment. In
[`kgspSendRpc`](../../src/nvidia/src/kernel/gpu/gsp/kernel_gsp.c#L505-L521)
the history entry is recorded **after** the queue send returns success.
The clock is realtime in microseconds. These timestamps cannot establish
when the caller started or which PCI request timed out. No valid
transaction header linked the RPC to the timeout. Record in-flight
accesses at containment before assigning a cause.

## Build and offline tests

The experiment used GCC 12 and the configured source and output trees of
the running kernel. Set the three shell variables for that exact build.
Verify the vermagic, module versions and build IDs before any controlled
load. The following commands only build and test.

```sh
make -j10 CC=gcc-12 CXX=g++-12 HOSTCC=gcc-12 \
  KERNEL_UNAME="$kernel" SYSSRC="$src" SYSOUT="$obj" \
  NV_EXCLUDE_KERNEL_MODULES=nvidia-peermem modules
for test in tests/lab/test_*.py
do
    python3 -B "$test" || exit 1
done
```

The CPU tests compile driver functions with stubs, including share/loss
races, DMA rollback and detached unmap, orphaned mapping teardown and
interrupt logging. They require a C compiler, pthreads and sanitizer
support. They do not exercise the hardware.

## Standalone training check

`classifier.cu` is the cuBLAS MNIST workload used in the experiment.
The standalone worker runs two 16-epoch models on one visible GPU with a
single CUDA context. Each epoch checks classification accuracy, finite
outputs and a changing 256 KiB round trip. Successful teardown emits a
final `closed` row. This version omits the host-specific orchestration,
idle controls and recovery enrollment.

From this directory, supply the four compressed MNIST files under
`mnist/` as listed in `data.sha`. Set `uuid` and `bdf` for one idle test
card. The example architecture matches the test GPU.

```sh
sha256sum -c data.sha &&
nvcc -O3 -std=c++17 -arch=sm_120 -shared -Xcompiler -fPIC \
  -o classifier.so classifier.cu -lcublas &&
CUDA_VISIBLE_DEVICES="$uuid" python3 -IB train.py "$uuid" "$bdf"
```
