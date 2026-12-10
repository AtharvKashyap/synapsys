# Project notes for coding assistants and new team members

Accumulated working knowledge from building SynapSys (Oct-Dec 2026). If you use an AI coding
assistant on this repo, have it read this file and [HANDOVER.md](HANDOVER.md) first. Status and
the plan to completion live in HANDOVER; this file holds the rules, facts and gotchas that are
easy to get wrong.

## 1. Rules that keep the results valid

* **The Python decoder is the source of truth and is frozen (reference v1, tag `python-ref-v1`).**
  `tests/test_frozen_reference.py` pins its settings, filter coefficients and every fixture
  output. Changing behaviour (channels, window, harmonics, filter) is a deliberate v2: change it,
  regenerate fixtures (`scripts/make_fixtures.py`), update the frozen test, re-run the C++ and
  on-chip checks, record the evidence. Never change the algorithm and the language/platform in
  the same step.
* **The C++ port must reproduce Python** (fixtures in `fixtures/`): Björck-Golub SVD/QR CCA, no
  covariance inversion, no regularisation; references restart at t = 0 each window.
* **Thresholds (`confidence_threshold`, `margin_threshold`) stay `null` until calibrated on our
  own recordings** (calibration split only). Never tune on the test split, never take human
  thresholds from synthetic or Wang data. The tolerated false commands per minute
  (`--max-rest-commands-per-min`) is a team decision, not a coding choice.
* Recordings carry `true_label` (target or `REST`) and `metadata.split`
  (`calibration` | `test` | `pilot`). `calibrate_thresholds.py` refuses `test`;
  `evaluate_heldout.py` accepts only `test` and is run once.
* **Standard CCA is not trained.** Do not describe it as a model fit to data.
* `mode: zero_phase` filtering is offline-only; the device is `causal` and filters the stream
  continuously (offline evaluation: filter the whole epoch causally, then crop the window).
* **Wang benchmark ≠ SynapSys.** It has no 8.571 Hz target (0.2 Hz grid, 8-15.8 Hz), was
  recorded on 50 Hz mains (its config disables the 60 Hz notch), and its trials must never be
  relabelled YES/NO/HELP. Benchmark accuracy validates the generic CCA, not the 85 % requirement.
* The live demo's gate T = 0.42 (`live_demo/`) is a demo-only setting chosen on Wang data; it is
  not a SynapSys threshold and never goes into `configs/`.

## 2. Code conventions

* EEG arrays: `(n_channels, n_samples)`, float64, **volts**. Select channels **by name**, never
  by position (recordings now carry all 8 headset channels; the decoder picks its 4 by name).
* Class order = insertion order of `targets` in the config. YAML labels must be quoted
  (`"YES"`, `"NO"`): YAML 1.1 reads bare YES/NO as booleans.
* Project constants live in `configs/` only: targets YES 60/7 ≈ 8.571 Hz, NO 12 Hz, HELP 15 Hz;
  fs 250 Hz; channels O1, Oz, O2, POz; window 2.5 s; 2 harmonics.
* Loaders (`io/`) never filter or resample. Algorithm modules: pure functions, no plotting, no
  global state. Seeded randomness (`numpy.random.default_rng(seed)`) in synthetic code/tests.
* **Serial line formats are shared** by firmware (`serial_output.cpp`, `host_feed.cpp`) and
  Python (`io/serial_log.py`, `scripts/esp32_benchmark.py`, `firmware/tools/board_check.py`):
  `SSVEP {json}`, `RAW <seq> <uV ...>` (4 values, or one per ADS channel with the
  all-channel stream; names in the `raw_info` line), host-feed `B/S/E/Y`. Change both sides together.
* Raw EEG stays out of git (`data/` is ignored), with one exception: our own pilot recordings
  in `data/pilot/` (gzipped serial logs, volunteers by code only, e.g. S01; see its README).
  The Wang benchmark and anything derived from it are never committed. Evidence logs of test signals are fine
  (`firmware/reports/`). Results go under `results/<run_id>/` with config, run ID and per-trial
  predictions.

## 3. Repository and team workflow

* GitHub: private `AtharvKashyap/synapsys`, branch `main`. Team members edit the README directly
  on GitHub: **always pull before committing**, never overwrite remote commits.
* Commits and repository files carry no AI-tool attribution or AI-tool wording (team
  preference). Keep assistant instruction/memory files out of git: add them to your clone's
  `.git/info/exclude` (it is per clone, not shared).
* Ask before deleting build folders or caches: the main dev laptop is short on disk, and some
  build folders take minutes to recreate.
* Before claiming a firmware change works, run the regression set: replay self-test on the PCB
  (`firmware/tools/wroom32.sh replay PORT` + `board_check.py --stage replay`), the S3 firmware in
  QEMU (`firmware/tools/run_qemu.sh`), `pytest -q`, and build the live-demo firmware.

## 4. Hardware facts (team PCB, verified 2026-12-05)

* **The PCB is a classic ESP32 (ESP32-WROOM-32), not the ESP32-S3** the firmware was first
  written for. Build with `-D IDF_TARGET=esp32` + `sdkconfig.wroom32.defaults` (the scripts do
  this). GPIO 6-11 are the module's flash: never use them (the build refuses).
* USB-C → CH340C → UART0 (`/dev/cu.usbserial-*` on macOS); auto-reset works, no buttons.
* ADS1299 pins (from the PCB netlist, confirmed on the board): DIN IO23, DOUT IO19, SCLK IO18,
  CS IO5, DRDY IO27, START IO14, RESET IO12, PWDN IO13. **IO12 is a boot strapping pin**: it must
  be low at power-up (1.8 V flash otherwise) — never pull RESET up.
