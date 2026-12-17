LAB ?= 1
HZ ?= 1000
IMAGE ?= labs
ifeq ($(OS),Windows_NT)
DOCKER_USER :=
else
DOCKER_USER := --user $(shell id -u):$(shell id -g)
endif
.PHONY: image build test flash monitor
image:
	docker build -t $(IMAGE) docker
build:
	docker run --rm -v "$(CURDIR):/workspace" -w /workspace $(DOCKER_USER) $(IMAGE) python3 tools/build.py $(LAB) --hz $(HZ)
test:
	docker run --rm -v "$(CURDIR):/workspace" -w /workspace $(DOCKER_USER) $(IMAGE) python3 tools/test.py
flash:
	wokwi-cli . --timeout 10000
monitor:
	wokwi-cli . --timeout 0
