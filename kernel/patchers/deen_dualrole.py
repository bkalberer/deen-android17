"""deen: Android's USB HAL (usb@1.0) builds its port list from /sys/class/dual_role_usb. The PM8953
Type-C block that would register one is disabled on stock deen (CC is not wired to it), so the list
was empty and Settings greyed out every USB mode. Register a UFP-only port that follows the 'usb'
power_supply's PRESENT state (sink/device when a cable is in, none otherwise)."""
import os
root = os.path.expanduser(os.environ.get('KERNEL_DIR', '.') + '')
src = r'''// SPDX-License-Identifier: GPL-2.0
/* deen: synthetic dual_role_usb port driven by the usb power_supply (see deen_dualrole.py) */
#include <linux/module.h>
#include <linux/platform_device.h>
#include <linux/power_supply.h>
#include <linux/workqueue.h>
#include <linux/usb/class-dual-role.h>

static struct dual_role_phy_instance *dr;
static struct work_struct chk_work;
static int last_present = -1;

static int usb_present(void)
{
	union power_supply_propval v = {0};
	struct power_supply *psy = power_supply_get_by_name("usb");

	if (!psy)
		return 0;
	if (power_supply_get_property(psy, POWER_SUPPLY_PROP_PRESENT, &v))
		v.intval = 0;
	power_supply_put(psy);
	return !!v.intval;
}

static enum dual_role_property props[] = {
	DUAL_ROLE_PROP_SUPPORTED_MODES, DUAL_ROLE_PROP_MODE,
	DUAL_ROLE_PROP_PR, DUAL_ROLE_PROP_DR,
};

static int get_prop(struct dual_role_phy_instance *d, enum dual_role_property p,
		    unsigned int *val)
{
	int on = usb_present();

	switch (p) {
	case DUAL_ROLE_PROP_SUPPORTED_MODES:
		*val = DUAL_ROLE_SUPPORTED_MODES_UFP; break;
	case DUAL_ROLE_PROP_MODE:
		*val = on ? DUAL_ROLE_PROP_MODE_UFP : DUAL_ROLE_PROP_MODE_NONE; break;
	case DUAL_ROLE_PROP_PR:
		*val = on ? DUAL_ROLE_PROP_PR_SNK : DUAL_ROLE_PROP_PR_NONE; break;
	case DUAL_ROLE_PROP_DR:
		*val = on ? DUAL_ROLE_PROP_DR_DEVICE : DUAL_ROLE_PROP_DR_NONE; break;
	default:
		return -EINVAL;
	}
	return 0;
}

static int is_writeable(struct dual_role_phy_instance *d, enum dual_role_property p)
{
	return 0;
}

static const struct dual_role_phy_desc desc = {
	.name = "otg_default",
	.supported_modes = DUAL_ROLE_SUPPORTED_MODES_UFP,
	.properties = props,
	.num_properties = ARRAY_SIZE(props),
	.get_property = get_prop,
	.property_is_writeable = is_writeable,
};

static void chk(struct work_struct *w)
{
	int on = usb_present();

	if (on != last_present) {
		last_present = on;
		if (!IS_ERR_OR_NULL(dr))
			dual_role_instance_changed(dr);
	}
}

static int psy_evt(struct notifier_block *nb, unsigned long ev, void *data)
{
	struct power_supply *psy = data;

	/* atomic notifier: defer the (sleeping) property read */
	if (ev == PSY_EVENT_PROP_CHANGED && psy && psy->desc &&
	    !strcmp(psy->desc->name, "usb"))
		schedule_work(&chk_work);
	return NOTIFY_OK;
}
static struct notifier_block nb = { .notifier_call = psy_evt };

static int __init deen_dualrole_init(void)
{
	struct platform_device *pd;

	pd = platform_device_register_simple("deen_dualrole", -1, NULL, 0);
	if (IS_ERR(pd))
		return PTR_ERR(pd);
	INIT_WORK(&chk_work, chk);
	dr = devm_dual_role_instance_register(&pd->dev, &desc);
	if (IS_ERR(dr)) {
		pr_err("deen_dualrole: register failed %ld\n", PTR_ERR(dr));
		return PTR_ERR(dr);
	}
	power_supply_reg_notifier(&nb);
	schedule_work(&chk_work);
	pr_info("deen_dualrole: synthetic UFP port registered\n");
	return 0;
}
late_initcall(deen_dualrole_init);
MODULE_LICENSE("GPL v2");
'''
p = os.path.join(root, 'drivers/misc/deen_dualrole.c')
open(p, 'w').write(src)
mk = os.path.join(root, 'drivers/misc/Makefile')
m = open(mk).read()
if 'deen_dualrole.o' not in m:
    open(mk, 'a').write('obj-y += deen_dualrole.o\n')
print('deen_dualrole: written')