* Power from one 5 V net: AMS1117 3.3 V, TLV70025 +2.5 V (AVDD), LM2664 + TPS72325 −2.5 V
  (AVSS); bipolar ±2.5 V, so BIASREF = GND and VREF = 4.5 V. **USB alone powers the ADS1299.**
  Test pads: U18 5 V, U19 GND, U13 AVDD, U15 AVSS, U11 −5 V, U23 battery.
* The schematic's net names mislead (ADS-side "net_gpio1/2/3", SRB pins called
  "NET_GPIO5/6"); read the final PCB netlist (`hardware/pcb/`). Parsing tip for EasyEDA
  Standard JSON: footprints are `LIB~...` shapes split by `#@$`; the reference is the
  `TEXT~P~` sub-shape, pads are `PAD~` with net at field 7 and pad number at field 8.
* Suspected battery-path flaw (untested): USB 5 V and the boost output are one net, so the
  SI2301 load switch sees its own boost output. Test before relying on the battery
  (HANDOVER §5.10). Check LiPo cable polarity (CN1 pin 1 = +) before plugging in.
* Measured: test signal 3.74 mV p-p (datasheet 3.75), shorted-input noise 0.135-0.141 µVrms
  (datasheet 0.14) on all 8 channels; ~4 ms per decision at 240 MHz, ~7 ms at 160 MHz (demo).
* Headset: back P1 P2 PO3 POz PO4 O1 Oz O2 → CH5 CH6 CH7 CH4 CH8 CH1 CH2 CH3
  (header "+" pins 8 6 4 10 2 16 14 12); front F1 → SRB1 (pin 19, reference),
  F2 → BIAS (pin 17). Decoder uses CH1-CH4 = O1 Oz O2 POz.
* The old **YD-ESP32-S3 dev board browns out whenever its radio starts** (hardware; Espressif's
  stock BLE example too). It works as a backup only with the Bluetooth-off build + the Mac BLE
  relay (`NO_BT=1 live_demo/firmware/build_flash.sh`, `feeder.app --relay`). The team PCB runs
  Bluetooth fine. ESP32-S3: on the board's COM connector, not the native USB one.

## 5. Gotchas that cost time

* **macOS built-in CH340 driver drops data** on the raw stream (~0.1 % of lines with 4
  channels, ~0.55 % with 8; any baud rate; the board drops nothing). Reading in big blocks did
  not help. Recording and device-vs-Python verification refuse gappy data, so install WCH's
  official CH34x driver first (HANDOVER §5.1). The live demo is unaffected (its link has CRC +
  retry), and so is the viewer.
* Only one program can hold a serial port; a leftover stage app or viewer causes
  "device reports readiness to read but returned no data" or a failed flash. Close it first.
* Baud rates: replay/host builds 115200; ADS (`ads_*`) builds 460800; live demo 921600.
  `record_serial.py` defaults to 921600: pass `--baud 460800` for the PCB ADS builds.
* `. ~/esp/esp-idf/export.sh` before `esptool.py` / `idf.py` (ESP-IDF v5.3.2). sdkconfig
  defaults only apply to a fresh sdkconfig: the scripts name each sdkconfig by a hash of its
  overlays, so editing an overlay gives a fresh one automatically.
* ESP-IDF option names differ per chip: the S3 BLE TX-power options (`BT_CTRL_DFT_TX_POWER_*`)
  don't exist on the classic ESP32, and the classic equivalent tried
  (`CONFIG_BTDM_BLE_DEFAULT_SC_PWR_LVL_N0`) did not take effect either, so the PCB demo runs
  at the default BLE TX power (it worked fine, including the 30-min soak).
* The repo sits in an iCloud-synced folder on the main laptop; iCloud re-hides files in
  dot-folders and Python 3.13 then skips the editable install. Fix used: the venv lives outside
  iCloud (`~/.venvs/synapsys-decoder`) with `.venv` as a symlink. iOS builds also fail code
  signing inside iCloud folders ("resource fork ... detritus"): `live_demo/ios/install_on_phone.sh`
  builds outside it. Free Apple-ID app installs expire after 7 days.
* PsychoPy stimulus: separate venv (`~/.venvs/synapsys-stimulus`, Python 3.11). On Retina Macs
  PsychoPy "pix" units are points, so the Wang-style screen draws in "norm" units; flicker is
  computed from the measured refresh rate (a MacBook is 120 Hz), not fixed frame counts.
* Wang data: S1-S3 under `data/benchmark/` (~640 MB; `scripts/fetch_benchmark.py`); more
  subjects can be fetched the same way. `scripts/compare_montages.py` takes several
  `--data-dir` folders.
* A spectral "power below 0.5 Hz" check on a ~5 s segment is ill-posed (0.2 Hz bins); use an
  injected-drift linearity test instead. Walkthrough SNR checks are dataset diagnostics, not
  classifier thresholds.

## 6. Habits that worked

* Stage gates with an explicit PASS criterion before moving on (power → talk → replay →
  demo → ADS ID → test signal → noise → electrodes); save every board capture as evidence and
  regenerate report figures from the saved logs, not by hand.
* Read the PCB netlist instead of trusting schematic labels or screenshots.
* For GUI tools, render a headless snapshot (`eeg_viewer.py --snapshot out.png`) and look at it
  before handing the window to a person.
* When a number looks wrong (e.g. a capture with too few samples), check the board's own health
  lines (uptime, produced, dropped) before blaming the analysis.
