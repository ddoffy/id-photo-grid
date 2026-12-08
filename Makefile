.DEFAULT_GOAL := help
.PHONY: help venv install install-dev serve dev test run jpg png 3x4 check-port find-port container-build container-run container-stop service-install service-uninstall service-status service-logs clean clean-venv distclean

# Environment & tooling
PYTHON ?= python3
VENV ?= .venv
VENV_PYTHON := $(VENV)/bin/python
VENV_PIP := $(VENV)/bin/pip
RUN_PYTHON = $(if $(wildcard $(VENV_PYTHON)),$(VENV_PYTHON),$(PYTHON))
SCRIPT := id_photo_grid.py
HOST ?= 127.0.0.1
PORT ?= 8000

# Container & systemd Quadlet settings
CONTAINER_TOOL ?= podman
IMAGE_NAME ?= localhost/id-photo-grid:latest
CONTAINER_NAME ?= id-photo-grid
PUBLISH_HOST ?= 127.0.0.1
QUADLET_DIR ?= $(HOME)/.config/containers/systemd
ENV_FILE ?= $(HOME)/.config/id-photo-grid/env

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
	@echo "  make install-dev   Create $(VENV) (if missing) and install dev/test dependencies"
	@echo "  make serve         Start FastAPI backend + web UI at http://$(HOST):$(PORT)"
	@echo "  make dev           Start FastAPI backend + web UI with auto-reload"
	@echo "  make test          Run pytest test suite"
	@echo "  make check-port        Check if PORT ($(PORT)) is free across sockets, containers, and Quadlets"
	@echo "  make find-port         Print the first available port >= PORT ($(PORT))"
	@echo "  make container-build   Build container image ($(IMAGE_NAME)) with $(CONTAINER_TOOL)"
	@echo "  make container-run     Verify port (or PORT=auto) and run isolated container"
	@echo "  make container-stop    Stop and remove $(CONTAINER_NAME) container"
	@echo "  make service-install   Verify port (or PORT=auto), install & start Podman Quadlet service"
	@echo "  make service-uninstall Remove Podman Quadlet systemd service"
	@echo "  make service-status    Show systemd service status"
	@echo "  make service-logs      Follow systemd service logs"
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
	@echo "  HOST=$(HOST)  PORT=$(PORT) (supports PORT=auto for container-run/service-install)"
	@echo "  CONTAINER_TOOL=$(CONTAINER_TOOL)  IMAGE_NAME=$(IMAGE_NAME)  PUBLISH_HOST=$(PUBLISH_HOST)"
	@echo ""
	@echo "Examples:"
	@echo "  make install"
	@echo "  make dev"
	@echo "  make jpg INPUT=photo.jpg"
	@echo "  make png INPUT=photo.jpg"
	@echo "  make 3x4 INPUT=photo.jpg"
	@echo "  make run INPUT=photo.jpg SHEET=a4 PHOTO=3.5x4.5cm DPI=600 NO_SUBSAMPLING=1"

$(VENV_PYTHON):
	$(PYTHON) -m venv "$(VENV)"

venv: $(VENV_PYTHON)

install: $(VENV_PYTHON)
	"$(VENV_PIP)" install -r requirements.txt

install-dev: $(VENV_PYTHON)
	"$(VENV_PIP)" install -r requirements-dev.txt

serve:
	"$(RUN_PYTHON)" -m uvicorn backend.app:app --host "$(HOST)" --port "$(PORT)"

dev:
	"$(RUN_PYTHON)" -m uvicorn backend.app:app --host "$(HOST)" --port "$(PORT)" --reload

test:
	"$(RUN_PYTHON)" -m pytest -v

container-build:
	"$(CONTAINER_TOOL)" build -t "$(IMAGE_NAME)" .

check-port:
	"$(PYTHON)" scripts/check_port.py --port "$(PORT)" --host "$(PUBLISH_HOST)" --container-tool "$(CONTAINER_TOOL)"

