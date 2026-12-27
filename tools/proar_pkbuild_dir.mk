# Copyright 2026 Bl00mingR0se
# SPDX-License-Identifier: Apache-2.0
# Runs scripts/Makefile.build for one folder (D) and prints the lists it made. proar_pkbuild and GNU make read this same file.
obj := $(D)
need-builtin := 1
need-modorder := 1

# the top folder takes three lists from the architecture's Makefile
ifeq ($(obj),.)
core-y :=
libs-y := lib/
drivers-y :=
include $(srctree)/arch/$(SRCARCH)/Makefile
ARCH_CORE := $(core-y)
ARCH_LIB := $(filter %/,$(libs-y))
ARCH_DRIVERS := $(drivers-y)
endif

# the kernel's own per-folder rules: this is where the lists are made
include $(srctree)/scripts/Makefile.build

$(info real-obj-y: $(real-obj-y))
$(info real-obj-m: $(real-obj-m))
$(info lib-y: $(lib-y))
$(info multi-obj-ym: $(multi-obj-ym))
$(info subdir-ym: $(subdir-ym))
$(info ccflags-y: $(strip $(ccflags-y)))
$(info subdir-ccflags-y: $(strip $(subdir-ccflags-y)))
$(info asflags-y: $(strip $(asflags-y)))
$(info rustflags-y: $(strip $(rustflags-y)))

# flags that apply to one object only
pk-name = $(patsubst $(obj)/%,%,$(1))
$(foreach o,$(sort $(real-obj-y) $(real-obj-m) $(lib-y)),\
	$(if $(strip $(CFLAGS_$(call pk-name,$(o)))),$(info CFLAGS $(o): $(strip $(CFLAGS_$(call pk-name,$(o))))))\
	$(if $(strip $(CFLAGS_REMOVE_$(call pk-name,$(o)))),$(info CFLAGS_REMOVE $(o): $(strip $(CFLAGS_REMOVE_$(call pk-name,$(o))))))\
	$(if $(strip $(AFLAGS_$(call pk-name,$(o)))),$(info AFLAGS $(o): $(strip $(AFLAGS_$(call pk-name,$(o))))))\
	$(if $(strip $(RUSTFLAGS_$(call pk-name,$(o)))),$(info RUSTFLAGS $(o): $(strip $(RUSTFLAGS_$(call pk-name,$(o)))))))
__pk: ;
