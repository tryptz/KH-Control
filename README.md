# KH Control

**Control, measure and tune your Neumann KH 80 DSP speakers from your PC.**

![The Volume page: both speakers, the volume, and how they sound at your chair](docs/volume.jpg)

## What it's for

The KH 80 has a full EQ inside, but no knobs to reach it. And every room changes the sound: some bass notes boom, others vanish.

KH Control lets you see what your room does and correct it inside the speakers, so the fix applies to everything you play.

1. **Measure** what you really hear, with a measurement mic at your chair.
2. **Press AutoEq** to get an EQ that evens it out.
3. **Measure again** to check that it worked.

It's also handy every day: volume, mute and dim for both speakers in one place.

You need two KH 80 DSP speakers on a wired network. Measuring also needs a measurement mic and an audio interface.

> Unofficial. Not made or supported by Neumann. Use at your own risk.

## What's inside

### DSP studio: shape the sound

![DSP studio: AutoEq has just evened out the bass of the left speaker](docs/dsp-studio.jpg)

- 10 EQ bands per speaker. Drag the dots or the faders.
- **AutoEq** lowers peaks and fills dips. It works from 45 to 250 Hz, or any range you choose.
- Before and after on the same graph: the thin line is your room, the bold line is your room with EQ.
- Two profiles (A and B) to compare by ear, undo, and house curves for the sound you like.

### Measure: see what you hear

![Measure: left and right speaker compared](docs/measure.jpg)

- One button measures both speakers.
- Frequency, phase, reflections, decay, distortion and more, plus a before/after view.
- Loads your mic's calibration file, works with ASIO interfaces, and shows REW measurements too.

### Room: find the best spot

![Room: a 3D room to scale, with speakers, desk, panels and sofa](docs/room.jpg)

- A 3D model of your room. Type the sizes or drag things around.
- See where sound bounces, and try panels and bass traps before you buy them.
- Predicts the bass at your chair, and works out the delay each speaker needs.

### Presets and settings

Save sounds and switch between them, store them in the speaker, set the logo brightness and standby, and lock your calibration.

*All pictures show practice mode, with pretend speakers and a pretend room.*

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

AutoEq uses the algorithm from [Tryptify](https://github.com/tryptz/Tryptify). Typeface: [Inter](https://rsms.me/inter/), © The Inter Project Authors, SIL Open Font License 1.1. Neumann and KH 80 are trademarks of their owner.
