KH 80 CONTROL
A Windows app for Neumann KH 80 DSP speakers: volume, EQ, room layout and
measuring. Unofficial: not made or supported by Neumann. Use at your own risk.

START
1. Unzip the whole folder somewhere permanent, such as Documents.
2. Connect both speakers and the PC to a plain (unmanaged) network switch.
3. Turn your music right down, then set the switch on the back of each speaker
   to NETWORK CONTROL. In LOCAL CONTROL it ignores the app.
4. Open "KH80 Control.exe". Nothing else needs installing.
Windows may warn about an unknown publisher because the app isn't signed.

Practice mode ("KH Control practice" in the Start menu, or "Practice Mode.bat")
opens the app with pretend speakers and simulated measurements, so you can try
everything safely. Press AutoEq, measure again and see what changed.

NO SPEAKER, OR ONLY ONE?
- Check that speaker's power and that its network cable clicks in at both ends.
  The light at its port on the switch should be on.
- In standby a speaker drops off the network. Play some sound to wake it.
- Wait 30 seconds, then click the speaker name (top right), Find speakers.
- Avoid modem/routers from your provider: some block the speakers' traffic.
- IPv6 must be on in Windows for the Ethernet adapter (it is by default).

ROOM
Type your room, desk, speaker and seat measurements, or drag them in the
picture. The small arrows beside each number change it by 1 cm (half an inch);
hold them to keep going, or hold Shift for 10 cm. Scrolling on a size in the
picture does the same. Click any size in the picture to type it. Drag the round handles to
move the walls ("Room" and "From above" views). Add panels, bass traps and
furniture; panels go to your first reflections automatically.
Keys: arrows nudge 1 cm (Shift: 10 cm), R turns, Delete removes, Ctrl+Z undoes.
The predicted bass is an estimate for an empty box-shaped room.

MEASURING
1. Close REW first if it uses the same audio interface.
2. Open Measure, choose your interface under Audio setup, and load your
   microphone's calibration file. Use the 0 degree file with the mic pointing
   at the speakers, or the 90 degree file with it pointing at the ceiling.
3. Put the mic where your head goes, bypass EQ and press Measure both.
4. Use Match left and right, then AutoEq in DSP studio, and measure again.
   AutoEq lowers peaks and fills dips from 45 to 250 Hz. A dip caused by sound
   cancelling off a wall can't be filled by EQ: if one stays after measuring
   again, turn that boost off. You can choose any range from 20 Hz to
   20 kHz, but above about 500 Hz small mic movements change the result.
The newest measurement shows by itself in the Volume and DSP studio graphs, left
and right together. Choose another under Room correction in DSP studio.
Thin line: your room without EQ. Bold line ("+ EQ"): with the EQ you have now.
Click a name under the graph to hide or show its line.
A left measurement is always shown with the right one measured closest to it.
EQ changes one speaker at a time: choose Left or Right above the graph.
Volume, mute and dim change both.
REW measurements in your user folder\REW\temp appear in the list too
(tested with REW 5.31.3).

ANDROID PHONE
The speakers can stay wired to this PC. Open Settings, Phone, switch it on and
press "Add a phone". On the phone, tap "Connect through PC" and type the code.
Keep KH Control open here. Both must be on the same network; if there is no
Wi-Fi, turn on Mobile hotspot in Windows and join it with the phone.
If Windows asks, allow KH Control on private networks.

GOOD TO KNOW
- Changes are lost at power-off until you press "Store in speaker".
- "Undo everything" returns to how the speaker was when the app first saw it.
- Neumann's MA 1 alignment software overwrites settings stored in the speaker.
- Each EQ band is limited to +/-15 dB and output level to 100 dB SPL.
- Your names, presets, room and measurements are kept in a "data" folder beside
  the app if there is one, otherwise in %LOCALAPPDATA%\KH80 Control.

Source code is included; build.bat rebuilds the app (needs Python 3.10+).
Typeface: Inter, (c) The Inter Project Authors, SIL Open Font License 1.1
(https://openfontlicense.org).
