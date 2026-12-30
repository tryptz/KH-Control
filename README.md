# KH Control

A Windows app for Neumann KH 80 DSP speakers: volume, EQ, room layout and measuring in one window.

Unofficial. Not made or supported by Neumann. Use at your own risk.

![The Volume page](docs/volume.jpg)

## What it does

- **Volume:** volume, mute and dim for both speakers, with input levels.
- **DSP studio:** a 10-band EQ you drag on the graph, for the left or right speaker. A/B profiles, undo, house curves, and AutoEq from a measurement (45 to 250 Hz, or any range you choose), with the algorithm from [Tryptify](https://github.com/tryptz/Tryptify).
- **Measure:** sweeps with a measurement mic, including ASIO interfaces. Frequency, phase, group delay, impulse, reflections, decay, waterfall and distortion. Measurements from REW show up too.
- **Room:** a 3D room to scale. Type or drag your sizes to see first reflections, room modes, predicted bass and the delay each speaker needs.
- **Presets and settings:** save sounds, store them in the speaker, logo brightness, standby, and a calibration lock.

| DSP studio | Room |
| --- | --- |
| ![DSP studio](docs/dsp-studio.jpg) | ![Room](docs/room.jpg) |

## Getting started

1. Download the zip from [Releases](../../releases) and unzip it somewhere permanent.
2. Connect both speakers and the PC to a plain network switch.
3. **Turn your music right down**, then set the switch on the back of each speaker to **NETWORK CONTROL**. The level knob stops applying, so loudness can jump.
4. Open `KH80 Control.exe`. Windows may warn about an unknown publisher because the app isn't signed.

No speakers nearby? `Practice Mode.bat` opens the app with two pretend ones. [README.txt](README.txt) has more help, including what to do if a speaker isn't found.

## Safety

- Each EQ band stops at ±15 dB and output level at 100 dB SPL.
- The limiter and firmware updates are never touched.
- The original settings are saved the first time a speaker is seen, so you can always go back.
- The app only listens on your own PC, and sends nothing to the internet.

## Run from source

Needs Windows and Python 3.10 or newer.

```
pip install -r requirements.txt
python app.py --practice
```

Leave out `--practice` to use real speakers. `build.bat` makes the `.exe` (also needs `pip install pyinstaller`).

```
python -m unittest test_dashboard test_measure
```

The tests only use pretend speakers.

| File | What it is |
| --- | --- |
| `app.py` | The window |
| `server.py` | Everything the page can ask for, on 127.0.0.1 only |
| `ssc.py` | Talks to the speakers (Sennheiser Sound Control, TCP port 45) |
| `measure.py`, `rew.py`, `rewparse.py` | Sweeps, analysis and reading REW files |
| `simulator.py` | The pretend speakers |
| `ui/` | The page: edit here, then run `python ui/build.py` to update `index.html` |

## Credits

Typeface: [Inter](https://rsms.me/inter/), © The Inter Project Authors, SIL Open Font License 1.1. Neumann and KH 80 are trademarks of their owner.
