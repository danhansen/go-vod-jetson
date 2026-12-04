IMAGE ?= ghcr.io/danhansen/go-vod-jetson:11.1.4-l4t36.5.2-r5
MEMORIES_SRC := $(abspath source)
COMMIT := e7afbb40b59bf4cd2341871fdb2ddc94068cfd58
PAYLOAD := $(abspath payloads)
export TMPDIR := $(abspath tmp)
.PHONY: image packages
image: inputs
	podman build --platform linux/arm64 --layers --memory=1500m --memory-swap=1500m --cpu-period=100000 --cpu-quota=200000 -f recipe/Containerfile -t $(IMAGE) .
.PHONY: inputs test
inputs: packages payloads/ffmpeg-9.0.2.tar.xz payloads/nvmpi.patch payloads/go-vod payloads/go-vod.LICENSE
packages: | payloads tmp
	set -eu; while read -r file digest url; do \
	  if ! echo "$$digest  payloads/$$file" | sha256sum --status -c -; then \
	    curl --fail --location --retry 3 -o "payloads/$$file.part" "$$url"; \
	    echo "$$digest  payloads/$$file.part" | sha256sum -c -; mv "payloads/$$file.part" "payloads/$$file"; \
	  fi; done < recipe/packages.lock
payloads tmp:
	install -d -m 700 $@
payloads/ffmpeg-9.0.2.tar.xz: | payloads
	curl -fL --retry 3 -o $@.part https://ffmpeg.org/releases/ffmpeg-9.0.2.tar.xz
	mv $@.part $@
payloads/nvmpi.patch: | payloads
	curl -fL --retry 3 -o $@.part https://raw.githubusercontent.com/gjrtimmer/jetson-ffmpeg/c36aadc7d3f2faed8a02eabb3ecb19d3730ea81b/ffmpeg/patches/ffmpeg9.0_nvmpi.patch
	mv $@.part $@
source/.git/jetson-$(COMMIT): | tmp
	git init source
	git -C source fetch --depth 1 https://github.com/danhansen/memories.git $(COMMIT)
	git -C source checkout --detach $(COMMIT)
	touch $@
payloads/go-vod: source/.git/jetson-$(COMMIT) | payloads
	cd "$(MEMORIES_SRC)/go-vod" && CGO_ENABLED=0 GOOS=linux GOARCH=arm64 go build -trimpath -buildvcs=false -ldflags='-s -w' -o "$(PAYLOAD)/go-vod" .
payloads/go-vod.LICENSE: source/.git/jetson-$(COMMIT) | payloads
	cp "$(MEMORIES_SRC)/go-vod/LICENSE" $@
test: source/.git/jetson-$(COMMIT)
	cd "$(MEMORIES_SRC)/go-vod" && go test ./...

CHECK ?= $(abspath test/check-hls)
CLIP ?= $(abspath test/fixture.mp4)
DECODE_DEVICE ?= --device /dev/null:/dev/v4l2-nvdec
ENCODE_DEVICE ?= --device /dev/null:/dev/v4l2-nvenc
DEVICES = --device /dev/dri/renderD128 --device /dev/host1x-fence --device /dev/nvmap --device /dev/nvsciipc --device /dev/nvgpu/igpu0/ctrl --device /dev/nvgpu/igpu0/power $(DECODE_DEVICE) $(ENCODE_DEVICE)
.PHONY: smoke
smoke: | tmp
	test -x "$(CHECK)" && test -f "$(CLIP)"
	podman run --rm --network none $(DEVICES) --group-add keep-groups --security-opt label=disable --security-opt no-new-privileges --cap-drop ALL -v "$(CLIP):/fixture.mp4:ro" -v "$(CHECK):/check-hls:ro" -v "$(TMPDIR):/work" -e TMPDIR=/work -e VOD_TEST_HDR -e VOD_TEST_MODE -e VOD_TEST_CLIP=/fixture.mp4 --entrypoint /check-hls $(IMAGE) -test.v -test.timeout 2m
