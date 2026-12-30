# Troubleshooting

## The car is not found

- Stay on the iPhone's Personal Hotspot screen.
- Tick **Internet** again in the phone's profile in the car. It is unticked after each restart.
- Check that the computer is on the iPhone's hotspot, not another Wi-Fi network.

## The CarPlay icon is there, but the phone only charges

Try another cable first, even if yours is sold as a data cable. Then run `python3 carplay.py usb` and plug the phone in. It only reads the port's status.

| Result | What it means |
|---|---|
| Nothing detected | A charge-only cable, or the plug is not making contact |
| Noticed, but the link never came up | This is what the car showed with cables that did not work |
| The data link came up | The cable carries data. Look at the phone instead: is it unlocked, and is CarPlay allowed? |

What misled us:

- **A USB stick worked**, and so did a USB Wi-Fi adapter. Both plug straight in, so they say nothing about the cable.
- **An Android phone failed in the same way.** That made the car look guilty.
- **Restarting the screen** made no difference.

## Would a firmware update help?

It was not needed here. We compared the USB driver in 6.1.D.R20 with the one running in the car. The functions we could compare were laid out the same, so a cable problem would most likely have stayed. The update cannot be undone, and some owners report screens stuck on the logo.

## The tool says the car's settings changed since the backup

The car sometimes rewrites its own settings, for example at shutdown. Make a new backup on an empty stick and start again from step 2.

## Settings to leave alone

Owners report trouble after changing these: `VMF_VCCF` (can lock you out of the menu), the `hy_*` settings (main screen stopped working), themes (some could not be undone), the VIN, and Bluetooth settings.
