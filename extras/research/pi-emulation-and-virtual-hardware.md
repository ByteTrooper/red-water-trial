# Pi 5 emulation and virtual hardware assembly (research, 2026-12-12)

Verified = I opened the page. Unverified = from general knowledge or search snippets only.

## Bottom line
- Nothing runs real Linux Python on a virtual wiring diagram of a Pi 5 + I2S mic + amp + speaker. Wokwi runs firmware for MCUs only. Velxio is the only thing that claims Linux-on-a-wired-board, and only a Pi 3 in beta.
- Best approach: two layers. (1) Hardware-abstraction layer in our code (Mic, Speaker, Led, Button interfaces; fake file/loopback drivers on the laptop, ALSA/gpiozero drivers on the Pi). (2) Wiring diagram in Fritzing/KiCad for the build; correctness in the existing Docker arm64 container; timing and audio on real hardware or an Arm cloud VM with honest caveats.

## A1. Emulating Pi 5 / Pi OS

| Option | Verified facts | Shows | Cannot show |
|---|---|---|---|
| Docker + qemu binfmt (current) | linux/arm64 user-mode emulation | aarch64 wheels, ABI, dependency/build correctness | timing (5-20x slower, uneven), audio hardware, kernel, GPIO |
| Full-system qemu `raspi` machines | QEMU docs list raspi0, 1ap, 2b, 3ap, 3b, 4b. **No raspi5** (Feb 2025 patch series adds Pi 5 table entries but says the BCM2712 SoC is not modelled, so they cannot be instantiated; later merges unverified). PWM listed as missing; audio/I2S not mentioned in the page | Booting a Pi OS kernel on 3b/4b, systemd, services | Pi 5 (RP1, BCM2712), I2S, real audio, real timing |
| qemu `virt` machine + aarch64 Pi OS userland/rootfs | `virt` is generic; boot your own arm64 kernel (or Debian arm64 cloud image) | Full Linux userland as a VM, systemd, ALSA stack | Pi-specific kernel/device tree, RP1 peripherals |
| virtio-sound (`-audio driver=pa,model=virtio`, or `-device virtio-sound-pci,audiodev=...`) | Verified: needs guest `CONFIG_SND_VIRTIO`; first stream playback, optional second capture; stereo only; jacks/chmaps unimplemented; page says nothing on latency | Our app opening an ALSA capture/playback device and exchanging PCM with the host mic/speaker; format, sample rate, stream handling | Real latency: adds host audio-server buffering plus emulated-CPU scheduling. I2S/codec/DMA behaviour. Do not quote numbers from it |
| Renode | Verified from board list: no Raspberry Pi board; I2S exists only for MCU/RISC-V/Zynq-type platforms; no ARM64 Linux Pi | MCU firmware, I2S peripherals on supported SoCs | Pi 5 Linux, our Python app |
| Velxio (open source simulator) | Per CNX article: Arduino, Pico, ESP32 plus a Pi 3 via QEMU, beta; the author could not get a console or Python samples running; AGPLv3 or commercial. Search snippet claims Pi 4/5 in docs (unverified) | Possibly a wiring canvas around a Pi 3 | Anything audio; not reliable |
| balena / balenaEngine | Unverified; balena provides fleet/OS tooling and arm64 build, not hardware emulation | Deploying same container to a real Pi | emulation of any hardware |
| Cloud Arm instances | Pi 5 = 4x Cortex-A76 @ 2.4 GHz. AWS Graviton2 / Ampere Altra use Neoverse N1 (A76-derived) and Graviton3 uses V1 (unverified, AWS page I opened did not name cores). Pi hosting (e.g. Mythic Beasts) exists but I could not verify current Pi 5 offering (page 404) | Realistic single-thread CPU speed, native arm64 execution, CI | Audio hardware, thermals (Pi 5 throttles; use the Active Cooler), SD-card I/O, kernel/driver differences. Cloud has no sound card |

Honest approximation of Pi 5 speed on an x86 or Arm cloud box:
- Run natively on Arm (N1-class instance), 4 vCPUs, pin with `taskset`/cgroup `cpuset` to 4 cores, cap with `docker run --cpus=4 --memory=8g` (Pi 5 has 4 or 8 GB). Calibrate: run a fixed benchmark (e.g. your model inference, `sysbench cpu`) on a real Pi once and scale CPU limit until the numbers match.
- Under qemu binfmt, do not use wall-clock timing for anything.

