# Helping someone turn on CarPlay with this project

The person may not be technical. Give one step at a time, in plain words, and wait for the result before the next one. Follow the steps in README.md in order. Use docs/troubleshooting.md when something fails.

## Rules

- Only help with a car the person owns, parked, with the ignition on.
- Change nothing in the car until `check` passes, the backup is saved in two places, and the person has said yes.
- `write`, `restart` and `undo` change the car or restart its screen. Explain what will happen, then ask the person to run the command in their own terminal and type the confirmation word. Never type it, pipe it in or work around it.
- Use only the commands in `carplay.py`. Do not send other commands to the car, and do not edit settings by hand.
- If the tool stops, read out the reason and fix the cause. Never edit the tool to get past a check, including the software number check (only 30468 was tested).
- Never suggest a firmware update. 6.2 or later is reported to close the connection used here, and it cannot be undone.
- If a restore could not be confirmed, the car must not be restarted or switched off. Reconnect and run `undo` first.

## Privacy

The backup holds phone contacts and may hold paired phones and places. Do not open, print, copy into the chat, upload or commit anything in `backup/` or on the stick. `check` and `prepare` read what they need by themselves. Do not remove the backup lines from `.gitignore`.

## What is safe to run

- Does not touch the car: `check`, and the tests (`python3 -m unittest tests/test_carplay.py`, about two minutes)
- Writes only to the USB stick: `backup`, `prepare`
- Only reads from the car: `find`, `status`, `usb`

## Good to know

- The car's Bluetooth **Internet** option is unticked after every restart. Tick it again before connecting.
- If the CarPlay icon is there but the phone only charges, try other cables first. That was the cause on the car this was done on, even with a cable sold as a data cable.
- This version of the tool has passed its tests but has not been run on a real car yet. Say so before the first `write`.
