# Changelog

Dated notes on work that changes what is in this package rather than what it
does. Behavior-preserving changes are recorded here when they remove a public
name, when they move a number the family is measured by, and when they turn up a
defect that is being left alone rather than fixed.

The comment ratio below is `(radon raw Comments + Multi) / SLOC` over
`funestra/` (`player_core/` until 2026-10-10, `funestra_core/` until 2026-10-11) and `tools/`, the measure `audit/findings/player_core.md` set its
baseline with: **0.7692** over 3,661 SLOC, with 28 of 29 files above 0.25.

## 2026-12-31 — A Funestra says whether what it shows is silent

An engine answers `has_sound` in place of `showing_video`, read off the tracks
mpv is playing, and None until mpv has picked them. `Playback.silent` and a
Funestra's status carry the answer, and the radio plays under anything silent,
an image or a video. `Radio.tick` takes `silent`; it still takes `image` from
Origenerator until Origenerator has moved.

## 2026-12-15 — The geometry presses say geometry

The presses `inclusion_pair.geometry_pair` makes are `main_geometry_portrait`
and the like where they were `main_orientation_portrait`. An app asks the pair
for a press's name rather than spelling it.

## 2026-12-14 — A video's counts and saved place are kept under its ID

`watch_stats` and `play_points` ask app_support's `video_ids.key_of` for the key
a video's watch counts and saved place are kept under, so neither looks for
them by file name any more. `FolderListings.spelled`, which only that looking
used, is gone.

## 2026-12-13 — Genau's flick only moves forward, with no skip at a turn

`flick_scrub.scrub_flick` is gone; `FlickScrub.follow` is in its place, told the
height of the OSR2's next turn. A flick used to stand at the OSR2's height, so with Amp below 100
every turn skipped the frames between the two halves. It now plays on toward
the end the OSR2 is heading for and is there when the OSR2 turns, whatever the
bars say, at no more than `FASTEST_LOOPS_PER_S` (a move quicker than that is caught
up on the next one), so a smaller travel of the OSR2 still plays the whole flick.
`HandMotion`, the T-Code driver and `HandsDevice` answer `turns_at`, the height
of the next turn, and `DeviceMoving.turns_at` carries it from an app whose OSR2
controls drive; from one that leaves it out, Genau plays by the beat alone.

## 2026-12-13 — What Kino's Nav Map replaced is gone

Kino's HUD draws its Nav Map where its compilation and full video buttons were,
so those two buttons, their facts (`HudFacts.has_compilation` and `jump_to`) and
`has_other_versions` (an app says how many, in `other_versions`) are taken out,
with `GenauHost.set_loading_text` and `Genau.loading`, whose notice the item
coming next replaced, and `MAP_THUMB_H` and `place_rects`'s `place_w`.
`HudFacts.kino_nav_map`, which nothing read once the buttons were gone, followed
once Fun Time stopped sending it.

## 2026-12-11 — Where a HUD sits is kept in one type

`hud_place.HudPlace` is new: a HUD's corner, the edge it hangs from in the
headset and whether it is minimized, with every way the apps move, minimize,
open, save and tell it. The two HUD models read and write those three fields
through it. The drawing geometry that had the name, in `hud_corners`, is now
`HudAnchor`, and the painters' `hud_place` is `hud_anchor`; no app read either.

## 2026-12-06 — The beat of Origenerator's OSR2 controls, and the frame Genau shows

