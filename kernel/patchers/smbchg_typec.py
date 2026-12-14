"""deen: wall chargers got a 0 mA input current limit.
qpnp-smbcharger uses chip->typec_current_ma for every non-SDP charger when a typec power_supply
exists, but deen's Type-C detection never completes (typec mode 0), so typec_current_ma stays 0:
DCP/HVDCP -> ICL 0 -> USBIN collapses ('Very weak charger') -> removal -> reinsert loop.
Only trust the Type-C current once it is known; otherwise use the BC1.2 defaults."""
import os
p = os.path.expanduser(os.environ.get('KERNEL_DIR', '.') + '/drivers/power/supply/qcom/qpnp-smbcharger.c')
s = open(p).read()
old = '''	if (chip->typec_psy && (type != POWER_SUPPLY_TYPE_USB))
		current_limit_ma = chip->typec_current_ma;'''
new = '''	if (chip->typec_psy && (type != POWER_SUPPLY_TYPE_USB) &&
			chip->typec_current_ma > 0)	/* deen: typec may never resolve */
		current_limit_ma = chip->typec_current_ma;'''
if 'deen: typec may never resolve' in s:
    print('smbchg_typec: already patched')
else:
    assert s.count(old) == 1, s.count(old)
    open(p, 'w').write(s.replace(old, new))
    print('smbchg_typec: patched qpnp-smbcharger.c')
