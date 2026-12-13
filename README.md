# Yardstick: Home Assistant integration

Brings your Yarbo into Home Assistant as a **Yardstick** integration, with its
own name and logo. It connects one of two ways:

- **Yardstick (installed)**: Yardstick running on a computer on your own
  network, discovered automatically. Yardstick in turn reaches the robot through
  your Yarbo account, the same way the Yarbo app does, so it needs Yardstick
  signed in and online. (A Yarbo firmware update in September 2026 closed the
  local connection Yardstick used to make, which is why earlier versions of this
  page said "no cloud".)
- **Yardstick Anywhere**: your Yardstick Anywhere account, over the internet,
  with a key you make in Yardstick Anywhere's Settings. Part of **Premium**.

## What you get

One **device per robot**, branded Yardstick, polled every 15 seconds:

| | Installed | Anywhere |
|---|---|---|
| **Battery** (%), **Activity**, **RTK signal**, **Fault code** | yes | yes |
| **Online** and **Charging** | yes | yes |
| **Lawn mower**: start the chosen plan, pause, send home | yes | yes |
| **Plan**: which saved plan *Start mowing* runs | yes | yes |
| **Send home**, **Pause**, **Resume**, **Stop** buttons | yes | yes |
| **Lights** and **Camera** switches | yes | no |
| **Blade height** (0.8 to 4.0 in), **Head lift**, **Chute angle** | yes | no |

Yardstick Anywhere offers the job controls only. Lights, camera and attachment
settings need a Yardstick on your home network.

There are no blades, blower or driving controls in either mode: the command
that stops them travels through your Yarbo account and could arrive late.

## Requirements

- Home Assistant **2025.2** or newer.
- Installed: Yardstick **0.7.21 or newer** on your network, with an active
  license. To send commands, turn on manual control in Yardstick's settings.
- Anywhere: a Yardstick Anywhere account on **Premium**, and the account
  owner's sign-in to make the key.

## Install

### HACS (recommended once published)

Add this repository to HACS as a custom repository (category: Integration),
install **Yardstick**, and restart Home Assistant.

### Manually

Copy `custom_components/yardstick/` into your Home Assistant `config` folder so
you have `config/custom_components/yardstick/...`, then restart Home Assistant.

## Set it up

### Yardstick (installed)

After restarting, Home Assistant should **discover Yardstick on its own** and
show *"Yardstick found"* under **Settings, Devices & Services**. Accept it.

If it does not auto-discover (some networks block mDNS), add it by hand:
**Settings, Devices & Services, Add Integration, Yardstick**, choose
**Yardstick (installed)**, and enter the address of the computer running
Yardstick (for example `192.168.1.250`, port `8477`).

### Yardstick Anywhere

1. In Yardstick Anywhere, signed in as the account owner, open **Settings**,
   **Home Assistant**, and press **Make a key**. Copy the key: it is shown once.
2. In Home Assistant: **Settings, Devices & Services, Add Integration,
   Yardstick**, choose **Yardstick Anywhere**, keep the address
   (`https://portal.yardstickhome.com`) and paste the key. The address must
   start with `https://`: the key is never sent over an unencrypted connection.

**Replace key** in Yardstick Anywhere stops the old key at once, and **Turn
off** stops it for good. Home Assistant then asks for a new key under
**Settings, Devices & Services**; paste it there and your entities and
automations stay as they were. The same happens if the account leaves Premium.

## Notes

- If the installed Yardstick's license lapses, Home Assistant says a license is
  required.
- While a Yardstick's history is moving in to Yardstick Anywhere, the robot shows
  as unavailable and commands are refused; it comes back by itself when the move
  is done.
- Yardstick Anywhere sends Home Assistant the robot's status and takes the job
  controls; it does not send recorded history, maps or other data.
