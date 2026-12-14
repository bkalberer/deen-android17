import os, subprocess
K = os.environ.get('KERNEL_DIR', '.')
p = K + "/techpack/audio/asoc/msm8952.c"
subprocess.run(["git", "-C", K, "checkout", "techpack/audio/asoc/msm8952.c"], check=True)
s = open(p).read()

anchor = ("\tif (of_property_read_bool(dev->of_node,\n"
          "\t\t\t\t\"nxp,have-tfa987x\")) {\n")
new = ("\tif (of_property_read_bool(dev->of_node, \"deen,tfa987x-quat\")) {\n"
       "\t\t/*\n"
       "\t\t * deen: the TFA9874 amp sits on QUAT MI2S (gpio135-138 via the\n"
       "\t\t * mic_ctl mux), not QUIN as on sdm632. Keep the stock link set\n"
       "\t\t * and bind the QUAT RX backend to the amp codec.\n"
       "\t\t */\n"
       "\t\tint i;\n"
       "\n"
       "\t\tlen1 = ARRAY_SIZE(msm8952_dai);\n"
       "\t\tmemcpy(msm8952_tfa9874_dai_links, msm8952_dai, sizeof(msm8952_dai));\n"
       "\t\tdailink = msm8952_tfa9874_dai_links;\n"
       "\t\tfor (i = 0; i < len1; i++) {\n"
       "\t\t\tif (dailink[i].id != MSM_BACKEND_DAI_QUATERNARY_MI2S_RX)\n"
       "\t\t\t\tcontinue;\n"
       "\t\t\tdailink[i].codec_name = \"tfa98xx.2-0034\";\n"
       "\t\t\tdailink[i].codec_dai_name = \"tfa98xx-aif-2-34\";\n"
       "\t\t}\n"
       "\t} else ")
assert s.count(anchor) == 1
s = s.replace(anchor, new + anchor.lstrip("\t"))
open(p, "w").write(s)
print("patched")