What each can say about audio latency (plain version):
- Docker/qemu user-mode, full-system qemu, virtio-sound: nothing trustworthy. They only prove the audio code path works.
- Cloud Arm VM: CPU-bound pipeline stages (VAD, STT, TTS compute) are representative; capture-to-playback latency is not.
- Only the real Pi with the real I2S/USB audio path gives round-trip latency. Measure with a loopback (speaker next to mic, click, timestamp) and record ALSA period size x periods as the floor.

## A2. Virtual assembly of parts and wires

| Tool | What it does | Runs Linux Python on the wiring? |
|---|---|---|
| Wokwi | Verified supported list: AVR (Uno/Nano/Mega/ATtiny), ESP32 family, STM32 (C031, L031, F103), Raspberry Pi Pico (RP2040) and Pico 2 (RP2350). No Pi SBC, no Linux, no INMP441/MAX98357 on the list. | No. MCU firmware only (MicroPython/C on a Pico). |
| Tinkercad Circuits | Browser circuits for Arduino/micro:bit style boards (my page fetch returned nothing, knowledge-based) | No |
| Fritzing | Breadboard/schematic/PCB drawing; has Pi 3 and older Pi parts, no Pi 5 in core (checked repo list); community INMP441 part exists | No, drawing only |
| KiCad | Schematic and PCB; 3D viewer; STEP via packages3D | No (ngspice simulates analog only) |
| Renode | Co-simulation of MCU/SoC platforms | No Pi board; not our stack |
| SimulIDE | MCU (AVR/PIC) + circuit simulator (page redirected; knowledge-based) | No |
| CircuitJS (Falstad) | Analog/digital circuit maths | No |
| Cirkit Designer | Browser diagram/simulation for Arduino-class boards (knowledge-based, not opened) | No |
| Velxio | See above: claims QEMU Pi 3, beta, unreliable | Barely, Pi 3 only |

Verdict: no tool runs our full software on a virtual Pi 5 wiring diagram. They either draw (Fritzing, KiCad, Cirkit, Tinkercad) or simulate microcontroller firmware (Wokwi, SimulIDE, Renode).

## Recommended two-layer approach
1. Code: define small interfaces `AudioIn`, `AudioOut`, `Led`, `Button`. Real drivers: `sounddevice`/ALSA, `gpiozero` or `rpi-lgpio` (Pi 5 needs lgpio, RPi.GPIO does not work on Pi 5), `rpi_ws281x`/SPI for NeoPixels. Fake drivers: WAV file source, null/file sink, in-memory GPIO with a test API and a timestamped event log. Select by env var. Same FastAPI app on both.
2. Environments: laptop (fakes, fast tests) -> Docker arm64 (build/dep correctness) -> optional Arm cloud VM pinned to 4 cores (CPU timing) -> real Pi 5 (audio latency, thermals, I2S). Optionally add qemu `virt` + virtio-sound for an "opens a real ALSA device" smoke test.
3. Wiring: draw in Fritzing (Pi 3 SVG as stand-in, INMP441 part) or KiCad, keep the pin map (I2S: GPIO18 BCLK, 19 LRCLK, 20 DIN, 21 DOUT) in one config that the drivers also read, so diagram and code cannot drift. Assets for a 3D mock-up are in `../assets/hardware/`.
4. Pi 5 I2S note: enable via `dtparam=i2s=on` plus an overlay (e.g. `googlevoicehat-soundcard` or `max98357a`/`i2s-mmap` combos); INMP441 needs a capture overlay. Unverified, check Raspberry Pi docs when wiring.

## Sources opened
docs.wokwi.com (+ supported-hardware), qemu.org raspi and virtio-snd docs, renode.readthedocs.io supported boards, cnx-software Velxio article (2026-04-04), pip.raspberrypi.com, wiki.seeedstudio.com, GitHub adafruit/Adafruit_CAD_Parts, fritzing/fritzing-parts, wokwi/wokwi-elements, kicad-packages3D on GitLab, patchew QEMU raspi series (search snippet).
