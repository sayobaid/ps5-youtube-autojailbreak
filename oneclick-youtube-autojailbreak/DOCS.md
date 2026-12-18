# oneclick-youtube-autojailbreak

Powers a PS5 on and opens YouTube (Y2JB) to load the jailbreak: the same thing as `ps5_youtube.py` from this
repository, with a web page in the Home Assistant sidebar ("PS5 YouTube jailbreak") instead of a terminal. The page
only runs the script: the pairing wizard, its steps and its explanations are the script's own.

## What you need

- Home Assistant on a Linux machine with a Bluetooth adapter that can change its address (a Raspberry Pi 4 works),
  close to the console (about 30 cm was tested). Without it, the console only powers on from rest mode.
- The console jailbroken through YouTube (Y2JB), on the same network.
- **YouTube kept on the home screen:** on the console, highlight YouTube in Media, press OPTIONS and turn on
  "Keep on Home" (some versions say "Keep in Home"; in Spanish "Mantener en inicio"). The Media row only shows the
  most recently used apps, and that row is where the script looks for YouTube.
- A controller already paired with the console and a USB data cable, for the first-time setup. Prefer a **spare
  controller**: the add-on reads its Bluetooth address and then reuses that address to power the console on, so the
  controller you give it becomes the console's "wake" identity. If you use your everyday controller, you may have to
  press PS to re-pair it with the console afterwards; a dedicated spare keeps your main one untouched. (The spare must
  still have been paired with the console at least once — plug it into the console over USB and press PS.)
- The Remote Play data of the profile that will open YouTube: its AccountId and an 8-digit PIN from the console (the
  wizard explains where to find both), and its passcode if it has one.

## First time: Pair

1. Turn the console on, with the profile to pair signed in and in front.
2. Open the add-on's page and press **Pair (first time)**.
3. Read each step in the terminal view and answer in the box under it (**Enter** sends an empty answer). Secret
   answers are hidden while typing.
4. In the last step, watch the TV and answer `y` when YouTube is selected.

Each step is saved as soon as it works; running Pair again offers to keep what is already saved.

## Use

- **Run: power on + jailbreak**: if the console was fully off, powers it on over Bluetooth, opens YouTube and waits
  until the jailbreak's port answers. To test it, power the console off completely (not rest mode) first.
- **Run, open YouTube anyway**: also when the console was already on (only if the jailbreak does not answer yet).
- **Rehearse (no ✕)**: goes as far as YouTube selected without opening it (fine with the jailbreak loaded).
- **Status**: on, rest mode or off.

## From Home Assistant: a button and an action

Once paired, the add-on creates (and keeps) these in Home Assistant; the page shows their names and whether they exist:

- **`script.ps5_youtube_jailbreak`** ("PS5: power on + YouTube jailbreak"): the same as the Run button. Put it on a
  dashboard (a Button card with that entity) or use it in an automation (`action: script.ps5_youtube_jailbreak`).
- **`sensor.ps5_youtube_jailbreak`**: the last run of Run, Run anyway or Rehearse: `running`, `ok` or `error`, with the
  script's result as attributes (state before, Bluetooth, seconds to on, YouTube opened, jailbreak loaded, error).
- **`ps5_youtube_jailbreak_finished`**: an event fired when such a run ends, with `ok`, `mode` and the `result`.

To wait for the result in an automation or a script:

```yaml
- action: script.ps5_youtube_jailbreak
- wait_for_trigger:
    - trigger: event
      event_type: ps5_youtube_jailbreak_finished
  timeout: "00:03:00"
- if: "{{ wait.trigger is none or not wait.trigger.event.data.ok }}"
  then:
    - action: persistent_notification.create
      data:
        message: "The PS5 jailbreak run failed: check sensor.ps5_youtube_jailbreak"
```

Without the script, the same run is the action `hassio.addon_stdin` with `addon: local_oneclick_youtube_autojailbreak`
and `input: run` (also `always`, `rehearse` or `status`). The output goes to the add-on's log. The sensor is set again
after each run, so after a Home Assistant restart it is missing until the next one.

## Data

The setup (pairing keys, passcode, YouTube reference) is kept in the add-on's config folder
(`/addon_configs/local_oneclick_youtube_autojailbreak/config.json` on the host). It holds secrets: do not share it.
