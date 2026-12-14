"""deen: rear and front flash are separate PMI8950 channels (0 = rear, 1 = front), so each camera gets
its own qcom,camera-flash node; both nodes use the one 'switch' LED. led_trigger_register_simple()
returns NULL for an already-registered trigger name, so share the switch trigger between nodes."""
import os
p = os.path.expanduser(os.environ.get('KERNEL_DIR', '.') + '/drivers/media/platform/msm/camera_v2/sensor/flash/msm_flash.c')
s = open(p).read()
if 'deen_shared_switch' in s:
    print('flash_split: already patched'); raise SystemExit
old = '''			led_trigger_register_simple(
				fctrl->switch_trigger_name,
				&fctrl->switch_trigger);'''
assert s.count(old) == 1
new = '''			int k;
			static struct {
				const char *name;
				struct led_trigger *trig;
			} deen_shared_switch[4];

			for (k = 0; k < ARRAY_SIZE(deen_shared_switch); k++)
				if (deen_shared_switch[k].trig &&
				    !strcmp(deen_shared_switch[k].name,
					    fctrl->switch_trigger_name)) {
					fctrl->switch_trigger =
						deen_shared_switch[k].trig;
					break;
				}
			if (!fctrl->switch_trigger) {
				led_trigger_register_simple(
					fctrl->switch_trigger_name,
					&fctrl->switch_trigger);
				for (k = 0; k < ARRAY_SIZE(deen_shared_switch);
				     k++)
					if (!deen_shared_switch[k].trig) {
						deen_shared_switch[k].name =
						    fctrl->switch_trigger_name;
						deen_shared_switch[k].trig =
						    fctrl->switch_trigger;
						break;
					}
			}'''
s = s.replace(old, new)
# the torch-light classdevs are one static array indexed by source number: a second flash node
# would re-register msm_torch_led[0] (list corruption -> boot hang) and retarget the global
# torch_trigger. They belong to the first (rear) node only.
old2 = '''	if (!fctrl) {
		pr_err("Invalid fctrl\\n");
		return -EINVAL;
	}

	for (i = 0; i < fctrl->torch_num_sources; i++) {'''
assert s.count(old2) == 1, 'classdev anchor'
s = s.replace(old2, old2.replace('''	for (i = 0;''', '''	if (msm_torch_led[0].dev)	/* deen: already owned by the rear node */
		return 0;

	for (i = 0;'''))
open(p, 'w').write(s)
print('flash_split: patched')
