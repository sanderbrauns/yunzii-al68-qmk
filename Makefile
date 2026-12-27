QMK_HOME  ?= /srv/GIT/qmk_firmware
VIAL_HOME ?= /srv/GIT/vial-qmk
QMK_VENV  ?= $(HOME)/.local/qmk-venv/bin
QMK_BIN   := $(shell command -v qmk 2>/dev/null || echo $(QMK_VENV)/qmk)
USERSPACE := $(CURDIR)

KB := yunzii/al68
VIA_BIN  := yunzii_al68_via.bin
VIAL_BIN := yunzii_al68_vial.bin

.PHONY: all verify build build-vial flash flash-vial clean

all: verify build build-vial

verify:
	@QMK_HOME=$(QMK_HOME) python3 scripts/verify_via_json.py

build: verify
	@mkdir -p build
	cd $(QMK_HOME) && PATH="$(QMK_VENV):$$PATH" QMK_USERSPACE="$(USERSPACE)" $(QMK_BIN) compile -kb $(KB) -km via
	@cp -f $(USERSPACE)/$(VIA_BIN) build/$(VIA_BIN) 2>/dev/null || cp -f $(QMK_HOME)/$(VIA_BIN) build/$(VIA_BIN)
	@rm -f $(USERSPACE)/$(VIA_BIN) $(QMK_HOME)/$(VIA_BIN)
	@ls -lh build/$(VIA_BIN)

build-vial:
	@mkdir -p build
	cd $(VIAL_HOME) && PATH="$(QMK_VENV):$$PATH" QMK_USERSPACE="$(USERSPACE)" $(QMK_BIN) compile -kb $(KB) -km vial
	@cp -f $(USERSPACE)/$(VIAL_BIN) build/$(VIAL_BIN) 2>/dev/null || cp -f $(VIAL_HOME)/$(VIAL_BIN) build/$(VIAL_BIN)
	@rm -f $(USERSPACE)/$(VIAL_BIN) $(VIAL_HOME)/$(VIAL_BIN)
	@ls -lh build/$(VIAL_BIN)

flash: build
	@echo "Put the AL68 in STM32 DFU bootloader mode (Fn+/, hold Enter while plugging in, or PCB reset button)..."
	dfu-util -a 2 -d 1EAF:0003 -D build/$(VIA_BIN)

flash-vial: build-vial
	@echo "Put the AL68 in STM32 DFU bootloader mode (Fn+/, hold Enter while plugging in, or PCB reset button)..."
	dfu-util -a 2 -d 1EAF:0003 -D build/$(VIAL_BIN)

clean:
	rm -rf build
	cd $(QMK_HOME) && PATH="$(QMK_VENV):$$PATH" $(QMK_BIN) clean
	cd $(VIAL_HOME) && PATH="$(QMK_VENV):$$PATH" $(QMK_BIN) clean
