import os, subprocess
K = os.environ.get('KERNEL_DIR', '.')
p = K + "/drivers/media/media-device.c"
subprocess.run(["git", "-C", K, "checkout", "drivers/media/media-device.c"], check=True)
s = open(p).read()

anchor = "static struct media_entity *find_entity(struct media_device *mdev, u32 id)\n"
helper = """/*
 * deen: the 3.18-era camera blobs enumerate entities with id = 1, 2, 3...
 * and no NEXT flag. Since 4.5 entity ids share one id space with pads and
 * links, so those ids are not consecutive and enumeration stops early.
 * For MEDIA_IOC_ENUM_ENTITIES only, fall back to "the id-th entity".
 */
#include <linux/moduleparam.h>
/* runtime switches: /sys/module/media/parameters/deen_legacy_{index,desc} */
static bool deen_legacy_index = true;
module_param(deen_legacy_index, bool, 0644);
static bool deen_legacy_desc = true;
module_param(deen_legacy_desc, bool, 0644);

static struct media_entity *find_entity_legacy(struct media_device *mdev, u32 id)
{
	struct media_entity *entity;
	u32 n = 0;

	if (!deen_legacy_index) {	/* stock 4.9: exact id match */
		media_device_for_each_entity(entity, mdev)
			if (media_entity_id(entity) == id)
				return entity;
		return NULL;
	}
	media_device_for_each_entity(entity, mdev)
		if (++n == id)
			return entity;
	return NULL;
}

/*
 * deen: those blobs also match entities the 3.18 way: type
 * MEDIA_ENT_T_DEVNODE_V4L / MEDIA_ENT_T_V4L2_SUBDEV (0x20000) plus the msm
 * group in group_id (vnode 2, subdevs 0..22 with CSID=1, BUF_MNGR=13). The
 * 4.9 msm camera driver keeps that group in ent->function instead, offset by
 * MSM_CAMERA_SUBDEV_BASE and with CSID/BUF_MNGR swapped.
 */
#define DEEN_MSM_SUBDEV_BASE	(MEDIA_ENT_F_OLD_BASE + 0xF00)
static void legacy_entity_desc(struct media_entity *ent,
			       struct media_entity_desc *entd, u32 id)
{
	u32 f = ent->function;

	entd->id = id;
	if (f == MEDIA_ENT_F_IO_V4L) {
		entd->type = MEDIA_ENT_F_IO_V4L;
		entd->group_id = 2;	/* 3.18 QCAMERA_VNODE_GROUP_ID */
	} else if (f >= DEEN_MSM_SUBDEV_BASE && f <= DEEN_MSM_SUBDEV_BASE + 22) {
		u32 g = f - DEEN_MSM_SUBDEV_BASE;

		if (g == 13)
			g = 1;
		else if (g == 1)
			g = 13;
		entd->type = MEDIA_ENT_F_OLD_SUBDEV_BASE;
		entd->group_id = g;
	}
}

"""
assert s.count(anchor) == 1
s = s.replace(anchor, helper + anchor)

old = "\tent = find_entity(mdev, entd->id);\n"
new = ("\tif (entd->id & MEDIA_ENT_ID_FLAG_NEXT)\n"
       "\t\tent = find_entity(mdev, entd->id);\n"
       "\telse\n"
       "\t\tent = find_entity_legacy(mdev, entd->id);\n")
assert s.count(old) == 1
s = s.replace(old, new)

old = "\tmemcpy(&entd->raw, &ent->info, sizeof(ent->info));\n"
new = ("\tmemcpy(&entd->raw, &ent->info, sizeof(ent->info));\n"
       "\tif (deen_legacy_desc && !(req_id & MEDIA_ENT_ID_FLAG_NEXT))\n"
       "\t\tlegacy_entity_desc(ent, entd, req_id);\n")
assert s.count(old) == 1
s = s.replace(old, new)

old = "\tstruct media_entity *ent;\n\n\tif (entd->id & MEDIA_ENT_ID_FLAG_NEXT)\n"
new = "\tstruct media_entity *ent;\n\tu32 req_id = entd->id;\n\n\tif (entd->id & MEDIA_ENT_ID_FLAG_NEXT)\n"
assert s.count(old) == 1, "decl anchor"
s = s.replace(old, new)
open(p, "w").write(s)
print("patched")
