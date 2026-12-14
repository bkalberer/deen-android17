"""Add the gpu_mem/gpu_mem_total tracepoint (upstream 5.x: include/trace/events/gpu_mem.h,
drivers/gpu/trace/trace_gpu_mem.c) to deen 4.9.
Android 17's bpfloader only loads gpuMem.bpf (and creates map_gpuMem_gpu_mem_total_map) when the
tracepoint exists, and libmeminfo's ReadProcessGpuUsageKb() now aborts system_server when that map
is missing. kgsl doesn't emit the event, so GPU memory simply reads as 0."""
import os
K = os.path.expanduser(os.environ.get('KERNEL_DIR', '.') + '/')

HDR = r'''/* SPDX-License-Identifier: GPL-2.0 */
/*
 * GPU memory trace points (backport of upstream include/trace/events/gpu_mem.h for deen 4.9)
 */
#undef TRACE_SYSTEM
#define TRACE_SYSTEM gpu_mem

#if !defined(_TRACE_GPU_MEM_H) || defined(TRACE_HEADER_MULTI_READ)
#define _TRACE_GPU_MEM_H

#include <linux/tracepoint.h>

TRACE_EVENT(gpu_mem_total,

	TP_PROTO(uint32_t gpu_id, uint32_t pid, uint64_t size),

	TP_ARGS(gpu_id, pid, size),

	TP_STRUCT__entry(
		__field(uint32_t, gpu_id)
		__field(uint32_t, pid)
		__field(uint64_t, size)
	),

	TP_fast_assign(
		__entry->gpu_id = gpu_id;
		__entry->pid = pid;
		__entry->size = size;
	),

	TP_printk("gpu_id=%u pid=%u size=%llu",
		__entry->gpu_id,
		__entry->pid,
		__entry->size)
);

#endif /* _TRACE_GPU_MEM_H */

/* This part must be outside protection */
#include <trace/define_trace.h>
'''

SRC = r'''// SPDX-License-Identifier: GPL-2.0
/* GPU memory trace points (backport for deen 4.9) */
#include <linux/module.h>

#define CREATE_TRACE_POINTS
#include <trace/events/gpu_mem.h>

EXPORT_TRACEPOINT_SYMBOL(gpu_mem_total);
'''


def write(rel, text):
    p = K + rel
    os.makedirs(os.path.dirname(p), exist_ok=True)
    if os.path.exists(p) and open(p).read() == text:
        print('gpu_mem_tp: %s up to date' % rel)
        return
    open(p, 'w').write(text)
    print('gpu_mem_tp: wrote', rel)


write('include/trace/events/gpu_mem.h', HDR)
write('drivers/gpu/trace/trace_gpu_mem.c', SRC)
write('drivers/gpu/trace/Makefile', 'obj-y += trace_gpu_mem.o\n')
mk = K + 'drivers/gpu/Makefile'
s = open(mk).read()
if 'trace/' not in s:
    s = s.rstrip('\n') + '\n# deen: gpu_mem tracepoint (Android bpfloader gpuMem.bpf)\nobj-y += trace/\n'
    open(mk, 'w').write(s)
    print('gpu_mem_tp: patched drivers/gpu/Makefile')
else:
    print('gpu_mem_tp: drivers/gpu/Makefile already patched')
