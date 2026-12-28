# Include from a project's Makefile. With GCDEV=1 it adds the runtime and the linker hooks; without it, nothing.
GCDEV_DIR := $(dir $(lastword $(MAKEFILE_LIST)))
GCDEV_CFLAGS := -I$(GCDEV_DIR)
ifdef GCDEV
GCDEV_CFLAGS += -DGCDEV
GCDEV_SOURCES := $(GCDEV_DIR)gcdev.c
GCDEV_HOOKS := c_decrementer_handler c_default_exceptionhandler GX_Begin GX_CallDispList PAD_ScanPads PAD_ButtonsHeld PAD_ButtonsDown PAD_ButtonsUp PAD_StickX PAD_StickY PAD_SubStickX PAD_SubStickY PAD_TriggerL PAD_TriggerR
GCDEV_LDFLAGS := $(foreach h,$(GCDEV_HOOKS),-Wl,--wrap=$(h))
GCDEV_LIBS := -lbba
endif
