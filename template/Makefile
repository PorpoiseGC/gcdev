# `make` builds the release, `make GCDEV=1` the instrumented build, `make unit` runs the tests that need no GameCube.
NAME := @NAME@
OGC  := /opt/devkitpro/libogc2/gamecube
LIBS :=
include lib/gcdev/gcdev.mk

OUT  := $(NAME)$(if $(GCDEV),-dev)
OBJ  := build$(if $(GCDEV),-dev)
SRC  := $(wildcard source/*.c) $(GCDEV_SOURCES)
OBJS := $(addprefix $(OBJ)/,$(notdir $(SRC:.c=.o)))
ARCH := -DGEKKO -mogc -mcpu=750 -meabi -mhard-float
CFLAGS := -g -O2 -Wall -Wextra -Wno-unused-parameter $(ARCH) -I$(OGC)/include -MMD -MP $(GCDEV_CFLAGS)
VPATH := source $(GCDEV_DIR)

$(OUT).elf: $(OBJS)
	powerpc-eabi-gcc $(ARCH) -g $^ $(GCDEV_LDFLAGS) -L$(OGC)/lib $(LIBS) $(GCDEV_LIBS) -logc -lm -o $@
	elf2dol $@ $(OUT).dol
$(OBJ)/%.o: %.c Makefile | $(OBJ)
	powerpc-eabi-gcc $(CFLAGS) -c $< -o $@
$(OBJ):
	mkdir -p $@

# The compiler of this computer, with checks for bad memory use and undefined behaviour
unit:
	@mkdir -p build-unit
	cc -std=gnu11 -g -Wall -Wextra -fsanitize=address,undefined -fno-sanitize-recover=all -Isource tests/*.c source/game.c -lm -o build-unit/tests
	./build-unit/tests

clean:
	rm -rf build build-dev build-unit $(NAME).elf $(NAME).dol $(NAME)-dev.elf $(NAME)-dev.dol
.PHONY: unit clean
-include $(OBJS:.o=.d)
