.DEFAULT_GOAL := help
.PHONY: help venv install run jpg png 3x4 clean clean-venv distclean

# Environment & tooling
PYTHON ?= python3
VENV ?= .venv
VENV_PYTHON := $(VENV)/bin/python
VENV_PIP := $(VENV)/bin/pip
RUN_PYTHON = $(if $(wildcard $(VENV_PYTHON)),$(VENV_PYTHON),$(PYTHON))
SCRIPT := id_photo_grid.py

# Configurable CLI parameters (defaults match README.md)
INPUT ?= input.jpg
OUTPUT ?= output_grid.jpg
SHEET ?= 4x6in
PHOTO ?= 4x6cm
DPI ?= 600
QUALITY ?= 100
NO_SUBSAMPLING ?= 0
PNG_COMPRESS ?= 6
GAP_MM ?= 1.7
MIN_MARGIN_MM ?= 3.0
NO_GUIDES ?= 0

# Recursively expanded so target-specific overrides apply at recipe time
FLAGS = --sheet "$(SHEET)" \
  --photo "$(PHOTO)" \
  --dpi "$(DPI)" \
  --quality "$(QUALITY)" \
  --png-compress "$(PNG_COMPRESS)" \
  --gap-mm "$(GAP_MM)" \
  --min-margin-mm "$(MIN_MARGIN_MM)" \
  $(if $(filter 1 true yes,$(NO_SUBSAMPLING)),--no-subsampling) \
  $(if $(filter 1 true yes,$(NO_GUIDES)),--no-guides)

help:
	@echo "id-photo-grid Makefile"
	@echo ""
	@echo "Targets:"
	@echo "  make venv          Create virtual environment in $(VENV)"
	@echo "  make install       Create $(VENV) (if missing) and install requirements.txt"
	@echo "  make run           Run $(SCRIPT) with current variables"
	@echo "  make jpg           Preset: 4x6in sheet, 4x6cm photo, 600 DPI, JPEG quality 100, --no-subsampling"
	@echo "  make png           Preset: lossless PNG output -> output_grid.png"
	@echo "  make 3x4           Preset: 5x7in sheet, 3x4cm photo, 600 DPI -> output_3x4.jpg"
	@echo "  make clean         Remove default output files and __pycache__"
	@echo "  make clean-venv    Remove $(VENV)"
	@echo "  make distclean     Run clean and clean-venv"
	@echo ""
	@echo "Variables (with defaults):"
	@echo "  INPUT=$(INPUT)  OUTPUT=$(OUTPUT)"
	@echo "  SHEET=$(SHEET)  PHOTO=$(PHOTO)  DPI=$(DPI)"
	@echo "  QUALITY=$(QUALITY)  NO_SUBSAMPLING=$(NO_SUBSAMPLING)  PNG_COMPRESS=$(PNG_COMPRESS)"
	@echo "  GAP_MM=$(GAP_MM)  MIN_MARGIN_MM=$(MIN_MARGIN_MM)  NO_GUIDES=$(NO_GUIDES)"
	@echo ""
	@echo "Examples:"
	@echo "  make install"
	@echo "  make jpg INPUT=photo.jpg"
	@echo "  make png INPUT=photo.jpg"
	@echo "  make 3x4 INPUT=photo.jpg"
	@echo "  make run INPUT=photo.jpg SHEET=a4 PHOTO=3.5x4.5cm DPI=600 NO_SUBSAMPLING=1"

$(VENV_PYTHON):
	$(PYTHON) -m venv "$(VENV)"

venv: $(VENV_PYTHON)

install: $(VENV_PYTHON)
	"$(VENV_PIP)" install -r requirements.txt

run:
	"$(RUN_PYTHON)" "$(SCRIPT)" "$(INPUT)" -o "$(OUTPUT)" $(FLAGS)

jpg: OUTPUT = output_grid.jpg
jpg: NO_SUBSAMPLING = 1
jpg: run

png: OUTPUT = output_grid.png
png: run

3x4: OUTPUT = output_3x4.jpg
3x4: SHEET = 5x7in
3x4: PHOTO = 3x4cm
3x4: run

clean:
	rm -f output_grid.jpg output_grid.png output_3x4.jpg
	rm -rf __pycache__

clean-venv:
	rm -rf "$(VENV)"

distclean: clean clean-venv
