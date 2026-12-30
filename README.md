# KH Control

**Control, measure and tune your Neumann KH 80 DSP speakers from your PC or Android phone.**

<a href="https://github.com/tryptz/KH-Control/releases/download/v1.1/KH-Control-Setup-1.1.exe"><img src="docs/download-windows.png" width="236" alt="Download for Windows"></a>
<a href="https://github.com/tryptz/KH-Control/releases/download/v1.1/KH-Control-1.1.apk"><img src="docs/download-android.png" width="236" alt="Download for Android"></a>

Windows 10 or 11, Android 8 or newer. [What's new](../../releases/latest)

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

![Measure: the left speaker before and after AutoEq](docs/measure.jpg)

*The same speaker before (blue) and after AutoEq (red), in practice mode's simulated room.*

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

### Practice mode: try it without speakers

Two pretend speakers in a simulated room, with measurements ready to look at. The room reacts to your EQ: press **AutoEq**, measure again, and see what changed.

*All pictures show practice mode. The speakers, the room and the measurements are simulated.*

## Getting started

1. Download `KH-Control-Setup-1.1.exe` from [Releases](../../releases) and run it. It installs for your Windows account, with no administrator needed. Used the zip version before? Setup offers to bring your measurements, presets and room along.
2. Connect both speakers and the PC to a plain network switch.
3. **Turn your music right down**, then set the switch on the back of each speaker to **NETWORK CONTROL**. The level knob stops applying, so loudness can jump.
4. Open **KH Control** from the Start menu. Windows may warn about an unknown publisher because the app isn't signed.

No speakers nearby? **KH Control practice** in the Start menu opens the app with two pretend ones. [README.txt](README.txt) has more help, including what to do if a speaker isn't found.

## On Android

The phone app is the same app with a simpler layout (Android 8 or newer). Download `KH-Control-1.1.apk` from [Releases](../../releases) and open it on your phone.

| Volume | EQ | Measure | Room |
| --- | --- | --- | --- |
| ![Volume on the phone](docs/phone-volume.jpg) | ![EQ on the phone](docs/phone-eq.jpg) | ![Measure on the phone](docs/phone-measure.jpg) | ![Room on the phone](docs/phone-room.jpg) |

There are two ways to connect:

**Through your PC (easiest).** The speakers stay wired to the PC, and the phone uses your Wi-Fi.

1. On the PC, open KH Control, go to **Settings > Phone** and switch it on. If Windows asks, allow it on private networks.
2. Press **Add a phone**. A 6-digit code appears.
3. On the phone, tap **Connect through PC** and type the code. You only do this once.

Keep KH Control open on the PC. Phone and PC then show the same measurements, EQ and presets, and **Measure** uses the PC's mic. No Wi-Fi at your desk? Turn on **Mobile hotspot** in Windows and join it with the phone.

**Without a PC.** Put the phone on Wi-Fi that belongs to the same network as the speakers, for example an access point plugged into the same switch. A speaker talks to one app at a time, so close KH Control on the PC first.

- **Measuring without a PC:** plug the audio interface that feeds the speakers into the phone by USB. A measurement mic on that interface is best. The phone's own mic only gives a rough idea.
- **No speakers nearby?** Tap **Try practice mode**.

The Android version is new, and hasn't been tested with real speakers yet.

## Safety

- Each EQ band stops at ±15 dB and output level at 100 dB SPL.
- The limiter and firmware updates are never touched.
- The original settings are saved the first time a speaker is seen, so you can always go back.
- The app sends nothing to the internet. It only listens on your own PC, unless you switch on the phone link. Then only phones you added with a code can control anything, and only from your home network.

## Run from source

Needs Windows and Python 3.10 or newer.

```
pip install -r requirements.txt
python app.py --practice
```

Leave out `--practice` to use real speakers. `installer/build.sh` makes the Windows setup program on Linux (or WSL). `build.bat` makes a single `.exe` on Windows instead (also needs `pip install pyinstaller`).

```
python -m unittest test_dashboard test_measure test_link
```

For Android (needs the Android SDK, JDK 17 or newer and Python 3.13), run `gradlew assembleDebug` in the `android` folder. It copies the shared files from this folder by itself.

The tests only use pretend speakers.

| File | What it is |
| --- | --- |
| `app.py` | The window |
| `server.py` | Everything the page can ask for, on 127.0.0.1 only |
| `ssc.py` | Talks to the speakers (Sennheiser Sound Control, TCP port 45) |
| `measure.py`, `rew.py`, `rewparse.py` | Sweeps, analysis and reading REW files |
| `link.py` | Lets the Android app connect through the PC |
| `simulator.py` | The pretend speakers |
| `android/` | The Android app: a window, Wi-Fi and audio around the same Python and page |
| `installer/` | Makes the Windows setup program |
| `ui/` | The page: edit here, then run `python ui/build.py` to update `index.html` |

## Credits

AutoEq uses the algorithm from [Tryptify](https://github.com/tryptz/Tryptify). Typeface: [Inter](https://rsms.me/inter/), © The Inter Project Authors, SIL Open Font License 1.1. Neumann and KH 80 are trademarks of their owner. Windows is a trademark of Microsoft. Android is a trademark of Google LLC. The Android robot is reproduced or modified from work created and shared by Google and used according to terms described in the [Creative Commons 3.0 Attribution License](https://creativecommons.org/licenses/by/3.0/).
