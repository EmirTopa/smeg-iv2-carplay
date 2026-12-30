# Wired Apple CarPlay on a 2015 Citroën C4 (SMEG+ iV2)

The dealer said this screen does not support CarPlay. The software for it was already in the car, just switched off. This guide switches it on by changing three settings. No new parts and no firmware update.

> **Tested on one car.** You do this at your own risk. A mistake with these files could leave the screen not working. Only do it on a car you own, while parked.

| The new CarPlay icon in the car's menu | CarPlay running on the factory screen |
|---|---|
| ![Apple CarPlay icon in the car's menu](docs/images/carplay-icon.jpg) | ![CarPlay home screen on the car's factory display](docs/images/carplay-running.jpg) |

## Will it work on mine?

| | The car this was done on |
|---|---|
| Car | Citroën C4, built 2015 (2016 model) |
| Screen | Magneti Marelli **SMEG+ iV2** |
| Firmware | **SMEG6.1.D.R8** |
| Software (CD) number | **30468** |
| Phone | iPhone 16 Pro, by cable |

Other Peugeot, Citroën and DS cars used the same screen, but I have not tested them. The tool checks the software number and stops if it is not 30468.

Two things to know first:

- **Do not update to firmware 6.2 or later.** Owners report that it closes the connection used here, and that you cannot go back.
- **This gives you wired CarPlay only.**

## What you need

- An iPhone with Personal Hotspot
- A computer with Python 3.8 or later (only tested on a Mac)
- An empty USB stick, 32 GB or smaller, formatted as FAT32 with the MBR scheme. The examples call it `CAR`
- A USB cable that carries data. **Have a second one ready**, see [the cable lesson](#the-cable-lesson)

## Recommended: do it with Claude Code

I did this with [Claude Code](https://claude.com/claude-code) and recommend you do too. It can run the read-only checks, explain any error, and make sure you don't skip a step. The guide also works without it.

1. Download this project and open its folder in Claude Code.
2. Paste this:

```text
Help me turn on CarPlay in my car with this project. Read CLAUDE.md, README.md and
docs/troubleshooting.md first. Take me through one step at a time and check each
result before we go on. Do not change anything in the car until the backup is
checked and saved in two places and I have said yes.
```

It gets its safety rules from [CLAUDE.md](CLAUDE.md). When something is about to change in the car, **you** type the confirmation, not Claude. Your computer is on the iPhone's hotspot during this, so Claude Code uses your mobile data.

It can still make mistakes. If it suggests skipping a check, using a different firmware or editing other settings, say no. What Claude Code reads is sent to Anthropic, so don't ask it to open the files in your backup. The tool checks them without showing your contacts.

## Your backup is private

The backup contains your **phone contacts**, and may contain paired phones and places you have been. Do not upload it, post it or send it to anyone. Do not use anyone else's files in your car either. The `.gitignore` here keeps backups out of git by default.

## Step 1: Connect to the car

1. Park, switch the ignition on, and plug the empty stick into the car.
2. On the iPhone, turn on Personal Hotspot and stay on that screen.
3. Pair the iPhone with the car by Bluetooth. In the car's Bluetooth settings, open the phone's profile and tick **Internet**. You need to tick it again after every restart.
4. Join the computer to the iPhone's hotspot over Wi-Fi.
5. Look for the car:

```bash
python3 carplay.py find
```

It should show one address, such as `172.20.10.3`.

## Step 2: Back up

This copies the settings to the stick. It does not change the car.

```bash
python3 carplay.py backup
```

Plug the stick into the computer and copy the files into a folder called `backup`:

```bash
mkdir backup && cp /Volumes/CAR/*.sqlite /Volumes/CAR/*.inf backup/
```

**Keep a second copy somewhere else.** Then check the backup:

```bash
python3 carplay.py check
```

Stop here if it reports a problem.

## Step 3: Prepare the stick

```bash
python3 carplay.py prepare /Volumes/CAR
```

This prints every value that will change. It should be exactly these three, from 0 to 1:

| File | Setting |
|---|---|
| `up_config.sqlite` | `AUX / SVR_Apple_Dipo` |
| `up_config.sqlite` | `AUX / SVR_Apple_Dipo_On_Off` |
| `config_options.sqlite` | `SW_OPTION_IPOD_OUT` |

It puts the edited files in `new` and your originals in `orig`. Eject the stick properly.

## Step 4: Copy to the car

Plug the stick into the car, connect as in step 1, and run:

```bash
python3 carplay.py write
```

Before it writes, it checks the software number, the stick, and that the car still matches your backup. Then it asks you to type `WRITE`. Afterwards it reads the files back twice. If anything is wrong, it puts your originals back.

If it says it **could not confirm the restore**, do not restart the car or switch it off. Reconnect and run the undo command below.

## Step 5: Restart and plug in

```bash
python3 carplay.py restart
```

When the screen is back, take the stick out and plug in the iPhone, unlocked. Accept the question on the phone.

## The cable lesson

After the change, the car showed the CarPlay icon but kept saying "please connect an Apple CarPlay capable device". Phones charged but never connected. It looked like a broken socket or a firmware fault, because a USB stick worked fine in the same port.

**It was the cable.** One sold as a data cable did not work either. A different one worked straight away, so try several before you suspect anything else. You can watch what the car sees:

```bash
python3 carplay.py usb
```

More in [docs/troubleshooting.md](docs/troubleshooting.md).

## Undo

With the same stick in the car:

```bash
python3 carplay.py undo
```

```bash
python3 carplay.py restart
```

Keep the stick and your backup for as long as you have the car.

## What has and has not been tested

- The three changed settings are what made CarPlay work in this car. They were still on after a full shutdown.
- **This cleaned-up tool has not been run on a car yet.** It was rewritten from the scripts that were. From the same backup it produces exactly the same files, byte for byte, and it passes its tests against a pretend car, including failed copies and lost connections.
- Not tested: any other car, screen, firmware version or computer than those above.

Run the tests yourself with `python3 -m unittest tests/test_carplay.py`. They need no car.

## Credits

The method comes from owners who worked it out before me:

- [The original method](https://www.drive2.ru/l/453828648118518250/) and [a 2015 C4 with CarPlay working](https://www.drive2.ru/l/583980038521681271/), on drive2 (Russian)
- [Step-by-step SMEG guide](https://www.mittns.de/thread/55-smeg-smeg-smeg-iv2-hacking/) and [the settings table](https://www.mittns.de/thread/26-smeg-smeg-smeg-iv2-datenbank-konfigurationen-up-config/), on mittns.de (German)
- [Using an iPhone for the connection](https://frenchcarforum.co.uk/forum/viewtopic.php?t=81706), on French Car Forum
- [The Reddit post](https://www.reddit.com/r/ClaudeCode/comments/1ytfyl6/i_built_mcp_connector_for_my_15yr_car_and_now_it/) that started this

What this adds: a tool that checks and undoes its own work, the [checksum method](docs/checksum.md) written out, and the cable lesson. Done with help from Claude Code.

Not connected to Citroën, Stellantis, Magneti Marelli or Apple. No manufacturer firmware is included here, so please do not add any.