OSR2 controls of another app's send Genau their beat straight, as a UDP message on this computer to each one's own port
(`osr2_beat.beat_ports()`: Genau hears on app_support's `GENAU_UDP`, Origenerator
on `ORIGENERATOR_HEARS_THE_BEAT`, until app_support's port list carries it): an
`Osr2Beat` with who told it, the phase, the wall-clock time and the seconds a
loop takes (0 while they stand) and, as a `DeviceMoving`, the height the device is
at, the height it was sent to and how long it takes to get there, sent again at least every half second, heard for one second, and taken back with
a stop message. `BeatEnd` is one app's end of it, telling its own beat and
hearing the others'; `BeatsHeard` is what a `BeatEnd` has heard, and
`testing.BeatInProcess` stands in for a `BeatEnd` in a test. Genau follows a beat
other controls tell, showing the frame for the height they have the device at,
the way it does for its own hand; `GenauChannels.beat` names the ports, and Genau lets go of its port when it
closes. `the_phase_showing` is the phase that shows a given moment of a flick, and
`flick_scrub.motion_phase_showing` the phase of a hand's motion that does.

So the beat Origenerator alone sent Genau is gone, now that both apps tell this
one: `broker_feed` (`BrokerFeed`, `BeatSender`, `UdpListener`),
`GenauSettings.udp_host`, `udp_port` and `sync_strength`, `GenauLaunch.beat_port`,
and the sync pulse of `robot_hand_beat`. `GenauStatus.moment` and `FlickMoment`
went with the beat too. Genau sends the flick on its main
screen the same way, as a `FlickShowing` (the flick, the frame up, its frame count, its
frames a second and whether it is flipped), sent again each second and on any
change, heard for three seconds, and `None` once it shows none or closes;
`BeatEnd.show` sends it and `BeatEnd.flick_showing` hears it, so no app reads
Genau's status file on a timer to learn what it shows. An app drawing the same
frames reads them with `flick_decode.load_flick_frames`, whose `longest_side` keeps
them no larger than they are drawn.

## 2026-12-06 — The old names other repos spoke are gone

Origenerator sends `HOLD_IMAGE` and reads the zoom's `shown_part`, and Fun Time
reads a status through this package, so the old hold verb, the status
file's old field for the image, and the old names of `ZoomToFit`'s shown part
(and `ZoomsNothing`'s) are taken out. A status written without `image` now reads as
no image.

## 2026-12-05 — Genau tells the moment of its flick, and a host can scrub it

`GenauStatus.moment` is new, a `genau_status.FlickMoment` (`position_ms`,
`speed`, `read_at`, the same fields a Funestra's status tells of its video)
while a flick has the main screen, and `None` while a video has it. `speed`
is measured over the last half second, so it is negative while the flick runs
backward and 0 while it stands. Genau also answers `SCRUB_TO <ms> <flick>` and
`SCRUB_DONE`, as a Funestra does for its video: the flick stands on the frame
of that moment while the host holds it, and goes on from there once let go.
`flick_renderer.phase_showing` is the phase that shows a given frame.

## 2026-12-05 — The old word for an image is retired

`glossary.json` retires the old word on the image row, so the glossary test fails on
any new use. `satellite_hud_paint`'s and `HudRenderer`'s names for a map's
small images are now `fitted_thumbnails`, `Thumbnails`, `thumbnails_wanted`
and `take_thumbnails`; `PaintedFoot`'s are `image()` and
`shows_the_image_of()`; and
`flick_decode.load_flick_frames` names its second argument `shown_part`. Nothing
outside this package called the old names. The names other repos speak to this
one keep the old word until those repos move with it: the hold verb, the
status file's field for the image, `ZoomToFit`'s shown part, and
app_support's two names in `black_margins`, imported here as
`ShownPart` and `shown_part_of`; so do mpv's own messages.

## 2026-12-03 — Genau's trash takes the flick itself

`genau_engine.FlickTrash` offers `take(flick)`, which moves the flick to the
trash and answers where it landed (`None` when it was already gone), in place
of `folder_for`: the engine no longer moves the file, so a trash that also
moves what is kept for the flick can do it in the one step.

## 2026-11-24 — A fix stepped to stays on screen

Once `KenBurns.step_fix` has stepped a locked image to a fix, or to the whole
image, each time the image comes round it makes another move on that same
stop instead of picking one at random. A new image goes back to picking, and
so does an image whose new places no longer include the stop it was on.

## 2026-11-23 — A slideshow's HUD names the order it plays in

`HudFacts.in_order` is new, one of `hud_title.IN_ORDER_LABELS` (`LATEST_LABEL`,
`OLDEST_LABEL`, `LONGEST_LABEL`, `SHORTEST_LABEL`), and `browse_order_buttons`
takes it as `in_order`: while a set plays in order, the title says that order
and the in-order button's tooltip starts with it. It stays `LATEST_LABEL` by
default, so a caller that never sets it draws what it drew before.
## 2026-11-23 — An image steps through its fixes

`NEXT_FIX` and `PREV_FIX` are new verbs, answered by `Playback.step_fix` and an
engine's `step_fix`, which hand the steps to `KenBurns.step_fix`: the image on
screen moves at once to the close-up on its next or previous fix, the whole
image counting as one stop before the first, with the time it has on screen
unchanged, locked or not. A locked image goes back to picking a stop at random
the next time it comes round, and the steps count on from the stop it picked.

## 2026-11-23 — A Funestra hands mpv its overlays without waiting

`funestra.overlay_hand_over` is new (`OverlayHandOver`, `Handed`), and so is
`MpvEngine.hand_over_the_overlays()`, which a Funestra calls once a pass: the
engine's `overlay()` asks mpv with `overlay-add` run when mpv is free, keeps
each image until mpv says it has copied it, sends only the newest image
for an overlay once mpv has answered for the one before, and returns a
`Handed` whose `taken` turns true when mpv has the image. An image mpv had
no memory for goes again, and `hand_over_the_overlays()` raises `MemoryError`
until mpv takes it. `remove_overlay()` is asked the same way, after what mpv
is still copying. A `HudSurface.overlay()` may return `None` for an image
that is up at once. The HUD's renderer hands back a new bitmap each draw.

## 2026-11-22 — A Satellite HUD's Job Queue image loads behind the loop

`PaintedFoot.image()` and `PaintedFoot.shows_the_image_of()` are new (under
the old word until 2026-12-05), as are `HudRenderer.foot_wanted()` and
`fitted_thumbnails(foot=)`: a HUD handed a
Job Queue image it has not drawn yet has it opened on the Funestra's worker
with the map's thumbnails, and the HUD on screen stays until it is back.

## 2026-11-22 — A Funestra's HUD file is read behind the loop

`PublishedHud(follow=)` and `ConsoleHud(follow=)` are new
(`off_the_loop.follow_at_once` unless said; a Funestra hands them its worker's
`follow`): the HUD file is stat'ed, read and parsed where `follow` reads, and
the HUD takes the newest HUD heard since its last pass.

## 2026-11-22 — A Funestra's paused flag and playlist are read behind the loop too

`OffTheLoop.follow(read)` takes the place of `follow_commands`: `AtOnce` calls
`read` where the loop asks, and `BehindTheLoop` calls every `read` it was
handed, in the order handed, every 1/120 s on one thread named
"funestra-listening", handing the loop what each heard in the order heard
(`None` is nothing heard). A Funestra hands it one read,
`told_through.FilesItIsToldThrough.read`, which reads the command file first,
then the paused flag, then the playlist, and the loop takes the flag, then the
list, then the commands of each read, so a command is never done before a list
or a flag written before it. `PlaylistFollower.tick` is gone: `look()` reads,
`take_heard()` takes, and a list heard before a `read_now()` is not taken
after it. The frame record's "reading the command file" step is now "the files
it is told through".

## 2026-11-22 — A Satellite HUD's map thumbnails load behind the loop

`HudOverlay(behind=)` is new (`off_the_loop.at_once` unless said; a Funestra
hands it its worker's `do`): a map whose thumbnails are not loaded yet has them
loaded there, and the HUD on screen stays until they come back.
`HudRenderer.thumbnails_wanted` and `take_thumbnails`, and
`satellite_hud_paint.fitted_thumbnails` (under the old word until 2026-12-05),
are how. A HUD keeps only the thumbnails
of the map it last drew and the ones it was just handed.

## 2026-11-22 — A Funestra's command file is read on a thread of its own

`OffTheLoop.follow_commands(path, log=)` is new: `AtOnce` reads the command
file where it is asked, as before, and `BehindTheLoop` reads it every 1/120 s
on a thread named "funestra-commands", handing the loop the commands it heard
in the order they were written; `close()` stops that thread. A Funestra takes
its commands through it, so under `Funestra.on_window` and the headset (both
`BehindTheLoop`) the frame loop no longer stats, renames, reads or deletes the
command file. A command now reaches the loop up to one listen later.
## 2026-11-22 — A late pass names the part of the HUD's drawing that was slow

The late-frame record's step "the HUD and what is drawn over the item" is split
so a "Late pass" line names the part that took the time: "Genau's frame over
the item", "laying out the scrubber row", "reading what the HUD shows", "the
HUD's OSR2 readout", "drawing the HUD whole", "drawing the HUD's row" or
"drawing the minimized HUD" (each followed by ", for " and why it was drawn: a
first draw, what it shows, the item on screen, the speed, the window's size,
the host's controls, the lock's light, the scrubber row, a draw owed, a hover,
a press or the lock), "handing the HUD to mpv", "taking the HUD down", "the
loop's first and last frames over the row" and "the plus beside the HUD".
"the HUD and what is drawn over the item" is left for what none of those
covers. A Funestra program's pass now also counts the pointer and keys it
deals with ("the pointer and keys"), which ran outside every pass before, so a
HUD drawn for a hover or a press is in the record. `Funestra.tick(take_input=)`
and `HudOverlay(lap=)` are how; both default to doing nothing.

## 2026-11-20 — A late pass names the call inside playback that was slow

The late-frame record's steps "playback" and "the files it is told through"
are split, so a "Late pass" line names the call that took the time. Readers of
the old names: "playback" is now the steps whose names begin "playback " (an
owed seek, noting where it is, clearing the spent item, staging the next item,
opening the item, telling it to play or pause, telling the item's places,
laying out the funscript, driving the device); "the files it is told through"
is now "what came back from behind the loop", "the scrubber's owed seek",
"told by the paused flag", "reading the command file", "doing what the command
file said" and "told by the playlist file". A Next's calls are named under the
"playback " steps they make inside "doing what the command file said".
`PlaybackSetup.lap` is how a Funestra hands its record to its `Playback`.
## 2026-11-21 — Genau's flick buttons and its status are read here, by every app

New: `genau_buttons` (the HUD commands of Genau's flick buttons, `GENAU_VERBS`
from each to the verb it sends, `GENAU_VALUED`, `ABOUT_GENAUS_FLICK`), which
`hud_kinds` draws with and Fun Time and Origenerator answer through;
`genau_controls.FLICK_SECONDS_DOWN`, `FLICK_SECONDS_UP` and `FLIP_ENDS`; and
`genau_status.GenauStatus` with `genau_status_from(values)`, reading back what
`build_status_text` writes (Fun Time's `funestra_status` had the only reader).

## 2026-11-20 — funestra's own program runs Kino and Genau, on flicks an app lists

Launched with a `program.genau_launch.GenauLaunch` (`launch_command(..., genau=)`:
Genau's command, paused, status and drive files, the flicks file, the beat port,
as `--genau-*` flags), `python -m funestra.program` runs Kino, the list it
always played (`runs_here.AddsNothing`, `_Nobody` until now), and Genau beside
it, switched by `SHOW kino` / `SHOW genau`. Without one it is as before.

New: `flick_list.FlickList`, a flick source read from a file in the playlist
format, narrowed to the file as rewritten by `RELOAD_FLICKS [words]`;
`flick_list.GenauOnAList`, which starts Genau once that list names a flick;
`broker_feed.BeatSender` (`drive`, `bpm`, `sync`), the beat Genau follows, said
by an app; `tcode.SendsNowhere` and `genau_notifier.TellsNobody`;
`channel_manifest.ChannelManifest`, the four channel functions now its methods
for `Channels`; `inclusion_pair.orientation_pair` and `projection_pair`
(`ORIENTATION` and `PROJECTION` are the Main Funestra's); and
`genau.a_step_shown_genau_takes`.

A `FlickSource`'s trash is now one optional `genau_engine.FlickTrash`
(`folder_for`, `went`) in place of `trash_folder_for` and `went`, and its
`up_next` may be `None`; `GenauHost` takes `trash` in place of `condemned_to`
and `tell_where_it_went`.

The HUD of a slideshow not hosted leads with the Kino and Genau mode selectors,
and with `HudFacts.main_mode` Genau wears the Main Funestra's Genau rows less
the OSR2 button, the crown and the browse button; `title_choices(SLIDESHOW)`
counts Genau's titles.

Launched with Genau the program opens on whichever of its playlist and Genau's
flicks is written first; a `Lineup` may start empty and a `Playback` on it
(`has_nothing_to_play`) plays nothing until a playlist is taken, under
`flick_overlay.NOTHING_UP`. Flips of listed flicks come from the app:
`flick_list.write_flicks(file, flicks, flipped=...)` writes the list and
`flips_file_for(file)` beside it.

## 2026-11-20 — Genau's user lives here, and asks a source for its flicks

Moved in from Fun Time, so any app's Funestra can run Genau: `genau.Genau` (the
user a Funestra runs), `genau_engine.build_genau_engine` with its `GenauChannels`,
`FlickLibrary`, `GenauHost` and `EngineSeams`, and `genau_settings.GenauSettings`.
What Genau plays is no longer its own: it asks a `genau.FlickSource` for the
list (`opening`, `listed`), a flick's name, where a trashed flick goes and what
follows (`trash_folder_for`, `went`), what to put up next (`up_next`), whether it
keeps shapes (`keep_shapes`), where flips are kept (`metadata_root`, `flips`),
and whether a verb on the Funestra's channel is the source's own
(`apply_command`, handed a `Narrow` to call with the words to say).

New: `EngineSeams.sleep`, which the wait for a trashed flick to be let go sleeps
through and times on `EngineSeams.clock`; `flick_folder.no_other_flicks()`; and
Genau's test doubles in `testing` (`FakeSink`, `FakeNotifier`, `ThreadsAsked`,
`HeldDecodes`, `every_thread_now_but_the_ones_that_run_for_good`).

## 2026-11-19 — A Funestra's loop does only what changed, and writes down its late passes

Work on the section "Every Funestra's own loop" of the smoothness audit of
2026-11-18 (`audit/performance-2026-11-18/findings.md`, beside the repos).

New for a host, each with a default that leaves a host as it was:
`FunestraSetup.frame_ms` (the length of a frame the late-frame record holds a
pass to, 16.7 ms unless said), `FunestraSetup.off_the_loop` (who does a
Funestra's file writes and slow jobs: `off_the_loop.AtOnce` unless said,
`off_the_loop.BehindTheLoop` under `Funestra.on_window`), and
`GenauRefreshController(publish=...)` for Genau's drive file.

Changed: `GenauFiles.room_is_paused()` takes no logger. No app called it.

Left alone, and why:

- The headset's and Origenerator's own Funestras are built around engines of
  their own, so they keep `AtOnce` until each passes
  `FunestraSetup(off_the_loop=BehindTheLoop())`, and the headset its 11 ms
  frame as `frame_ms`. Genau's drive file is written on the loop until Fun
  Time passes `publish=`.
- A whole redraw of a HUD still rasterizes every icon afresh: shared_ui's
  `paste_icon` calls its `pil_icon` with no cache, and the cache belongs there.
- A change of the Job Queue's image still redraws the whole Satellite HUD
  and decodes the image on the loop, at most every 150 ms and only while it
  changes.
- The OSR2 readout a Funestra composes costs about 0.2 ms a pass where the
  OSR2 section shows. It counts passes to tell a stalled playhead and to pick
  Kino's hand-over, so composing it less often would move the hand-over.
- The scrubber's row is not sent to mpv as an overlay of its own: measured
  against real mpv, that saves about 0.02 ms of an overlay-add.
- Three that change what is seen or heard wait on the owner: the half second a
  single click on a nav map cell waits, Radio stations playing muted while
  nobody hears them, and Genau's work behind Kino.
- Four whose gain nobody has measured are as they were: the scalers mpv draws
  with, mpv's cache on a looping file, the stepping of a still image's pan, and
  opening a video at its remembered place in one step.

## 2026-11-18 — Genau's status file is written by a `StatusFile`

`write_status_file(path, text)` gives way to `StatusFile(path).write(text)`,
which keeps the text it last wrote in memory instead of reading the file back
at every tick to see whether it changed. No app called the old name.

## 2026-11-15 — F-mode is Favorites, and Enhanceds stands beside it

Every HUD's F button is now Favorites, wearing the star, and Enhanceds is one
switch rather than a pair with Originals: the two stand together, Enhanceds
first, after the inclusion pairs. `fmode_button` and `favorites_only_tooltip`
give way to `favorites_button` and `enhanced_button`, `F_MODE_LABEL` and
`FMODE_ICON` to `FAVORITES_LABEL` and `FAVORITES_ICON`, `HudFacts.f_mode` and
`HudFacts.enhancement` to `favorites` and `enhanced`, and `enhancement_pair`,
`ORIGINALS_LABEL`, `SET_F_MODE` and `ModeHud.scripted_filter` go: the Main
Funestra's title reads both switches off the facts Fun Time publishes.

## 2026-11-13 — `LoopState` is gone

`funestra.modes.LoopState` (normal, recording) had one user, Fun Time's
Kino, which since fun_time#837 keeps its own `SnippetState` for the snippet a
held R records, so the enum and its tests go.

## 2026-11-07 — a video's actions are its labels, and nothing else

`video_families.actions_text` no longer falls back to a record's
`video.action`, the site's own word, so a video with no labels shows no words
on its Satellite row, as an Origenerator item with none already did. The camera
words go with it: `HudModel.camera_words`, its key in the published HUD, and the
`camera_words` parameter of `split_acts`, `action_label_blocks`,
`act_is_filtered` and `label_is_filtered`, which no app has passed since
fun_time#734 and origenerator#792. A row's words up to each comma are one act.

## 2026-11-07 — a seed group's old names no longer answer

`video_families.seed_family`, `video_families.seed_group_key` and
`video_groups.seed_family_items` go, with the test that held them. No open pull
request of fun_time, origenerator or funestra adds a line using any of them, and
both apps' mains use the new names.

## 2026-11-07 — a seed family is a seed group

What the Satellites' seed loop runs through is a seed group, his word for it
(2026-11-05), so `video_families.seed_family` is `seed_group`,
`video_groups.seed_family_items` is `seed_group_items`, and the old
`seed_group_key`, which names a seed group together with one video's seed, is
`seed_group_and_seed`. The three old names still answer, as the new ones, until
no open branch of fun_time or origenerator spells them.

## 2026-11-01 — the HUD module's old name no longer answers

`funestra.hud_panel` goes, the last name a rename left answering, now that no
open pull request imports it.

## 2026-11-01 — no old name answers any more, but the HUD module's

The last ones go but one, so a name a rename left behind now fails where it is
spelled. `funestra.renamed` is gone, with the panel keywords
and attributes on a Funestra (`panel`, `panel_surface`, `_panel`, `panel_edge`,
`panel_minimized`), `on_window`'s `panel`, `PanelSurface`, `fit_text` in
`funestra.hud` (it is `shared_ui.lettering`'s), `MainMode.VIDEO`, and the HUD
file's `player` key, which `hud_text` no longer writes and `parse_hud` no longer
reads: text naming no `funestra` is not a HUD.

No app's main spells any of them. Looked for on 2026-11-01 in the head of every
session he has not archived and every open pull request of fun_time and
origenerator: no branch's own commits add one, so a rebase clears the rest, and
haglio/fun_time#419 and #450 already cannot run, on `funestra.hud_status`.

`funestra.hud_panel` still answers, as `funestra.hud` with `Hud` as `HudPanel`:
the release check refuses taking it out while fun_time#549 and #513, and the
two that cannot run, import it. It goes once they are rebased or closed.

## 2026-10-30 — the title's old names, the OSR2 switch's retired presses and two old mode words no longer answer

No main of an app and no work a session has open or paused spells them any
more; the two drafts that still do, haglio/fun_time#419 and #450, have to be
brought up to today's main before they can run at all. So `funestra.hud_status`
is gone, with its `status_line` and the labels it handed on from
`funestra.hud_title`; and `HudModel` neither takes nor answers `lock_label`,
so the HUD a source publishes carries its title under `title` alone, the one
key `parse_hud` reads it from.

The OSR2 switch's go too: `console.OSR2_CONTROL_OFF`, and the presses
`OSR2_CONTROL_BUTTONS` still answered for the holds the switch no longer
offers (`robot_hand_retract` for `OSR2_RETRACTED`, `osr2_control_off` for
`control_off`), so the table is a plain dict of the switch's two positions. A
console told `control_off` still draws the switch off, as it does for every
word but `driving`.

In `funestra.modes`, `LengthMode.SHORTS` goes, and so does reading `shorts`,
Kino's word for clips until 2026-10-11, as `clips`: every state saved since
says `clips`, and a `shorts` now gets the reader's default, as any word it does
not know does. `SatellitesMode.VIDEO` goes too.

What answers still, each while an app's main or live work uses it:
`MainMode.VIDEO`; the HUD's `player` key; `funestra.hud_panel`, with the
panel keywords and attributes a Funestra takes and answers and `PanelSurface`;
and `fit_text` in `funestra.hud`.

## 2026-10-30 — the October renames' old names no longer answer

No main of an app and no branch a session is working on or has paused spells
them any more, so the names a checkout from before 2026-10-13 was answered by
are gone: the `player_core` and `funestra_core` packages and the finder that
handed out their modules (`renamed.answer_as`); the ten `funestra.clip_*`
modules, `mpv_player`, `render_player` and `player_verbs`; `PlayerStatus` and
`clip_playhead`; every class's clip-era keywords and attributes, and its
`player=` for the engine or the Funestra; `cruise_control` and `wave_stack`,
with the cruise arguments the Main Funestra's HUD's aim row, Genau's controls and the
driver dropped (`renamed.drops_retired_arguments`); and the notifier asked by
`notify_clip` (`renamed.method_of`). What went between processes goes too: the
HUD's `player` key, the status's `clip=` line, the notifier's `CLIP` datagram
and the `CLIP_SECONDS` verbs. So does what only the headset's copies of the row
from before haglio/fun_time#391 reached (`lower_edge_height`, `readout_xy`,
`on_readout`, `timeline_x`, `timeline_bgra`, `time_at`, both `row_rect`s, and the
strip's height they drew it at), and the minus a funestra from before v0.1.571
published (`hud_icons.current_glyph`).

Three answer still, each while something still uses it: the HUD's `player` key,
which Fun Time's tests still write and read; the title's old names from
2026-10-21 (`funestra.hud_status`, `status_line`, `HudModel.lock_label` and its
key), which two of Fun Time's drafts and Origenerator's branches still spell; and
`fit_text` in `funestra.hud`, which a live Origenerator branch imports through
`funestra.hud_panel`. The panel names of 2026-10-29 answer as before.

## 2026-10-29 — a HUD, where the package said panel

What a Funestra draws over what it plays is its HUD, so nothing here calls it a
panel any more. `funestra.hud_panel` is `funestra.hud`, and the slab every HUD is
painted on is `Hud`, not `HudPanel`; `HudLayout`, `hud_layout`, `hud_width`,
`hud_height`, `HudSurface`, `collapsed_hud`, `HUD_ALPHA` and `UNDER_THE_HUD_GAP`
follow it, and a Funestra takes `hud=` and `hud_surface=` and answers
`hud_edge` and `hud_minimized`. The apps' branches from before still import
`funestra.hud_panel`, `HudPanel` and `PanelSurface` and hand a Funestra `panel=`
and `panel_surface=`, so those answer through `funestra/hud_panel.py` and
`renamed.takes_old_keywords` / `answers_to_old_names` until none does. The
OSR2 part is still `DevicePanel`, and `BORDER_PANEL` is shared_ui's.

## 2026-10-29 — the names from before the rename no longer answer

No open branch of an app spells them any more, so the names a checkout from
before the rename above was answered by are gone: the old names of the flick
and clip modules and their classes, and of `UsersFrames`, its keyword,
`FunestraStatus.image`, `DevicePanel.drawing` and
`MpvRenderEngine.has_frame_to_draw`. A
Funestra asks a User, an engine or a radio by the new names alone (`own_frame()`,
`showing_image`, `image_time`, `seek_image`, `hold_image_for`,
`tick(image=...)`), so `renamed.value_of` and `renamed.keyword_of` went with
them. A status's field for the image and the hold verb keep the old word: those
go between processes.

## 2026-10-29 — an image, the item on screen, and a User's own frame, in place of the old word

An item is an image or a video, so nothing here says the old word any more. A still a
Funestra shows is an image: `showing_image`, `image_time`, `seek_image` and
`hold_image_for` on the engines and `Playback`, `Tuner.tick(image=...)`,
`FunestraStatus.image` and `KenBurns.new_image`. What a window
shows, video or image, is the item, and the trace the visualizer draws is the trace
or a drawing. A frame a User puts up itself is a `FlickFrame`, asked for with
`User.own_frame()`, put up over mpv by `FlickOverlay` (`funestra.flick_overlay`)
or wherever a window's `UsersFrames` puts it (`Funestra(users_frames=...)`);
`DevicePanel.drawing`, `MpvRenderEngine.has_frame_to_draw` and
`satellite_hud.thumbnail_rect` are the rest.

What goes between processes keeps its spelling, since the apps' Funestras run
out of venvs that update apart: the hold verb, its constant named as it is
spelled, and a status's field for the image keep the old word. The old names
answer for every checkout from before (`funestra.renamed`): the flick module's
old name and its classes, and the old names of `UsersFrames`, its keyword,
`FunestraStatus.image`, `DevicePanel.drawing` and
`MpvRenderEngine.has_frame_to_draw`; and a Funestra asks a User, an engine or a
radio an app hands it by its old name where it lacks the new one (the old names
of `own_frame()`, `showing_image`, `image_time`, `seek_image`, `hold_image_for`
and `tick(image=...)`), through the new `renamed.value_of` and `renamed.keyword_of`
beside `method_of`.

## 2026-10-28 — a block painted at the foot by a source in another program

A source that paints a block at a panel's foot (Origenerator's Job Queue) could
hand it over only to a Funestra in its own program, so a panel Fun Time
publishes for a Satellite could carry none. `satellite_hud.PaintedFoot` is such
a block painted to a file: the panel's text carries it, the panel draws
the file where the block goes and names its buttons on hover, and a press on
it is said to the panel's side (`portrait_foot_press|x|y`), which is how a
published panel's presses find their way back to whatever drew it.

## 2026-10-28 — the Broker button, and what a press on it does

Fun Time put a Broker button on the OSR2 line and answered its press, and
Origenerator, which draws the same line, had none. Both now take it from here:
`console.osr2_controls(broker_running=...)` is the button and `BROKER_PRESS` its
verb, and the new `broker` module says whether the Broker is running
(`is_running`) and answers the press (`press`): it starts the Broker's tray from
its launcher, or asks the Broker to stop through the file its
`broker_contract.json` names. The reader of that document came from Fun Time
too (`read_contract`, `BrokerContract`), with `tray_launcher_in` for a host that
knows only the Broker's checkout.

## 2026-10-24 — a verb or a list acts on the image on screen, one that has just moved on included

A Funestra follows an image that moved on by itself (a still at the end of its
pace, a clip at its end) at its next tick, and a verb taken before then acted on
the image before it. A lock or a pace of nought held the next image on
screen while the Funestra went on counting the one before it as current, so
going back skipped the image that had been locked, as it did in Origenerator
Slideshows on 2026-10-18; going back went to the image before that one, a
trash dropped it, and an item asked for next came up after it. A new list taken
in that moment left the new image up under the old one's name. A Funestra
follows such a move before it takes a verb or a list, from its files or from a
host in the same process (`Funestra.apply` and `Funestra.take_the_list`, through
the new `Playback.follow_a_roll`). The tests'
`FakeEngine` keeps only the entry it is playing when its list is trimmed, as
mpv's `playlist-clear` does, and says which that is (`playing`).

## 2026-10-24 — the engine imports where Windows' libraries are missing

`mpv_engine` bound user32 while it was being imported (from v0.1.563, to read
a window's size for the close-ups), so an app whose checks import its modules
with ctypes' Windows half removed, as fun_time's `test_win32_loader` does, could
not import Funestra at all. It binds user32 the first time a window's size is
asked for now, and `tests/test_imports_without_win32.py` imports every module
that way.

## 2026-10-23 — every Funestra draws in shared_ui's colors, marks, lettering and spacing

Every color, mark, face, text size and spacing a Funestra draws with is one of
shared_ui's, and `tests/test_family_look.py` holds it there. Gone, each replaced
by the family's own: `hud_panel.BODY_PT`, `TINY_PT` and `px` (shared_ui's
`SIZE_*` and `in_pixels`), `hud_panel.draw_icon` and `draw_minimize_bar` (the
family's marks), and `timeline.RED`; `drive_readout.DISABLED_INK` and
`hud_icons.MINIMIZE_ICON` keep their names over the family's gray and minus.

Numbers that moved: the act labels down a satellite's map 7 to 8 points, a
flick's loading message 13 to 14; the Main Funestra's HUD's row gap 5 to 8, a satellite
panel's inset 12 to 16 and its padding 10 to 8, the satellite map's row gap
12 to 16, the panels' and tooltips' corners 8 and 4 to the family's 4. A
satellite's title steps down through the family's four sizes to fit and is cut
short at the tiny one, where it used to shrink through every point size down
to 1.

## 2026-10-23 — a host in the same process drives its Funestra as a session drives one

`Funestra.apply` takes one verb as a line of the command file is taken,
`Funestra.take_the_list` a list as a line-by-line read of the playlist file is
taken, and `Funestra.status_fields` is what the status file says, so a host
running a Funestra in its own process can hand it the very verbs and list a
session's Funestra drains from its files and read it back the same way. The
status carries `loads` and `idle`, so a source sees the same file opened again
and one that would not open. A pace of nought holds a clip that finishes as it
holds an image, without locking it. `LET_GO` plays nothing, so the file on
screen can be moved or deleted even when it is the only one in the list.

## 2026-10-23 — the radio and an image's row come back

The change of 2026-10-17 is back, with the apps' halves (fun_time#468,
origenerator#444) shipping beside it: `Funestra.clip_row` is
`Funestra.item_row` again, and `image_time`, `seek_image` (each then under its
old name), `radio`, `MpvStation` and the hold verb return. A still the engine ends on its own
clock is ended only by the clock started for the file on screen, so an image
mpv rolls onto by itself at the end of a clip stays up until the Funestra
follows the roll. Ended by the clip's clock instead, it asked mpv to move on
from the last entry of its playlist, which mpv refuses: the error that closed
Fun Time's room twice on 2026-10-20.

A host that builds its Funestra in its own process, as standalone Origenerator
builds its Slideshow's, can hand it the radio it plays (`radio=`, anything a
`radio.Tuner` describes), be told the volume whenever the viewer moves it on
the panel (`on_volume_moved=`), and set that volume itself (`set_volume`).
`Radio(together=True)` tunes every station in while an image is up, which is
how Standalone's three play at once.

## 2026-10-21 — every Funestra runs ahead of background work through one piece of code

`funestra_priority.ahead_on_the_processor` moves here from Fun Time's
`main_funestra`, where the Main Funestra, the satellites and the headset ran
inside it. Origenerator's Slideshow Funestra is the one that did not: beside a
busy computer its image's move was pushed two to four times in 0.3 s instead
of eighteen. It now runs inside the same block.

## 2026-10-20 — a source can name an item to come up next

`PLAY_NEXT <playlist line>` puts an item right after the one on screen without
taking the screen from it: moved there when it is listed already, the funscript
column taken as its script, and waiting behind a held item until the hold is let
go. Fun Time sends it for whatever arrives in a Funestra's library while that
Funestra plays its Latest list. Genau's flick sequence takes the same placement
(`FlickSelectionController.play_next`), and both lists put an item next through
`up_next.put_up_next`, which `PLAY_FILE`'s splice now goes through too.

## 2026-10-19 — the radio and an image's row are taken back out

The change of 2026-10-17 (an image keeps its row, timed on the engine's own
clock; an image held short of its pace; a Funestra plays a radio) is reverted
whole. It asked the engines the apps hand a Funestra for `image_time` (then
under its old name) and
`radio_station`, Origenerator's half never shipped, and so Origenerator could
take no release after v0.1.520. It comes back together with the apps' halves
(fun_time#468, origenerator#444). `Funestra.item_row` is `Funestra.clip_row`
again, and `image_time`, `seek_image`, `radio` and `MpvStation` are gone.

## 2026-10-19 — a window builds a new video output when its graphics card goes

A graphics driver restart took every Funestra window's video for the rest of
the session: mpv's d3d11 output went on failing on the device Windows had taken
away. A windowed engine (`MpvEngine`) now hears that in mpv's own log (DXGI's
codes for a device that is gone) and two seconds later has mpv build it a new
output (`lost_gpu.LostGpu`), on which the clip plays on where it was, its
overlays with it, and a track mpv gave up on meanwhile is picked up again. An
output that does not come up, or goes again within half a minute, is built again
after twice the wait, up to half a minute. `screenshot_bgra` gives None when mpv
cannot take a frame, as it said it would, rather than raising. The headset's
engine (`MpvRenderEngine`) draws in its host's OpenGL context, which a driver
restart takes with it and which nothing of mpv's can bring back, so it is as it was.

## 2026-10-19 — no module keeps an `__all__`, and the dead-code check reads the apps

Every module's `__all__` is gone, and `tests/test_consumer_imports.py`, which
held each one against what the apps import, with them: a name without a
leading underscore is one the apps may use. The dead-code check is now
`tests/test_dead_code.py`, the family's vulture scan read with this repo's
tests and the apps beside it as its callers (app_support v0.1.247), and
`vulture_whitelist.py` names the callers it cannot read. Taken out first,
since nothing but this repo's own tests reached them: `loading_mark` whole,
`RobotHandTCodeDriver.ease_in`, `status.stamp_the_playhead`, and
`Funestra.OVERLAY_IDS` with `Funestra.PANEL_OVERLAY_ID`. `file_channel` and
`flick_folder` hand on what they import from app_support as before, and
`test_hud_drawers` reads the apps through app_support too.

## 2026-10-17 — an image keeps its row, and a Funestra plays a radio

An image no longer takes the row off its panel: the row's track and visualizer
are the image's time on screen, read off the engine (`image_time`, then under
its old name), and a press along the track moves that time (`seek_image`), its
slow zoom with it.
For that the engine keeps a still's time itself: mpv holds every still up
(`image-display-duration` is `inf`) and the engine ends it at its pace, as it
ended a swapped-in still before. Gone with that: the engine's `eof`, which
nothing read, and the four-second pace mpv opened on, which the first load
always overwrote. `Funestra.clip_row` is `Funestra.item_row`, and the panels'
`clip_row` arguments are `item_row`, since an image carries the row too.
The hold verb holds the image on screen for less than its pace, its move
still made at the pace, so a source that moves an image on early lets the
Funestra do it and the scrubber count it down.

A Funestra whose playlist has a radio file beside it (`radio.radio_file_for`)
plays the stations it deals (`radio.Radio`, each an `mpv_engine.MpvStation`
opened from the engine's `radio_station`), one heard while an image is up.
`radio_file_for`, `write_radio`, `MpvStation` and the hold verb are for the
app that deals the stations and paces the images, and are declared in
`__all__` once it imports them.

## 2026-10-17 — an image's move starts when the engine puts it up

An engine starts an image's Ken Burns move when it opens a clip (`load`) and
when it settles on the clip mpv advanced onto, and never on mpv's report of a
new file, which skipped a list coming round to the file it left. The engine's
`drop_consumed` is `settle_on_the_next`, so a host's fake engine standing in
under `Playback` answers to the new name.

## 2026-10-16 — a locked image punches in on its places

A playlist line can carry the places in an image worth a close-up, after a
second TAB (`PlaylistItem.points_of_interest`), and a locked image's move,
each time it comes round, goes to one of them picked at random or to the whole
image, the whole image as often as all the places together
(`KenBurns.set_points_of_interest`, `Moves.stop_among`, `Moves.close_up`): each
close-up is framed as close as its window fits the place (`Fit.framing`), and
makes one of the three ordinary moves on top of that framing, so it zooms and
pans across the window as far as a move over the whole image does however
close it is. Origenerator fills the column with the places an enhancement's
fixes found. The item stays the pair it was, the places riding beside it.

`Fit`, `CLOSEST` (once `CLOSEST_AIM`) and the window-size readers the aim took
with it on 2026-09-28 are back, framing these close-ups.

## 2026-10-13 — cruise control is gone

Human-inspired motion outclassed it, and Fun Time and Origenerator took it out
of every control they had for it. What went from here: the dice and the summed
waves (`cruise_control`'s `CruiseControlState`, `enable_cruise_control`,
`disable_cruise_control` and `tick_cruise_control`; `wave_stack`'s `bars`,
`position`, `position_ahead` and `trace_window`), Genau's `TOGGLE_CRUISE`,
`CRUISE_ON` and `CRUISE_OFF`, the status file's `cruise` line, the drive
visualizer's drawing of the stack, the driver's stack position, the cc button on
`aim_row`, and `GenauControls`' `cruise_control_state` and `set_motion_phase`,
whose one caller was cruise control letting go. So did the verb-name
constants nothing has read since the crossing a second Genau made went on
2026-10-10 (`HAND_SPEED`, `HAND_AMP`, `HAND_CENTER`, `LEARNED_ON`,
`LEARNED_OFF`).

A branch from before then still spells all of it, and runs on whatever this
package an app's venv holds, so it keeps working with cruise control as
nothing: `cruise_control` keeps a `CruiseControlState` that never turns on and
three functions that do nothing, `wave_stack` stays an empty module, and
`GenauControls`, `RobotHandTCodeDriver` and `aim_row` drop the arguments it
still hands them (`renamed.drops_retired_arguments`). Its keys and words for
cruise reach Genau as verbs it refuses and logs. None of those is declared;
they go once no checkout names them.

## 2026-10-12 — the Main Funestra's HUD draws the host's list and bar itself

Only a Funestra draws a HUD, and the Main Funestra's HUD's `host_block` let a host paint
its own block into it, which Fun Time VR's headset did for its projection list
and Angle bar. `host_block` is gone. A Funestra takes `host_controls` instead
(`host_controls.HostControls`): something that says what its list and bar
show now (`hud()`, a `HostControlsHud` naming what is chosen, the list in
order and an optional `BarHud` with its label, value, ends and unit), and is
handed back the row picked (`pick(index)`) and the value the bar is set to
(`set_bar(value)`). `HostControlsSection` paints them at the Main Funestra's HUD's foot,
exactly as the headset did, and `HostControlsPress` keeps the list open or
the bar held and places each press; the Main Funestra's HUD offers every press to them
first, as before, and `ConsolePainter.host_controls_layout` says where the
field, the bar and the list's rows landed. The field and the list are
`shared_ui.dropdown_pil`'s, the dropdown the headset's dashboard draws, and
the bar's track is `hud_panel.draw_track`, which the volume control's slider now
draws with too.

## 2026-10-11 — the repo, its folder and its package are all funestra

The package `funestra_core` is `funestra`, the repository `haglio/player_core`
is `haglio/funestra`, and the distribution `player-core` is `funestra`. The
"core" had meant the part all the players shared, and a Funestra has none.
`funestra_core` answers as an old package name exactly as `player_core` does,
and both are kept by one finder in `funestra/renamed.py` (`answer_as`), so a
module reached through either is the very module `funestra` holds. `timeline`
no longer declares `bar_track_x`: only this package's own `hud_row` and
`pointer` reach it now, so the consumer gate called it published for nobody.

## 2026-10-10 — the Main Funestra's HUD makes room for a block its host paints

`ConsolePainter.rgba` and `bgra` take a `host_block`: anything with a `height`,
a `least_width` and a `draw(image, rect)`, compared by value. The Main Funestra's HUD widens
to its `least_width`, gives its `height` a section of its own at its foot, under
the clip's row, has it draw itself there before any tooltip, and says where in
`host_block_rect`, which the host reads to place a press. A control only one
host has goes inside that host's one panel this way, rather than on a second
panel beside it: Fun Time VR's projection list and angle bar are the first.
A Funestra takes the same as `host_block`, something that says what it draws
now (`drawing()`) and takes the presses on it (`press`, `drag_to`, `holding`,
`release`, each in the panel's own pixels with the rect it landed in); its
console offers every press to it before anything of its own.

## 2026-10-10 — a flick's track runs its time on screen, a dial beside it goes round with the loop, and the row is one line

A flick has two senses of time, and its row at the Main Funestra's HUD's foot showed the
wrong one on the track: how far round its loop the motion had taken it, counted
in frames. The track is a scrubber, so it now runs the time the flick has had of
its turn on screen -- filled left to right over the seconds the flick gets, and
round again while the flick is held, since the count runs under the lock too
and the lock only decides whether the next flick comes at the end -- and a
press along it puts the flick that far into its interval. The loop has no start
or end to scrub between, so it is a dial at the row's left end: a clock hand
going round once per turn, a mark at twelve o'clock at the loop's A end and a
dot at six at its B end, and a press on it puts the loop (and the device, which
the frame shows) at that point.

Both rows read the same way, the frame of how many and then the time, "frame
7 / 20 · 0:04 / 0:10" for a flick and "frame 1260 / 5850 · 0:42 / 3:15" for a
video (which used to read "0:42 / 3:15 · frame 1260"), so a flick's row differs
from a video's by its dial alone, and its frames sit beside the dial and its
time beside the track. `framed_playhead` says it, and `video_playhead` says it
for a video whose frame rate is known. The frame counts up in the room its last
frame takes, right-aligned behind figure spaces (`FIGURE_SPACE`, as wide as a
digit in the visualizer's face), so nothing after it moves as it gains a digit,
as the clock already held still by taking its length's fields; `flick_playhead`
pads its frame the same way.

The row is one line now wherever it is drawn: a flick's dial, the visualizer, the
track, and the volume control, 64 pixels wide where it was 112, flush with the
row's right end as the first part is with its left, a few pixels between each.
A video's track is what the heatmap and a seek need room on, so a panel too
narrow to leave it at least as long as everything else on the line widens
until it does, sized for a video of under an hour so it keeps one width from
one to the next. A flick's track has no heatmap and nothing to find along it,
so it is at most 96 pixels and no panel widens for it past the 60 it needs to
be pressed. `bar_track_x` now starts a track after a visualizer wider than half
the row, where it used to start it at the middle, under the visualizer.
A console held to one width, as the headset holds its own, is held at least as
wide as the widest row it can carry (`RowSection.least_width_for_any_row`), so
it keeps that one width whichever row it carries, or none.
The row used to stack the time above the track on a panel narrower than 518
pixels, start a wide row's track at a fixed 193, and keep a margin at each end.
The time and the frame count are words alone, no longer in a pill like the
chip's.

`loop_dial` (new, private): the dial and what a press on it names.
`RowHud.loop` is a flick's frames played of how many, which the dial goes round
with; `RowLayout`, from `row_layout`, is where each
part of the row landed, and `row_part`, `scrub_to`, `turn_to`, `volume_to` and
`RowPress` read it, as do the panels (`ConsolePainter.row`, `HudTargets.row`)
and the overlays (`ConsoleOverlay.row`, `HudOverlay.row`) in place of a rect.
`bar_track_x(left=)` takes where the track starts, `progress_bar_bgra` takes the
track, and `HeatmapStrip.update` is handed the track's width rather than the
row's. `readout_width` is the room a visualizer takes, and `volume.TRACK_GAP` the
gap between the track and the volume control, which `MARGIN` was. `FlickAdvanceState`'s
`elapsed` and `set_elapsed` are the track's two halves,
`FlickRenderController.playhead` the dial's and the visualizer's frame, and
`GenauRefreshController.seek_the_time_on_screen` the press reaching the engine;
`set_locked` and `toggle_lock` are gone, the flag being all that was left of
them, and nothing outside this package ever called them. A frame a User
puts up carries both senses -- `played` and `count`, `elapsed_ms` and
`interval_ms`, with `seek_time` and `seek_loop` for the two presses -- and
still takes `seek` for `seek_loop`. `READOUT_SLOT_W`, `readout_shares_the_row`
and `BAR_INSET_X` are gone with the stacked line and the margins;
`lower_edge_height`, `readout_xy`, `on_readout`, `timeline_x`, `timeline_bgra`,
`pointer.time_at`, `HudOverlay.row_rect` and `ConsolePainter.row_rect`, which
only the headset's old copies of the row and Genau's old console panel reached,
keep answering in their old shapes for the checkouts from before
haglio/fun_time#391 still open on this machine.

## 2026-10-10 — `console.shape_label` is no longer offered

Fun Time takes the row that aims the device from here too now (fun_time #394),
so no consumer names the waveform itself any more, and `shape_label` leaves
`console.__all__`. It stays defined, since the row names the waveform with it
and branches made before the move still import it.

## 2026-10-10 — the Player is the Funestra, and the mpv object inside one is its engine

The Player became the Funestra on 2026-10-07, and the code now says so. The
package is `funestra_core`. The mpv object a Funestra plays through is its
engine, the word Fun Time's startup alert already uses: `mpv_player.MpvPlayer`
is `mpv_engine.MpvEngine`, `render_player.MpvRenderPlayer` is
`render_engine.MpvRenderEngine`, and `Playback`, `HudOverlay` and the rest take
`engine`. The verbs are `funestra_verbs`, the record every status file leads
with is `status.FunestraStatus`, a panel names its Funestra in
`HudModel.funestra` and `ConsoleModel.funestra` (published under `funestra`
beside the old `player` key), and `console.kino_shows` is what
`main_player_displays` was. The prose says Funestra where it meant one, and
Kino where it meant the Main Funestra's video.

Nothing from before the rename stops working yet, the same way the flicks
rename set out: `player_core` is a package whose finder hands back the very
module `funestra_core` holds for each old dotted name, `mpv_player`,
`render_player` and `player_verbs` forward their old names, `status` answers to
`PlayerStatus`, and `Playback`, `HudOverlay`, `HudModel` and `ConsoleModel` take
`player=` and answer to `.player`. `answers_to_old_names` now lets an old
keyword win over the new one beside it, which is what `dataclasses.replace`
hands it. `tests/test_old_names.py` and `tests/test_renamed.py` hold each of
them. The distribution and the repository keep the name player_core for now.

## 2026-10-09 — the minus sits where the plus does

A panel's minus is in its corner nearest the window's, on the very spot the
plus takes once the panel is minimized, so a second click without moving the
mouse opens it again. In an upper corner the title moves over to make room; in
a lower corner the Main Funestra's HUD's last block does, and a satellite panel's map leaves
that corner free already. The minimized plus, and the plus a corner shows, sit
that far in from the window's corner too.

`hud_minimize.minimize_rect` is gone for `corner_button_rect(corner, panel=,
inset=)`; `hud_placement.hud_origin` takes an `inset` and `block_x` a
`reserve`; `HudPlace` carries the panel's `inset`; `satellite_hud.MINUS_INSET`
is the satellite panel's. `HudOverlay(minus_on_the_panel=False)`,
`ConsolePainter(minus_on_the_panel=False)` and `HudRenderer.render(...,
minus_on_the_panel=False)` leave the minus off for a host that hangs it outside
the panel (Fun Time VR's), and an overlay that does draws nothing while minimized.

## 2026-10-09 — a click in any corner sends the HUD there

`hud_corners` (new, private to this package): a press in a corner of a
Funestra's video that its HUD is not in asks for
`<player>_hud_restore_at|<corner>` wherever the panel's own presses go -- the
room, or the program running on the window -- which moves the HUD there and
opens it if it was minimized; the pointer in such a corner puts a plus where
the minimized HUD would sit, named "Move this HUD here", or "Show this HUD
here" beside a minimized one. A press anywhere else on the video is still a
press on the video, and so is one in the HUD's own corner. `Funestra.leave()`
is the pointer leaving the window, which takes the plus down and the panel's
tooltip with it.

A panel says where its HUD sits as a `HudPlace` (whose HUD, which corner, how
far in from the edges, whether minimized): `HudOverlay.hud_place`, and
`ConsolePainter.hud_place` for the Main Funestra's HUD. `plus_button` and `plus_bgra` draw
the plus for a corner or a side, which is what the headset hangs beside its
players.

`console_hud._MARGIN` is `MARGIN` and `hud_minimize._mark_font` is `mark_font`
now that the corners read them, and `hud_placement._corner` is `corner_at`.

## 2026-10-10 — `console.aim_row` is declared

Origenerator takes the row that aims the device from here now (origenerator
#383), so `aim_row` joins `console.__all__`. `shape_label` stays offered until
Fun Time, which still names its waveform with it, takes the row too.

## 2026-10-10 — Genau's clips are flicks

The word "clip" now means a video cut out of a whole one, so Genau's short
looping videos needed a name of their own. The apps show and hear them in the
word each one's content overlay gives under `genau_flick_words`, which is
library vocabulary and so never in source; in source they are flicks. The eleven
`clip_*` modules are `flick_*` modules, and every name in them and in the
`genau_*` modules that said clip says flick: `FlickAdvanceState`,
`FlickCacheStore`, `FlickLoadController`, `FlickRenderController`,
`FlickSelectionController`, `FlickSequenceController`, `FlickFlip`,
`FlickScrub`, the flick frame class, `flat_flicks_in`, `vr_flicks_in`, `scan_flicks`,
`load_flick_frames`, `move_flick_to_trash`, `playhead.flick_playhead`, and the
keyword names and attributes of each. Genau's seconds verbs are
`FLICK_SECONDS_DOWN`, `FLICK_SECONDS_UP` and `FLICK_SECONDS`; its status says
the flick on screen as `flick=`; its audio companion hears `FLICK <stem>`.

Nothing from before the rename stops working yet. Every open branch of an app
runs out of that app's one venv, and the everyday checkout goes on running the
old spellings until the main verifier moves it, so the old names stay: each
`clip_*` module forwards its old names to the `flick_*` one, the renamed
classes take their old keyword names and answer to their old attribute names
(`player_core.renamed`), the old seconds verbs are still answered, the status
still carries `clip=` beside `flick=`, and the notifier says `CLIP <stem>` after `FLICK <stem>`. `tests/test_renamed.py` holds
each of them, and `tests/test_consumer_imports.py` counts a name a consumer
imports under its old spelling as reaching the name it became. They go, in one
change, once no checkout of fun_time, genau or origenerator names them.

## 2026-10-10 — the row that aims the device is built here, and its waveform button wears the waveform

Fun Time and Origenerator each declared the same row of buttons for the OSR2 --
cruise, human inspired, the waveform, the quarter offset and the four control
states -- so it is built once, as `console.aim_row`. The waveform button on it
wears the waveform the motion is in, sine, triangle, square or sawtooth, from
shared_ui's marks, where it wore the sine for all four; the sine keeps the mark
named `wave`, which every version of shared_ui draws. `aim_row` is declared
once a consumer imports it, in the landing after that one.

## 2026-10-10 — the crossing a second Genau made into the room is gone

Genau has no window of its own since v0.1.414, so nothing arrives beside the
Genau that has the room any more. `crossing.py` and `genau_arrival.py` are
gone with the tests that drove them; `GenauRefreshController` no longer takes
`arriving`, `let_go`, `present_scene`, `set_hud_mode`, `console_file` or
`set_console` (the Funestra draws the Main Funestra's HUD now, off the Main Funestra's HUD file);
`GenauReadout` no longer takes `console_file`, `set_console`, `current_clip` or
`publishing`, and keeps the `DriveHud` it last built as `drive`;
`GenauNotifier` no longer takes `held` and has no `let_go`; `ClipSelection.follow`
and `Flag.moved` are gone with their callers. No sibling reached any of these.

## 2026-10-09 — a Main Funestra's HUD can be drawn as the device's section alone

`ConsolePainter(device_only=True)` draws the rows that aim the device, the line
naming who has it, and the visualizer, and nothing else: no minus, no status line
or file name, none of the source's rows and no clip row. It is for a Main Funestra's HUD a
host sets into its own window with nothing playing under it -- Origenerator's
main window, whose console drew a minus that did nothing and a status line about
a slideshow that was not open.

## 2026-10-09 — a locked image makes a new move each time it comes round

A locked image made the one move it was dealt over and over: the move changed
only when its host opened the image again, which a Funestra holding a lock
never does. Locked, an image is now dealt the next move each time its move has
run its course -- never the kind it just made, as between two images -- and
its rounds keep time from when it came up. Letting go of the lock finishes the
round it is in, where it used to jump to the end of its move.

`KenBurns` takes `looping` when it is made, and `set_looping` takes the time
like every other change to it, so a lock let go just after a round ended still
starts that round's move.
## 2026-10-09 — a Funestra wears the panel its own program hands it

A standalone Origenerator's Slideshow runs on a Funestra now (step 4 of the
plan): the one Funestra that app activates for a Slideshow, on a window of its
own, with no room publishing a panel for it. So a Funestra takes `panel=`, a
callable answering the `HudModel` to wear, and draws it where a session would
have published one; its presses come back through `apply_command`, the way the
window's file verbs do, and a press on the video asks what runs on the window
to pause (`OMNIPAUSE_TOGGLE`) where there is no room to ask. `HudOverlay` takes
the same pair (`panel=`, `post=`) beside its file pair, keeps the visualizer a
program composes into its model (a session's panel never carries one, and the
room's motion file fills it in), and hands the pointer on the block its source
paints at the foot back to that source -- `foot_press`, `foot_drag`,
`foot_release` and `foot_wheel`, each with where it landed in the block's own
pixels -- since only the source knows what it drew there; `HudTargets.foot` is
where that block landed. A Funestra opens heard when told (`muted=False`,
through `on_window` and `VolumeControl`), takes the wheel (`wheel`), and
`Playback` lets go of its item (`let_go`, for a file about to be moved) and says
when the player has nothing up (`idle`). `Pointer` (package-internal) takes what
a press on the video does rather than the dashboard file, and no longer takes
the window size it never read. `Funestra.press` and `motion` keep their
`window=` for the consumers that pass it. The four foot verbs are declared once
origenerator reaches for them, in the landing after that one.

## 2026-10-09 — the Funestra declares what the Main Player reaches, and the second window's verbs go

Fun Time's Main Player runs Kino and Genau on one Funestra now (fun_time #379,
genau #152), so what it reaches is declared: `player_verbs.SHOW`, the clip module's image class
and `funestra.User`. What served the second window goes: `DISPLAY_ON`/`DISPLAY_OFF`
(nothing sends them -- the desktop's switch says SHOW, and the headset's main role
answers SHOW), the `hud=` line of Genau's status (its one reader was the main-slot
handover that swapped the windows), `clip_preload` (the window's first-clip preload,
imported by nothing), and the genau package's entry among the known HUD drawers
(there is no genau package). `genau_controls` keeps its `hud` flag: the desktop's
Genau sets it when it loses the window, and the engine stops rendering on it.
## 2026-10-08 — a window follows its playlist file, and fifteen HUD names are declared again

`PlaylistFollower` (new, private to this package): a window takes the list its
playlist file holds whenever that file changes, and `RELOAD_PLAYLIST` only brings
that read forward. Until now the verb was the only way a new list ever reached a
window: the host writes the file and queues one line, `append_command` drops that
line when the queue is held for longer than 25ms and tells nobody, and the window
then played what it had with the new list sitting on disk beside it for the rest
of the session. Fun Time's flake gate caught it twice on the landscape player,
coming back into Origenerator mode.

Declared, fifteen names the apps already import: `hud_row`'s `MUTE`, `SCRUBBER`,
`VOLUME`, `RowHud`, `row_part`, `scrub_to` and `volume_to`; `hud_panel`'s
`draw_button`, `fit_text` and `text_width`; `satellite_hud`'s `BLOCK_GAP`,
`CTRL_BTN` and `MAP_THUMB_H`; `volume`'s `MAX_VOLUME` and `MIN_VOLUME`. A module
lands here private and is declared once an app reaches for it, and that second
half had not happened for the row, the panel or the two HUDs.

A defect left alone: the merge gate does not catch an undeclared name. Its
`prepare` step clones genau, fun_time and origenerator next to the checkout so
`tests/test_consumer_imports.py` has consumers to read, and the run for `e58de4e`
reported that test as skipped -- which is what it does when it finds no sibling
importing this package. The clones are not landing where the scan looks, so that
gate has never once held this surface.

## 2026-10-08 — the clip's row is a block of the panel, and nothing is drawn along a lower edge

A Funestra laid the track, the time visualizer and the volume control along the lower
edge of its video while the panel it wears sat above them: two panels on one
screen, and in the headset a wrapped video smears such a row round the nadir.
The row is a block of whichever panel the window wears now -- the room's
console on the main slot, else the published HUD -- so `Funestra` draws exactly
one thing over its image, plus the loop's two frames hanging under it.

Gone: `Funestra.SCRUBBER_OVERLAY_ID`, `VOLUME_OVERLAY_ID` and
`READOUT_OVERLAY_ID`, with `OVERLAY_IDS` down to the panel and the loop's two
frames; `VolumeControl.press_at` / `drag_at` and `RoomVolume.press_at` /
`drag_at`, the panel placing the press on the volume control instead; and
`ConsoleOverlay.tick`'s `lower_edge`, there being nothing down there to clear.

New: `hud_row.RowPress`, the one placement of a press on the row, which both
panels hold and hand `seek` / `set_volume` / `toggle_mute`; `RoomVolume` grows
the `toggle_mute` and `set_level` `VolumeControl` already had, so both answer
the same two verbs. Each panel reports `row_rect`, the row in its own
coordinates, and `row_track`, the track's two ends and the y under the panel in
the window's -- `hud_row.track_on_screen` and `UNDER_THE_PANEL_GAP`.
`loop_thumbnail_xys` takes `top` in place of `win_h` and hangs the frames
there. `HudOverlay.tick` takes `heatmap` where it took `funscript`: a panel is
as wide as what is on it, so its host measures the track and builds the colors
across it, and `hud_row.fitting` drops a fill of the wrong length rather than
letting `timeline.progress_bar_bgra` raise -- which took mpv's render loop with
it and left a window showing nothing at all. `HeatmapStrip.update` builds
nothing for a width of 0, which is a host that has not measured a track yet.

## 2026-10-08 — a HUD is divided into sections, and the Main Funestra's HUD's device rows ride apart

Both painters lay their panel down as a stack of sections with a line across
the slab between each (`hud_sections.stack`, `HudPanel.divide`). A player's
panel stacks its status, its declared buttons with the speed row, the clip's
row, the device, the source's foot block and the nav map; the main console stacks
its status, its declared buttons, the device and the clip's row.
`satellite_hud.FAMILY_GAP` is gone, `panel_layout` takes the status section's
height as `status_h` and a foot's as a plain `foot_h`, and the Main Funestra's HUD's
`_ROW_GAP` is `_BLOCK_GAP`, the gap between the device's own parts.

`ConsoleModel.osr2_rows` is new and published as `osr2_rows`: the rows that aim
the device, drawn at the head of the device's section as `HudModel.osr2_rows`
already were. A console older than this one drops the key, so a source that
publishes its aim row there waits until every app drawing its Main Funestra's HUD runs
this version.

## 2026-10-08 — the Funestra draws the main slot's console, and everything else the Main Player drew

Everything Fun Time's Main Player painted over its video is the Funestra's drawing
now, so the Main Player can become the Main Funestra in the fun_time landing that
follows: the Main Funestra's HUD the room publishes for the main slot (`console_overlay`,
read off the Main Funestra's HUD file and the drive file the same way the satellite panel is,
its presses and the OSR2 visualizer's drags posted on the dashboard's channel), the
scrubber with a scripted item's colors, the zoom while a stretch is marked and the
two frames of a running A/B range (`scrubber`, which is the Main Player's
`overlay` module moved here whole), the room's volume control beside a Funestra's own
(`volume_control.RoomVolume`), and the black a Funestra shows when the room gives
its rectangle to another window (`display`).

`Playback` carries what every User of a Funestra shares and the Main Player kept
to itself: it can open holding its item, seek by a step, owe a seek mpv will not
take yet, keep a mark no seek may rewind before and an A/B range mpv goes round
(the loop *recording* stays with Kino; these are the stretches it marks and
repeats), say where in the list it is, whether its item is portrait, and how
many items it has opened.  The Funestra answers TOGGLE_LOCK, SET_VOLUME (when
its sound is the room's) and DISPLAY_ON/DISPLAY_OFF, names its ten-second seek
step `SEEK_STEP_MS` for the players that have to seek alike, publishes
`portrait`, and takes a `User` that runs on it in the same process: its verbs are
asked before the Funestra's own, it takes a pass of its own each frame before
the playback advances, its lines ride in the status file and it heads the
console.  New names stay undeclared until fun_time imports them; the follow-up
declares them.  `heatmap.ScriptColors` went: the strip does its job.

## 2026-10-08 — `wave_stack.bars` is declared, and the dials are no longer offered

Origenerator now reads the Robot Hand's Amp, Speed and Center as
`wave_stack.bars`, and its hold no longer puts them back through
`robot_hand.set_dials`, so `bars` joins `wave_stack.__all__` in place of
`dials`, and `set_dials` leaves `robot_hand.__all__`.

Both old names stay defined, `dials` as a second name for `bars`, until no
Origenerator branch names them: the machine's one venv runs every open branch,
and branches made before the rename still import `set_dials` and read
`wave_stack.dials`.

## 2026-10-07 — the mode called Video is Kino

`MainMode.KINO` and `SatellitesMode.KINO` replace the two `VIDEO` entries, and
the word they put on the wire is `kino`. "Video" stays the word for a video
file; only the mode was renamed, so that its name can mean nothing else. A
reader that does not know `kino` falls back on its default, which is this mode
at every reader the family has, so an app still pinned to an older release
reads a new file right; and a file still saying `video` reads as kino here, the
same way.

`VIDEO` stays on both as a second name for `KINO` until no Fun Time branch names
it. The machine's one venv runs every open branch, and 38 Fun Time worktrees
still said `MainMode.VIDEO` the day this shipped: without the second name each
of them would die on import the moment that venv took this release.

## 2026-10-07 — a Funestra: the window that draws its own HUD, and the gate on who else draws one

`funestra.Funestra` is the satellite program's run loop moved here without its
window: built on a way of playing and the files its User drives it through
(`Channels`), it plays what it is handed, answers the verbs, publishes the
status, and draws the published panel, the scrubber, the volume control and the
playhead visualizer as mpv overlays.  With it come fun_time's `satellite/session.py`
(`playback.Playback`), `satellite/runtime.py` (`funestra_controls`),
`satellite/status.py` (`funestra_status`), `satellite/versions.py` (the
`NEXT_VERSION` / `PREV_VERSION` verbs, in `player_verbs`), `satellite/hud_overlay.py`,
`satellite/volume.py` (`volume_control.VolumeControl`), `satellite/pointer.py`
(`pointer`), and the main_player modules the satellites borrowed: `play_points`,
`seeking`, `scripted_device` and `heatmap`.  Every name is declared in
`__all__` once fun_time's import of it has landed.

`tests/test_hud_drawers.py` fails the build on any consumer package that imports
a painter out of this one except the drawers still to move onto a Funestra,
listed in `KNOWN_DRAWERS`, and on a listed one that has stopped drawing.

## 2026-10-07 — Genau's clips folder forks into 2D and VR, and the trash folder follows it

`scan_clips` walks into the folders inside the ones it is given, so a 2D folder
split into `AI` and `non_AI` plays as one. `flat_clips_in` and `vr_clips_in`
name the `2D` and `VR` folders inside Genau's clips folder, and
`trash_folder_for` is where a condemned clip goes: the same place in the trash
pile beside the clips folder that it had in the clips folder. The three are
declared in `__all__` once an app that imports them has landed.

## 2026-10-07 — Genau plays a clip it is named, keeps a flip in the clip's record, and decodes every clip itself

`PLAY_FILE <clip>` puts a named clip up in Genau the way it does in every other
player: jumped to where the clip is in the order, or spliced in after the clip on
screen when it is not, and refused when the file is not on disk. Hosts wire it
as `GenauControls.play_file`, which `ClipSelectionController.play` answers.
Genau's drain now folds only a line's keyword to upper case, so a path arrives
as it was written.

`ClipFlip(metadata_root)` keeps a flip as `genau.flipped` in the clip's own
metadata record, under the record's lock, in place of `flipped.txt` beside the
clips folder; `flipped_record_for_clips_folder` is gone. A host that names no
metadata folder gets a flip that lasts the session and a log line saying so.

`load_clip_frames` no longer reads `.rhcache` frame caches: ffmpeg decodes a
clip three to six times faster than the caches load, and nothing has written
one since April. Its second argument and `cache_dir_for_clips_folder` stay
until no branch of genau or fun_time still passes or imports them.

## 2026-10-06 — the Robot Hand's Amp, Speed and Center are bars, not dials

The Main Funestra's HUD draws them as bars, and the code called them dials, a word the
screen never shows. So
`wave_stack.bars` and `wave_stack.Bars` are what `wave_stack.dials` and
`wave_stack.Dials` were, `RobotHandState.exact_bars` is `exact_dials`, and the
internal names and the prose follow. `wave_stack.dials` stays as a second name
for `bars` until Origenerator's tests, the one consumer reaching it, have moved,
and `robot_hand.set_dials` stays until Origenerator's hold stops calling it;
both go then.

## 2026-09-28 — a HUD button whose mark is missing says so on hover

shared_ui draws a stand-in, a rounded square with a question mark in it, for a
mark its installed version does not have, where it used to raise `KeyError`
inside the paint. `Button.tooltip_on_hover` is what a HUD shows for a button: the
source's own `tooltip`, and when the button's face is one of the family's icons
that shared_ui lacks, shared_ui's `tooltip_for` explanation on the lines under it.
`console.tooltip_at` and `satellite_hud.button_tooltip` answer with it, and the
satellite map's own loop, strike, expand and favorite controls ask `tooltip_for`
with their marks, which now sit beside their tooltips in `satellite_hud`
(`LOOP_MARK`, `EXPAND_MARK`, `FAVORITE_MARK`, `WRONG_ACTION_MARK`). A HUD tooltip
starts a new line wherever its text does, where it used to fold a line break into
a space.

## 2026-09-28 — a frame swapped in carries the still's move, and the aim is gone

`swap_still(path)` puts an image up in place of the one on screen and carries
on that one's move and its time: the move is not dealt afresh, and the swapped-in
image ends when the one it replaced would have -- onto the staged next clip, or
as `eof` where nothing is staged. It is how a host shows the frames of an image
still being made with the same move every other image gets.

The aim leaves with the one feature that used it: `aim_still` on the players,
`KenBurns.aim`, `Aim`, `Fit` and `CLOSEST_AIM` in `ken_burns`, and `AIM_STILL`,
`aim_still` and `aim_of` in `player_verbs`, none of which was ever in `__all__`.
The players stop reading their windows' size off Windows (`GetClientRect`), which
only an aim needed.

## 2026-09-26 — a still makes one of three moves, and a host can aim one

`push_still` no longer only creeps into the middle of an image. Each image
is dealt a move by `ken_burns.Moves` (which `still_push.StillPush` became, as
`ken_burns.KenBurns`): a zoom in about a spot anywhere in it, a zoom out from
one, or a pan from a corner to the opposite one at a steady `ZOOMED_IN`, never
the kind the image before had. A view reaches mpv as `video-zoom` and
`video-align-x/-y`, with `video-recenter` on for every player: mpv then places
the image itself, against the window and the file actually on screen, from
flush with one edge at -1 to flush with the other at +1 along a side it
overhangs, and centered along a side it fits inside, so no view and no pair of
properties half-set ever shows the window past the image's edge. A windowed
player reads its window's size off Windows (`GetClientRect`), an offscreen one
off the target it last rendered; only an aim needs it.

`aim_still(part, seconds)` is new: from wherever the image's move had got to
it eases, over *seconds*, onto the part `(x0, y0, x1, y1)` given in fractions
of the image -- as close as the window fits it, never nearer than
`CLOSEST_AIM` -- and holds there until the next file; on a player laying the
image out in tiles it aims at the middle tile.

Four defects of the old creep went with it. A room told twice that it was
frozen moved the image on by the time between the two. An image stepped to
while the room was frozen came up partway through its move. The move, whose
clock starts when the file does, a little before its first frame, ran out a
little before mpv ended the file and started over for those last frames; a
image whose hold has run out now waits at the end of its move for the next
file, and only a locked image, which repeats, makes its move again
(`set_loop_file` tells the move which it is). And between two files, while mpv
reports no video track, the last image was put back to its fitted size for
the frames before the next one came up; it is now left where it was. A pace of
nought holds a moving image where it is rather than snapping it back to its
fitted size, and an image held since it came up sets off with a zoom in from
that size.

## 2026-09-26 — the scrubber's frame is no longer published piece by piece

`framed_track`, `draw_border`, `draw_track_marks`, `BAR_BORDER` and `BORDER_W`
leave `__all__`. Fun Time's main player drew its funscript strip out of them;
it now asks `progress_bar_bgra(..., heatmap=)` for the whole bar like every
other player, so no app reaches for the pieces. They keep their names and
signatures, so a checkout still drawing the strip the old way runs as before.

## 2026-09-26 — a satellite HUD holds one size

The panel `satellite_hud_paint.HudRenderer` draws is laid out top down by
`satellite_hud.panel_layout`, and the nav map is its last block, under the
clip's row, the device and a source's own block, set off from them by
`FAMILY_GAP` (which `DEVICE_GAP` was). The nav map is one fixed box whatever it
shows: three cells a side are always kept, every cell is a slot
`slot_width(player)` wide (the widest shape a side's clips take at full height,
4:5 or 16:9) with the image centered in it and shrunk when it is wider, the
row-label gutter is `ROW_LABEL_GUTTER` wide, and the loop and "more seeds"
buttons stand past the axes' fixed ends. The box is kept before the first clip,
and the line under the status is kept while it is empty. A note after the file
name shortens the name rather than widening the panel (`name_line`), and a status
line too long for the panel is drawn at the largest size that fits
(`largest_size_that_fits`) rather than widening it.

Gone, having nothing left to do: `panel_height`, `thumbnail_rects`, `map_reach`,
`map_column_height`, `cell_width` and `CELL_W`, `MIN_GUTTER` and `MAX_GUTTER`,
`FILTER_ROOM`, `friendly_action_label`, and the painter's `gutter_width_for`.
None was in an `__all__`.

## 2026-09-26 — Genau says whether the clip on screen is portrait

`genau_status.txt` gains a `portrait=` line: `1` for a clip taller than it is
wide, `0` for any other, empty until a clip's frames are in hand. It comes from
`ClipRenderController.portrait`. Fun Time reads it to give Genau most of the
secondary monitor when the main player has the crown. `write_status_file` now
takes the text `build_status_text` makes, rather than repeating every one of its
arguments.

## 2026-09-25 — a player can lay a portrait video side by side across a wide window

`tile_to_fill(width, height)`, called with the window's size every frame, shows
as many copies of a portrait video as fit across a window wider than it is
tall, and one of anything else. mpv does it on the GPU: `tiles.glsl` widens the
video by the count and `video-aspect-override` letterboxes the widened shape,
so hardware decoding stays on. `source_dims` is the video's own shape, which
the override does not change. Fun Time's main player and portrait player call
it; nothing else does.

## 2026-09-25 — Genau's frame goes where the room holds the device

`PARK` and `RETRACT` are new verbs on `genau_cmd.txt`: the room is holding the
OSR2 at home, or at the far end. Neither stops the hand; `PAUSE` still does
that, and a hold the hand plays on under (output switched off) is a hold all
the same. From the verb until the hand drives the device again, the frame shown
is the device on the broker's own schedule: held where the frame was for
`device_walk.BROKER_HOLD_DELAY_MS` (the broker's `HoldScheduler.DELAY_SECONDS`),
then walked to that end over `PARK_SETTLE_MS`. When the hand takes the device
back, the frame eases from wherever it was onto the motion over the handoff
glide, as the device does, rather than jumping there. `PAUSE` alone still leaves
the frame where the hand let go. `GenauControls.room_hold` is built by
default, so no shell wires anything.

Where each hold keeps the device is `console.HELD_HEIGHT` now, one table the
visualizer's dot and the frame both read.

`clip_renderer.display_index_for_phase` is now only the phase-to-frame
arithmetic. Whether the frame holds still is the tick's to decide, since only
the tick knows the room is holding the device.

## 2026-09-25 — every player's scrubber can carry its funscript's colors

`progress_bar_bgra(..., heatmap=colors)` fills the track with a funscript's
colors, one RGB per track pixel, in place of the dark fill; the frame, the
cursor and the marks are the plain bar's. The main player drew that strip with
a copy of this frame of its own, and nothing else could draw it at all, so Fun
Time's side screens and headset could not show a script's colors. The panel
row's `heatmap` was handed to the bar as its loop bounds, which crashed the
first draw a host gave it; it now reaches the bar as its colors.

## 2026-09-25 — a source can put the newest frame of an image being made over the one on screen

`SHOW_FRAME <path to an image>` asks a player to draw that image over what it
is showing, and `CLEAR_FRAME` to take it off; a player drops it by itself when
its list moves on. Origenerator sends them for an image ComfyUI is still making
-- a generation, or an enhancement of the image on screen -- so a show on a
satellite shows the work as it comes in, the way its own window does. Neither
name is in `__all__` yet: the consumer gate calls a declared name no sibling
imports a name published for nobody, so they are declared once Fun Time's
players answer them.

## 2026-09-25 — a source can say something about the clip on screen, after its name

`HudModel.item_note` is published and parsed with the rest of the panel, and the
renderer draws it on the line under the status, after the file name and the same
` · ` the status line joins its slots with -- alone on that line where the player
names no file. What it is for: Origenerator's shows say there which version of a
image is on screen and whether a better one is being made or waiting to be,
which a satellite playing one of its shows had no way to show. Unset, nothing any
panel draws moves.

## 2026-09-22 — a Genau clip can be flipped half a loop, for good

`FLIP_ENDS` turns the clip on screen over: its frames are shown half a loop on
from where the device is (or from the broker's beat), the bar's seek goes back
through the same half loop, and `genau_status.txt` says `flipped=1` while it is.
The flip is remembered in `flipped.txt` beside the clips folder, one clip name a
line, so the next session and the headset show that clip the same way.
`GenauControls.clip_flip` is built by default; no shell wires anything.

## 2026-09-21 — the clip's row is a block a panel hosts

`hud_row` draws the scrubber, the volume control and the playhead visualizer into a
panel at its own width — the same track, chip and pill this package already
paints — and `row_part` / `scrub_to` / `volume_to` say what a press on it is on
and what it asks for. Both panels host it: `satellite_hud_paint.render` takes
`clip_row=` (with a `heatmap` for a host that has a funscript) and reports
`HudTargets.row`; `ConsolePainter.bgra` / `.rgba` take the same and report
`row_rect`. A panel narrower than the row is widened for it, the way it is
widened for its own rows, rather than letting the volume control sit over the track.

Both take it from the PLAYER rather than from the published model, the way the
file name is taken: what is decoding is the player's own, not what the source
published.

What it is for: every player here laid that row along the last rows of its own
video, which on a screen that already carries a HUD is a second panel — and on a
wrapped video it is smeared round the nadir, which is why the headset already
draws it on the Main Funestra's HUD. Nothing a panel already draws moves: 864 made-up panels
are byte for byte identical with `clip_row` unset.

## 2026-09-21 — a source may hang a block of its own at the panel's foot

`HudModel.foot` is anything with `size()` and `paint(image, x, y, width,
pointer)`: the satellite panel measures it, widens to hold it, sets it off from
its own blocks with the break the device block already takes, and paints it
under everything it draws itself, taking back the `(rect, Button)` targets its
controls occupy so a press posts that button's verb and a hover names it. It is
never published — like the device half, it is the drawing host's own, and a
panel parsed out of a file has none.

What it is for: a host that is more than a player has things to report that no
satellite does, and the only place for them was a second panel over the same
video. Origenerator's shows floated their generation queue that way.

Nothing a player draws moves: 864 made-up panels — both orientations, three clip
shapes, with and without a nav map, a device line, a visualizer, a file name, a rate
and a hover — come out byte for byte identical from v0.1.296 and from this
version with `foot` unset, targets included.

## 2026-09-20 — a source names the camera words its rows carry

The words the library writes in front of an act to say how a clip was shot
were two literals in `satellite_hud` (`_ACT_MODIFIERS`, `_ACTION_ACRONYMS`),
which is this package knowing one app's library. They are library vocabulary,
the same as the acts they prefix, so they arrive the way everything else the
panel draws arrives: in the model its source publishes. `HudModel` carries
`camera_words`, written as the library writes them; `hud_text` and `parse_hud`
carry the key, and a panel from a publisher that never wrote it reads as naming
none. Fun Time fills it from its content overlay. A hosted Origenerator names
none, because its rows are folders the user named rather than the library's
acts, so a row's first word is never set apart there.

The functions that read a row's label take the words from their caller:
`label_is_filtered(label, filter_query, camera_words)` is the one the siblings
reach, and `act_is_filtered`, `split_acts`, `action_label_blocks`,
`friendly_action_label` and `satellite_hud_paint.gutter_width_for` inside the
package. None has a default, so a painter that forgets to pass them fails
rather than quietly lighting a camera word with its act. The gutter is
measured with a camera word written as it will be drawn, since an initialism
is wider in capitals than in title case.

Nothing a player draws changes: 112 made-up panels, both orientations, every
pairing of eight row labels with seven filters, come out byte for byte the
same from v0.1.288 with its literals and from this version handed the same
two words.

## 2026-09-19 — every source declares its own buttons, so the stock ones go

Fun Time's players and Origenerator's shows and console now declare every
button they draw, so the fixed rows a panel declaring none was drawn from are
gone: `satellite_hud.standard_rows` with its tables (`CONTROL_GROUPS`,
`MODE_BUTTONS`, `MODE_TOOLTIPS`, `CONTROL_TOOLTIPS`, the faces), and
`console.console_rows` with `osr2_row`, `CONSOLE_VERBS`, the icon it typed
and the marks it named. So are the panel fields only those rows read, which no
source writes: `HudModel`'s `favorites_filter`, `enhanced_filter`, `latest` and
`satellites_mode`; `ConsoleModel`'s `broker`, `loop_state`, `scripted_filter`,
`cruise`, `learned`, `shape`, `plays_vr`, `plays_flat` and both filters;
`ModeHud`'s `has_compilation`, `has_other_versions` and `jump_to`; and
`ConsoleHud.modes_row`. A reader passes those keys over when a publisher on an
older release still writes them, so a mixed-version room still reads its
panels.

What the stock rows said now lives beside what answers it — Fun Time's
`fun_time.console_buttons` and `fun_time.satellite_buttons`, Origenerator's
`origenerator.gui.console_buttons` and `origenerator.gui.show_buttons` — and
the tests of what each button offers, lights and says moved with them when
those sources started declaring; about a hundred here that held the stock rows
go with the rows. What the painters do with a declared button is tested here as
before, from a made-up band (`tests/satellite_rows.py`, `tests/console_rows.py`)
in place of the stock one. `console.shape_label` is declared, Origenerator's
console naming its waveform with it. The satellite's speed row, the one pair a
player still draws for itself, builds its own buttons (`satellite_hud.speed_row`)
rather than reading the deleted tooltip table. And the OSR2 line no longer
holds a group gap open before its label when no source put a control on it.

## 2026-09-16 — a named output is the device, not a driver sharing its name

New module `audio_outputs` (`Output`, `pick_output`, declared once Fun Time's
audio companion imported them): a session names the output it wants by a
fragment of its name, and a headset maker's own software installs
outputs carrying that name too — a wireless streaming driver Windows enumerates
under `ROOT`, with no device of its own. Which one the fragment lands on was the
order Windows happened to list them in, so the sound could go to the driver
nobody is listening to. `pick_output` prefers the output a real device answers,
reading which is which from Windows' own endpoint registry, and still takes the
streaming one when it is the only one named. `mpv_player.set_audio_device_matching`
routes through it; Fun Time's audio companion is the second caller.

## 2026-09-16 — the names the siblings reach are declared

Fun Time now imports the buttons contract, so each module a sibling reaches
through declares its API in `__all__`: `hud_button` (`Button`, `BUTTON`,
`FIT_THE_WORD`), `hud_icons` (the shared-mark and app-mark names), `hud_panel`
(`SYMBOL_FONT`, `load_font`), and `console`'s layout names (`GAP`, `GROUP_GAP`,
`ROW_LABEL_W`, `VALUE_W`, `place_rows`, `hit_test`, `parse_console`). The OSR2
control states a Main Funestra's HUD consumer reaches, `robot_hand`'s two hold centers and
`drive_readout.publish_drive` are declared for the same reason; `console` drops
`CONSOLE_VERBS` from its list, which no consumer imports. The fixed fallback
rows stay until Origenerator declares its own buttons. Nothing here does
anything differently.

## 2026-09-13 — an image is an item a player shows

A playlist item can be a still image, and every player shows one with what
libmpv already does for an image: `image-display-duration` holds the frame, and
then the file ends as a finished video ends, so no player's advance, lock or
pause had to learn anything. `mpv_player` gained `set_pace` (0 holds; a player
opens at 4 seconds) and `showing_image` (then under its old name), observed off
`current-tracks/video/image`; `player_verbs` gained `SET_PACE` and
`pace_seconds`, the one reader of its value; `PlayerStatus` leads with a seventh
line, the one that says whether an image is up. `PlaylistItem` gained no column: mpv says whether an item is a
image once it opens the file, the still a HUD map draws is the cell's
`thumb`, and an id is nothing a player needs until a source answers presses
about one.

## 2026-09-13 — the buttons a source declares

A satellite's HUD drew a fixed band (`CONTROL_GROUPS`, `MODE_BUTTONS`,
`CONTROL_TOOLTIPS`) and the Main Funestra's HUD fixed rows (`console_rows`), each lit
off the panel's switches. A source now declares its buttons — rows of
`hud_button.Button` on `HudModel.rows` and `ConsoleModel.rows` (with the
OSR2 line's controls on `osr2_controls`), published by `hud_text` and
`console_text` — and the players draw from them and nothing else, posting
each one's verb verbatim. The two numbers on the Main Funestra's HUD only the drawing host
knows, the video's rate and a clip's pace, are read-outs that name their
number (`host_value`) for the painter to fill; that fixed the clip-seconds
read-out in Genau's window and the headset, which read the pace off the
published panel and so always said "0s". Both painters draw a button through
one `hud_panel.draw_button`; the minimize bar is the satellite's nine pixels
on the Main Funestra's HUD too, and hovering a Main Funestra's HUD button no longer recolors its edge.

The fixed rows stay for now, as `satellite_hud.standard_rows` and
`console.console_rows`, drawing a panel that declares none — Fun Time's move
onto declaring its own is the next landing, and they go with it.

## 2026-09-13 — the player contract, written where it is read

What a content source hands a player and what it gets back was spread across
two repos: Fun Time wrote the playlist line, the Main Funestra's HUD's JSON and each
player's verbs by hand, and this package read them. Each format is now one
pair in one module — `playlist` (`PlaylistItem`, `write_playlist`,
`item_line` / `item_from_line`), `player_verbs`, `status` (`PlayerStatus`,
`status_fields` / `parse_status`), `satellite_hud.hud_text`,
`console.console_text` / `parse_console` — and `control_registry.look_up`
folds the keyword alone, so every player can dispatch through it. README's
"The player contract" says what each carries and what is left for the steps
that first draw an image or a source-declared button.

The names went into `__all__` once Fun Time's move onto them landed, the same
day: the consumer gate calls a name published for nobody until a sibling
imports it. The playlist item is a `NamedTuple` so that a checkout between the
two landings still unpacked it as the `(video, funscript)` pair it was.
`control_registry.act` left `__all__` with the main player's private lookup,
its one consumer; `playlist.item_line` is reached only through `write_playlist`
and `player_verbs.play_file`, so it is package-internal.

## 2026-09-04 — Genau's engine moves in, for the headset

Everything Genau does that is not its pygame window now lives here, so Fun
Time's VR player can run the same clip player in-process for its genau mode
and GenauVR, a second copy of most of it, can go. Twenty-one modules and their
tests came over from `../genau`; nothing already here changed but `robot_hand`,
which took the hand's control limits. The names moved with the responsibility:

| was, in `genau/` | is, here |
| --- | --- |
| `engine` (`PlaybackEngine`, `update_engine`), `refresh_logic.Beat` | `robot_hand_beat` (`BeatEngine`, `advance_beat`, `Beat`) |
| `tcode` (`RateLimitedTCodeSender`), `device_handoff` | `robot_hand_driver` (`RobotHandTCodeDriver`, `DeviceHandoff`) |
| `limits` | `robot_hand` (`ControlLimits`, `control_limits`) |
| `state` (`SharedState`), `refresh_logic.read_shared_state_snapshot` | `broker_feed` (`BrokerFeed`, `BrokerSnapshot`, `snapshot`) |
| `controls`, `runtime_commands` | `genau_controls` (registry, `VERBS`, `KEYS`, `apply_runtime_command`) |
| `refresh_controller` | `genau_refresh` |
| `drive_readout` (`DriveReadout`) | `genau_readout` (`GenauReadout`) |
| `status_writer` | `genau_status` (with the status file's name) |
| `notifier` | `genau_notifier` |
| `video`, `trash` | `clip_folder` (the scan, and the trash folder beside the folder) and `clip_decode` (ffmpeg, and the frame cache) |
| `frame_cache` | `clip_decode`, reading WebP through Pillow rather than cv2 |
| `clip_runtime`, `cache_utils` | `clip_cache` |
| `refresh_logic.display_index_for_phase` | `clip_renderer` |
| `first_clip` | `clip_preload` |
| `control_registry`, `flags`, `tick_failures` | `control_registry`, `flag`, `tick_failures` |
| `clip_advance`, `clip_sequence`, `clip_selection`, `clip_loader`, `clip_renderer` | the same names |

The two class renames say what the things are beside what was already here:
the engine is the beat the hand moves to, not playback, and its sender is the
Robot Hand's T-Code driver, the mirror of the funscript's.

**Two dependencies moved with it.** cv2 did not come: `.rhcache` frames are
WebP and Pillow reads them, so the one reader that needed OpenCV is gone from
the family's shared code. `app_support` now is imported at run time, for the
first time here — `clip_decode` launches ffmpeg through its hidden-subprocess
kwargs — where before only the test plugin reached it; every consumer's venv
already has it, and the merge gate already installs it.

**The consumer gate carries 61 waiting names.** Nothing imports the engine from
here until genau's window switches to it and Fun Time's VR player takes it up;
both are the next landings on this branch line, and each takes its lines out
of `tests/no_consumer_imports.txt` as it does.

**The comment ratio falls because the denominator grew: 0.7704 → 0.6416** over
`player_core/` and `tools/`, SLOC 3,310 → 4,897, files 29 → 50. The engine
arrives at the density genau kept it at, and nothing measured before this
changed.

## 2026-08-31 — the sanitize toolchain leaves `tools/` (item 44 stage 2)

`tools/sanitize_guard.py` and `tools/__init__.py` are gone; the guard is
`app_support.sanitize`, installed with the package, and `tools/githooks/` holds
the two shims that run it. `tests/test_sanitize_guard.py` is gone too -- its
fifty-nine unit cases live in app_support now, and the one case whose subject is
this checkout arrives from `app_support.sanitize.pytest_plugin`, named once in
`pyproject.toml`. The merge gate installs app_support for that line; nothing
under `player_core/` imports it.

**The comment ratio moves because its denominator did: 0.7447 → 0.7532** over
`player_core/` and `tools/`, SLOC 3,415 → 3,270, files 31 → 29. Not a comment
was added or removed here; the two files that left were the least-commented in
the measured set. The 0.7692/3,661 in this file's header is the audit's baseline
and predates both this and the harvester's removal.

**One behaviour change, in the hooks.** The `[ -n "$python" ] || exit 0` escape
is gone. While the guard was a file in this repo it ran off any interpreter, so
"cannot run" meant "no python at all"; as an installed package it means "not
installed in the interpreter this hook found", which is a checkout that has
silently stopped being guarded. Measured through a real `git commit`: with no
python on PATH the old hooks committed a blocked term (exit 0), these refuse it.
The four cases that matter -- a staged term, a term in the message, a clean
commit, a checkout with no blocklist -- behave exactly as before.

## 2026-08-25 — the painters pinned, the unadopted helpers deleted

**Pins.** All seven mutation survivors the audit recorded against this suite are
now killed: the two tooltip-bounds tests, the satellite's reset button, the drive
visualizer's numbers, the funscript park glide and lead-in boundary, cruise
control's stalled-clock cap, and `adjust_center`'s low edge with `HudClicks`'
double-click window. Each was confirmed by re-running the audit's own mutation in
a throwaway worktree, first against the old test (green, as recorded) and then
against the new one (red).

The audit's suggested fix for the OSR2 visualizer — asserting `TEXT_PRIMARY` is
absent from the section's set of colours — does not work and was not used: the
values are 8px text, so no pixel of a digit lands on the ink exactly and the
section's brightest pixel with the numbers forced white is 235. The test reads
the number's own pixels instead.

**Deletions.**

| what went | source lines | comment ratio |
|---|---:|---|
| `Funscript.trace` / `trace_window` / `_grid` / `planned_trace` | −60 | 0.7692 → 0.7663 |
| `Funscript._window` and its now-constant `tail`, left over by the above | −7 | 0.7663 → 0.7656 |
| `console.shares_the_device`, with three imports ruff F401 flagged | −13 | 0.7656 → 0.7648 |
| `timeline.rgba_to_bgra`, a third copy of a swizzle with no reference at all | −4 | 0.7648 → 0.7654 |
| `drive_readout._LESS`/`_MORE`, five unread re-exports, a stale `noqa`, a seven-line blank gap | −16 | 0.7654 → 0.7659 |
| Four keyword parameters no caller varies: `HudPanel(alpha=)`, `draw_icon(fill=)`, `_value(left=, right=)` with `label_pair_x(right=)`, `drive_layout.controls(prefix=)` | −9 | 0.7659 → 0.7668 |
| `drive_layout.hit` and two of the three `Rect` declarations, **adopted** into a new `geometry` module that four inline point-in-rect tests now call | −2 | 0.7668 → 0.7678 |
| `console_hud.DOT` and both hand-drawn active dots, **adopted** into `hud_panel.draw_active_dot` | −8 | 0.7678 → 0.7658 |
| `hud_panel.BG_BUTTON_ACTIVE` — **kept**, and the whole mirrored palette pinned against `shared_ui.colors` instead | 0 | 0.7658 → 0.7658 |
| Three spellings of the T-Code position range, **adopted** into `tcode.POSITION_MAX` and `tcode.to_tcode_position` | +8 | 0.7658 → 0.7646 |
| Both hand-written BOM strips in `file_channel`, **adopted** into `_read_command_text` | +2 | 0.7646 → 0.7656 |
| An unreachable fallback return, an empty `pass` branch and two function-local `numpy` imports | −6 | 0.7656 → 0.7669 |

Net: 3,661 → 3,616 SLOC, 0.7692 → 0.7669. Two helpers the audit called
unadopted were adopted rather than deleted, which is why the line count moves
less than the deletion list suggests.

`tools/` was untouched throughout the item itself: `sanitize_guard.py` and
`githooks/install.py` are maintained byte-identical across eleven checkouts, so
their stale `noqa` and their comment ratios (0.55 / 0.31) belong to the
cross-repo consolidation rather than to this repo on its own. The third file
there, `harvest_blocklist.py`, was deleted afterwards on the owner's
instruction — see below.

**Comments.** Worked file by file against the retained-comments list in
`audit/findings/player_core.md`, which is the floor: every range it marks *keep*
is still there, whole. Nothing was stripped off opaque code — each cut either
corrected a statement that was false, deleted a second copy of a rule stated
elsewhere, replaced a section-heading comment with a function of that name, or
kept the invariant a war story was protecting and dropped the story.

| what changed | comment ratio |
|---|---|
| Stale docs: `mpv_player` "not unit-tested", "three applications", the README's six-of-27 module list | 0.7669 → 0.7658 |
| Six comments describing things that are not there (see the commit for each) | 0.7658 → 0.7630 |
| The symbol face named once in `hud_panel` instead of three times, and the icon notes that named the wrong icon | 0.7630 → 0.7590 |
| `funscript`'s three bounds explained by the incident that set them | 0.7590 → 0.7579 |
| `HudRenderer.render`'s section headings became `_draw_status_band` and `_draw_mode_row` | 0.7579 → 0.7528 |
| `ConsolePainter._paint`'s top block became `_draw_top_block` (CC 18 → 15) | 0.7528 → 0.7525 |
| The Main Funestra's HUD's eight histories cut to the rules they guarded | 0.7525 → 0.7439 |
| The OSR2 visualizer's five attempts, and `drive_layout`'s and `tcode`'s | 0.7439 → 0.7403 |
| The satellite explaining itself by the dashboard it replaced, thirteen times | 0.7403 → 0.7364 |
| Seventeen more across nine files with one war story each | 0.7364 → 0.7267 |

**Where it ended: 0.7692 → 0.7267 over 3,626 SLOC.** The audit counted 21 "used
to" lines across seven modules; four remain, and three of those are on the
retained list or state a live fact about Qt rather than about this code.

Every rendered panel is byte-identical to `bb4c790`, the commit the audit
measured: 22 of them — three console modes with and without hover, both
satellite sides across the mode row and the subtitle, and both empty shells.
Every comment-only commit was checked by parsing the file before and after and
comparing the syntax trees with docstrings stripped, so no expression, constant
or branch moved in any of them.

**The floor held, with four deliberate exceptions.** Of the 278 retained ranges,
269 are word-for-word what they were. Four were reworded because a *different*
finding in the same bundle required it, and each keeps its mechanism:

- `drive_layout.py:11-15` — "kept apart from the painters" is singular now, and
  "both toolkits' panels" is gone, because `dead/011` established there is one
  painter. The reason the layout is kept apart — a wrong hit target still looks
  right — is untouched.
- `drive_layout.py:182-189` — the `prefix` paragraph went with the parameter
  (`dead/008`); the rest of the docstring stands.
- `direct_control.py:33` — the "A T-Code motion position" note moved to
  `tcode.py` with `POSITION_MAX` itself (`design/010`).
- `wave_stack.py:142-147` — the reference to `player_core`'s own
  `_recompute_center` from inside `player_core` went (`dead/013`); what it
  described, the centre giving way as the amplitude opens past it, stays.

The other five the checker flags are boundary artifacts: a range that begins
mid-sentence in a narrative the audit separately asked to delete, or one whose
note already said *first sentence* or *minus the genau reference*.

### The blocklist harvester, removed

`tools/harvest_blocklist.py` and `tests/test_harvest_blocklist.py` are gone, on
the owner's instruction and outside the scope of item 13.

The blocklist is a curated list of domain terms, written by hand to keep the
nature of this suite out of a public repo. The harvester learned terms off the
media library instead and merged them in, which is how the machine-generated
list now sitting in these checkouts came to exist — and that list is why
publication is frozen. A tool that rewrites a hand-curated secret is not a tool
whose first-run crash wants fixing.

That crash was `player_core/all/dead/025`, filed in the audit's bugs register
and recorded here as found-and-not-fixed while the item ran. It is moot: the
file is gone. The finding should be closed as withdrawn rather than carried into
the cross-repo consolidation, and item 44's plan to publish `tools/` from
`app_support` should drop `app_support/app_support/sanitize/harvest.py` with it.

`tools/sanitize_guard.py` is untouched and unweakened. It never referenced the
harvester: it reads the blocklist and refuses a staged term, which is the half
that does the protecting.

### Still open from this item

The ratio is reported here, not gated, and `player_core` still has no dead-code
scan, by design. What this arc did not take from the bundle: the test-suite
findings beyond the seven mutation survivors — the private names asserted on
across seven files, the near-duplicate tests, the missing `tests/conftest.py`,
and the two guard tests coupled to the real checkout. Those are the suite's
shape rather than its trustworthiness; the seven probes that could not fail
now do.
