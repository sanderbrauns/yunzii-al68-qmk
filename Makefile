QMK_HOME ?= /srv/GIT/qmk_firmware
QMK_VENV ?= $(HOME)/.local/qmk-venv/bin
QMK_BIN  := $(shell command -v qmk 2>/dev/null || echo $(QMK_VENV)/qmk)
USERSPACE := $(CURDIR)

KB := yunzii/al68
KM := via
BIN_NAME := yunzii_al68_via.bin

.PHONY: all build verify flash clean

all: verify build

verify:
	@QMK_HOME=$(QMK_HOME) python3 scripts/verify_via_json.py

build: verify
	@mkdir -p build
	cd $(QMK_HOME) && PATH="$(QMK_VENV):$$PATH" QMK_USERSPACE="$(USERSPACE)" $(QMK_BIN) compile -kb $(KB) -km $(KM)
	@cp -f $(USERSPACE)/$(BIN_NAME) build/$(BIN_NAME) 2>/dev/null || cp -f $(QMK_HOME)/$(BIN_NAME) build/$(BIN_NAME)
	@rm -f $(USERSPACE)/$(BIN_NAME) $(QMK_HOME)/$(BIN_NAME)
	@ls -lh build/$(BIN_NAME)

flash: build
	@echo "Put the AL68 in STM32 DFU bootloader mode (hold Enter while plugging in USB, press Fn+/, or press the PCB reset button)..."
	cd $(QMK_HOME) && PATH="$(QMK_VENV):$$PATH" QMK_USERSPACE="$(USERSPACE)" $(QMK_BIN) flash -kb $(KB) -km $(KM)

clean:
	rm -rf build
	cd $(QMK_HOME) && PATH="$(QMK_VENV):$$PATH" $(QMK_BIN) clean
