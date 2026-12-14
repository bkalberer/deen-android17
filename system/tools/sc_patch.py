"""Let Android 17 libservice-connectivity.so (Tethering APEX 370399999) survive without BPF ringbufs.
LocalNetEventHandler::GetRingbuf() builds a BpfRingbuf on map_netd_local_net_note_op_ringbuf
(BPF_MAP_TYPE_RINGBUF, kernel 5.8+) and abort()s ('BpfRingbuf init failed') when it can't.
NOP the 'cbnz w8, <log+abort>' after the init call: the handler keeps fd -1, the JNI fd getter
then fails its dup, logs and returns null, and LocalNetEventListener only uses that fd when the
local-net metrics / note-op features are enabled.
Usage: sc_patch.py <in> <out>"""
import struct, sys, hashlib

src, dst = sys.argv[1], sys.argv[2]
b = bytearray(open(src, 'rb').read())
h = hashlib.sha256(b).hexdigest()
print('in sha256', h)
assert h == '9298c0a04ad511dda43b8a342103128704e15030c40555423e221d70f7f23ee1'
ins = lambda a: struct.unpack_from('<I', b, a)[0]
A = 0xf47c
assert ins(A - 4) == 0xb94023e8            # ldr w8, [sp, #32]   (Result has-error)
assert ins(A) == 0x350001e8                # cbnz w8, 0xf4b8
assert ins(0xf4e8) & 0xfc000000 == 0x94000000   # bl abort
struct.pack_into('<I', b, A, 0xd503201f)
print('patched %#x: ringbuf init failure -> continue with fd -1' % A)
# LoopbackEventHandler::Start() is the JNI body of BpfEventPoller.nativeInitLoopbackEventConsumer()V
# (called when loopback access metrics are enabled); its ringbuf poller abort()s the same way.
# Make it return at once: first insn 'paciasp' (hint #25) -> ret.
S = 0x121cc
assert ins(S) == 0xd503233f and ins(S + 4) == 0xd10143ff   # hint #25; sub sp, sp, #80
struct.pack_into('<I', b, S, 0xd65f03c0)
print('patched %#x: LoopbackEventHandler::Start -> ret' % S)
open(dst, 'wb').write(b)
print('out sha256', hashlib.sha256(b).hexdigest())
