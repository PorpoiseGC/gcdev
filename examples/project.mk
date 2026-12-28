# A small Makefile body for a libogc2 program: set NAME, then include this. `make` gives the release build, `make GCDEV=1` the instrumented one.
include $(dir $(lastword $(MAKEFILE_LIST)))../lib/gcdev.mk
OGC := /opt/devkitpro/libogc2/gamecube
OUT := $(NAME)$(if $(GCDEV),-dev)
OBJ := build$(if $(GCDEV),-dev)
SRC := $(wildcard source/*.c) $(GCDEV_SOURCES)
OBJS := $(addprefix $(OBJ)/,$(notdir $(SRC:.c=.o)))
ARCH := -DGEKKO -mogc -mcpu=750 -meabi -mhard-float
CFLAGS := -g -O2 -Wall -Wextra -Wno-unused-parameter $(ARCH) -I$(OGC)/include -MMD -MP $(GCDEV_CFLAGS)
VPATH := source $(GCDEV_DIR)
$(OUT).elf: $(OBJS)
	powerpc-eabi-gcc $(ARCH) -g $^ $(GCDEV_LDFLAGS) -L$(OGC)/lib $(LIBS) $(GCDEV_LIBS) -logc -lm -o $@
	elf2dol $@ $(OUT).dol
$(OBJ)/%.o: %.c | $(OBJ) ; powerpc-eabi-gcc $(CFLAGS) -c $< -o $@
$(OBJ): ; mkdir -p $@
clean: ; rm -rf build build-dev $(NAME).elf $(NAME).dol $(NAME)-dev.elf $(NAME)-dev.dol
.PHONY: clean
-include $(OBJS:.o=.d)