find-port:
	"$(PYTHON)" scripts/check_port.py --find --port "$(PORT)" --host "$(PUBLISH_HOST)" --container-tool "$(CONTAINER_TOOL)"

container-run:
	@if [ "$(PORT)" = "auto" ]; then \
		TARGET_PORT=$$("$(PYTHON)" scripts/check_port.py --find --port 8000 --host "$(PUBLISH_HOST)" --container-tool "$(CONTAINER_TOOL)" --ignore-container "$(CONTAINER_NAME)" --ignore-quadlet "id-photo-grid.container"); \
	else \
		"$(PYTHON)" scripts/check_port.py --port "$(PORT)" --host "$(PUBLISH_HOST)" --container-tool "$(CONTAINER_TOOL)" --ignore-container "$(CONTAINER_NAME)" --ignore-quadlet "id-photo-grid.container"; \
		TARGET_PORT="$(PORT)"; \
	fi; \
	"$(CONTAINER_TOOL)" run -d --name "$(CONTAINER_NAME)" --replace \
		--read-only \
		--tmpfs /tmp:rw,noexec,nosuid,size=64m \
		--cap-drop=ALL \
		--security-opt=no-new-privileges:true \
		--memory=1g \
		--pids-limit=128 \
		$(if $(GEMINI_API_KEY),-e GEMINI_API_KEY,) \
		$(if $(GEMINI_MODEL),-e GEMINI_MODEL,) \
		$(if $(GEMINI_IMAGE_MODEL),-e GEMINI_IMAGE_MODEL,) \
		-p "$(PUBLISH_HOST):$$TARGET_PORT:8000" \
		"$(IMAGE_NAME)" && \
	echo "Running $(CONTAINER_NAME) at http://$(PUBLISH_HOST):$$TARGET_PORT"

container-stop:
	"$(CONTAINER_TOOL)" rm -f "$(CONTAINER_NAME)"

service-install:
	@if [ "$(PORT)" = "auto" ]; then \
		TARGET_PORT=$$("$(PYTHON)" scripts/check_port.py --find --port 8000 --host "$(PUBLISH_HOST)" --container-tool "$(CONTAINER_TOOL)" --ignore-container "$(CONTAINER_NAME)" --ignore-quadlet "id-photo-grid.container"); \
	else \
		"$(PYTHON)" scripts/check_port.py --port "$(PORT)" --host "$(PUBLISH_HOST)" --container-tool "$(CONTAINER_TOOL)" --ignore-container "$(CONTAINER_NAME)" --ignore-quadlet "id-photo-grid.container"; \
		TARGET_PORT="$(PORT)"; \
	fi; \
	mkdir -p "$(QUADLET_DIR)" "$(dir $(ENV_FILE))" && \
	( [ -f "$(ENV_FILE)" ] || (touch "$(ENV_FILE)" && chmod 600 "$(ENV_FILE)") ) && \
	sed -e "s|^PublishPort=.*|PublishPort=$(PUBLISH_HOST):$$TARGET_PORT:8000|" \
	    -e "s|^EnvironmentFile=.*|EnvironmentFile=$(ENV_FILE)|" \
	    deploy/id-photo-grid.container > "$(QUADLET_DIR)/id-photo-grid.container" && \
	systemctl --user daemon-reload && \
	systemctl --user restart id-photo-grid.service && \
	echo "Installed $(QUADLET_DIR)/id-photo-grid.container on $(PUBLISH_HOST):$$TARGET_PORT." && \
	echo "To auto-start at server boot before login, run: loginctl enable-linger $$USER"

service-uninstall:
	-systemctl --user stop id-photo-grid.service
	rm -f "$(QUADLET_DIR)/id-photo-grid.container"
	systemctl --user daemon-reload

service-status:
	systemctl --user status id-photo-grid.service --no-pager

service-logs:
	journalctl --user -u id-photo-grid.service -f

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
	rm -rf __pycache__ backend/__pycache__ tests/__pycache__ .pytest_cache

clean-venv:
	rm -rf "$(VENV)"

distclean: clean clean-venv
