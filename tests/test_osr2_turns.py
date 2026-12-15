from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

from funestra.file_channel import append_command as real_append
from funestra.funscript import PARK_TOUCH_WAIT_CAP_MS
from funestra.genau_controls import PLAY_WITHOUT_THE_OSR2
from funestra.main_hud import OSR2_DRIVING, OSR2_PARKED, OSR2_RETRACTED
from funestra.osr2_turns import TCODE_OFF, TCODE_ON, DeviceArbiter, ScriptedStatus, scripted_fields

MAIN = "main"
SIDE = "side"
OTHER_SIDE = "other side"
HOLDERS = (MAIN, SIDE, OTHER_SIDE)

KINO = True
GENAU = False


class HandDrivenClock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


class Room:
    def __init__(self, folder: Path, clock=None, device_on=lambda: True) -> None:
        folder.mkdir(parents=True, exist_ok=True)
        self.cmd_files = {holder: folder / f"{holder}_cmd.txt" for holder in HOLDERS}
        self.genau_cmd_file = folder / "genau_cmd.txt"
        self.main_funestra_cmd_file = self.cmd_files[MAIN]
        self._published: dict[str, ScriptedStatus] = {}
        self.arbiter = DeviceArbiter(
            holders=self.cmd_files, main=MAIN, scripted_status=self._status_of,
            genau_cmd_file=self.genau_cmd_file, device_on=device_on,
            clock=clock or HandDrivenClock())

    def _status_of(self, holder: str) -> ScriptedStatus:
        return self._published.get(holder, ScriptedStatus())

    def publish(self, holder: str = MAIN, *, has_funscript=True, resting=False,
                position_ms=10, touch_ms=None) -> None:
        self._published[holder] = ScriptedStatus(
            video="C:\\video one.mp4", position_ms=position_ms,
            **scripted_fields({
                "has_funscript": "1" if has_funscript else "0",
                "funscript_driving": "1" if has_funscript and not resting else "0",
                "handoff_touch_ms": "" if touch_ms is None else str(touch_ms),
            }))

    def sync(self, kino_shows: bool, **how) -> None:
        self.arbiter.sync(kino_shows=kino_shows, **how)


def make_room(tmp_path: Path, clock=None, device_on=lambda: True) -> Room:
    return Room(tmp_path, clock=clock, device_on=device_on)


def told(path: Path) -> list[str]:
    return path.read_text(encoding="utf-8").splitlines() if path.exists() else []


def side(room: Room, holder: str) -> list[str]:
    return told(room.cmd_files[holder])


def genau(room: Room) -> list[str]:
    return told(room.genau_cmd_file)


def main_funestra(room: Room) -> list[str]:
    return told(room.main_funestra_cmd_file)


def the_hand_is_playing(room: Room) -> bool:
    return [verb for verb in genau(room) if verb in ("PAUSE", "RESUME")][-1] == "RESUME"


PLAYS_WITHOUT_THE_OSR2 = f"{PLAY_WITHOUT_THE_OSR2} 1"
PLAYS_WITH_THE_OSR2 = f"{PLAY_WITHOUT_THE_OSR2} 0"


def genau_plays_without_the_osr2(room: Room) -> bool:
    said = [verb for verb in genau(room) if verb in (PLAYS_WITHOUT_THE_OSR2, PLAYS_WITH_THE_OSR2)]
    return bool(said) and said[-1] == PLAYS_WITHOUT_THE_OSR2


AN_HOUR_S = 3600

HAND_DRIVES = [TCODE_ON, "RESUME"]
HAND_YIELDS = ["PAUSE", TCODE_ON]
PARKED = [TCODE_OFF, "RESUME", "PARK"]
OMNIPAUSED = ["PAUSE", TCODE_ON, "PARK"]


class TestWhatAStatusSaysOfItsFunscript:
    def test_a_status_with_no_funscript_fields_has_no_funscript_and_no_touch(self):
        assert scripted_fields({}) == {
            "has_funscript": False, "funscript_driving": False, "handoff_touch_ms": None}

    def test_a_funscript_drives_only_while_the_funestra_says_it_does(self):
        driving = ScriptedStatus(**scripted_fields({"has_funscript": "1", "funscript_driving": "1"}))
        resting = ScriptedStatus(**scripted_fields({"has_funscript": "1", "funscript_driving": "0"}))

        assert driving.funscript_driving
        assert not resting.funscript_driving

    def test_a_touch_that_is_no_number_is_no_touch(self):
        assert scripted_fields({"handoff_touch_ms": "soon"})["handoff_touch_ms"] is None
        assert scripted_fields({"handoff_touch_ms": " 1600 "})["handoff_touch_ms"] == 1600


class TestNobodyDriving:
    def test_a_hold_gates_the_funscript_and_switches_genaus_output_off(self, tmp_path):
        for kino_shows in (KINO, GENAU):
            room = make_room(tmp_path / f"park-{kino_shows}")
            room.publish()

            room.sync(kino_shows, paused=False, control=OSR2_PARKED)

            assert main_funestra(room) == [TCODE_OFF], kino_shows
            assert genau(room) == PARKED, kino_shows

    def test_each_hold_tells_genau_which_end_it_holds_the_device_at(self, tmp_path):
        room = make_room(tmp_path)
        room.publish()

        room.sync(KINO, paused=False, control=OSR2_RETRACTED)

        assert genau(room) == [TCODE_OFF, "RESUME", "RETRACT"]

    def test_a_hold_under_omnipause_leaves_genau_paused(self, tmp_path):
        room = make_room(tmp_path)
        room.publish()

        room.sync(GENAU, paused=True, control=OSR2_RETRACTED)

        assert genau(room) == [TCODE_OFF, "PAUSE", "RETRACT"]

    def test_the_room_coming_back_under_a_hold_plays_the_hand_on_unheard_at_once(self, tmp_path):
        room = make_room(tmp_path)
        room.publish()
        room.sync(KINO, paused=True, control=OSR2_RETRACTED)

        room.sync(KINO, paused=False, control=OSR2_RETRACTED)

        assert genau(room) == [TCODE_OFF, "PAUSE", "RETRACT", TCODE_OFF, "RESUME", "RETRACT"]

    def test_a_switched_off_device_stills_the_hand_and_lets_genau_play_without_it_whatever_the_control(
            self, tmp_path):
        for control in (OSR2_DRIVING, OSR2_PARKED, OSR2_RETRACTED):
            room = make_room(tmp_path / control, device_on=lambda: False)
            room.publish()

            room.sync(GENAU, paused=False, control=control)

            assert not the_hand_is_playing(room), control
            assert not {"PARK", "RETRACT"} & set(genau(room)), control
            assert genau_plays_without_the_osr2(room), control

    def test_a_device_switched_on_again_plays_genaus_flick_on(self, tmp_path):
        device = {"on": False}
        room = make_room(tmp_path, device_on=lambda: device["on"])
        room.publish()
        room.sync(GENAU, paused=False)

        device["on"] = True
        room.sync(GENAU, paused=False)

        assert the_hand_is_playing(room)
        assert not genau_plays_without_the_osr2(room)

    def test_a_device_switched_on_under_a_hold_takes_genaus_flick_there_at_once(self, tmp_path):
        device = {"on": False}
        room = make_room(tmp_path, device_on=lambda: device["on"])
        room.publish()
        room.sync(GENAU, paused=False, control=OSR2_PARKED)

        device["on"] = True
        room.sync(GENAU, paused=False, control=OSR2_PARKED)

        assert genau(room) == [TCODE_OFF, "PAUSE", PLAYS_WITHOUT_THE_OSR2,
                               TCODE_OFF, PLAYS_WITH_THE_OSR2, "RESUME", "PARK"]

    def test_a_hold_is_stated_once_however_long_it_lasts(self, tmp_path):
        clock = HandDrivenClock()
        room = make_room(tmp_path, clock=clock)
        room.publish()

        room.sync(KINO, paused=False, control=OSR2_PARKED)
        clock.advance(AN_HOUR_S)
        room.sync(KINO, paused=False, control=OSR2_PARKED)

        assert genau(room) == PARKED

    def test_control_coming_back_in_genau_mode_gives_the_hand_the_device_heard_again(
            self, tmp_path):
        room = make_room(tmp_path)
        room.publish()
        room.sync(KINO, paused=False, control=OSR2_PARKED)

        room.sync(GENAU, paused=False, control=OSR2_DRIVING)
        room.sync(GENAU, paused=False, control=OSR2_DRIVING)

        assert genau(room) == [*PARKED, *HAND_DRIVES]

    def test_control_coming_back_hands_the_device_to_whoever_should_have_it(self, tmp_path):
        room = make_room(tmp_path)
        room.publish()
        room.sync(KINO, paused=False, control=OSR2_DRIVING)
        room.sync(KINO, paused=False, control=OSR2_PARKED)

        room.sync(KINO, paused=False, control=OSR2_DRIVING)

        assert genau(room)[-2:] == HAND_YIELDS
        assert main_funestra(room)[-1] == TCODE_ON

    def test_omnipause_takes_the_device_from_the_script_driving_it(self, tmp_path):
        room = make_room(tmp_path)
        room.publish()
        room.sync(KINO, paused=False)

        room.sync(KINO, paused=True)

        assert main_funestra(room) == [TCODE_ON, TCODE_OFF]
        assert genau(room) == [*HAND_YIELDS, *OMNIPAUSED]

    def test_omnipause_with_the_device_switched_off_leaves_genaus_flick_where_it_is(
            self, tmp_path):
        room = make_room(tmp_path, device_on=lambda: False)
        room.publish()

        room.sync(GENAU, paused=True)

        assert genau(room) == ["PAUSE", TCODE_ON]

    def test_omnipause_stops_genau_playing_without_a_switched_off_device(self, tmp_path):
        room = make_room(tmp_path, device_on=lambda: False)
        room.publish()
        room.sync(GENAU, paused=False)

        room.sync(GENAU, paused=True)

        assert not genau_plays_without_the_osr2(room)

    def test_leaving_omnipause_in_genau_mode_gives_the_hand_the_device_back(self, tmp_path):
        room = make_room(tmp_path)
        room.sync(GENAU, paused=True)

        room.sync(GENAU, paused=False)

        assert genau(room)[-2:] == HAND_DRIVES

    def test_leaving_omnipause_under_a_side_funestras_script_leaves_the_hand_paused(
            self, tmp_path):
        room = make_room(tmp_path)
        room.publish(SIDE)
        room.sync(GENAU, paused=True, holder=SIDE)

        room.sync(GENAU, paused=False, holder=SIDE)

        assert genau(room)[-2:] == HAND_YIELDS
        assert side(room, SIDE) == [TCODE_ON]


class TestKinoModeFunscriptHandoff:
    def test_the_flip_waits_for_the_touch_the_trace_chose(self, tmp_path):
        room = make_room(tmp_path)
        room.publish(resting=True, position_ms=14_000)
        room.sync(KINO, paused=False)
        room.publish(resting=False, position_ms=15_100, touch_ms=16_400)

        room.sync(KINO, paused=False)

        assert genau(room) == HAND_DRIVES

    def test_the_held_flip_lands_when_the_playhead_reaches_the_touch(self, tmp_path):
        room = make_room(tmp_path)
        room.publish(resting=True, position_ms=14_000)
        room.sync(KINO, paused=False)
        room.publish(resting=False, position_ms=15_100, touch_ms=16_400)
        room.sync(KINO, paused=False)

        room.publish(resting=False, position_ms=16_450, touch_ms=16_400)
        room.sync(KINO, paused=False)

        assert genau(room)[-2:] == HAND_YIELDS

    def test_a_raised_floor_publishes_no_touch_and_flips_at_once(self, tmp_path):
        room = make_room(tmp_path)
        room.publish(resting=True, position_ms=14_000)
        room.sync(KINO, paused=False)
        room.publish(resting=False, position_ms=15_100)

        room.sync(KINO, paused=False)

        assert genau(room)[-2:] == HAND_YIELDS

    def test_a_stalled_playhead_cannot_hold_the_flip_forever(self, tmp_path):
        clock = HandDrivenClock()
        room = make_room(tmp_path, clock)
        room.publish(resting=True, position_ms=14_000)
        room.sync(KINO, paused=False)
        room.publish(resting=False, position_ms=15_100, touch_ms=16_400)
        room.sync(KINO, paused=False)

        clock.advance(PARK_TOUCH_WAIT_CAP_MS / 1000)
        room.sync(KINO, paused=False)

        assert genau(room)[-2:] == HAND_YIELDS

    def test_a_seek_into_the_script_s_turn_flips_at_once(self, tmp_path):
        room = make_room(tmp_path)
        room.publish(resting=True, position_ms=1_000)
        room.sync(KINO, paused=False)
        room.publish(resting=False, position_ms=41_000, touch_ms=42_000)

        room.sync(KINO, paused=False)

        assert genau(room)[-2:] == HAND_YIELDS

    def test_scripted_stretch_drives_from_the_funscript(self, tmp_path):
        room = make_room(tmp_path)
        room.publish(has_funscript=True, resting=False)

        room.sync(KINO, paused=False)

        assert genau(room) == HAND_YIELDS
        assert main_funestra(room) == [TCODE_ON]

    def test_funscript_gap_hands_the_stretch_to_the_robot_hand(self, tmp_path):
        room = make_room(tmp_path)
        room.publish(has_funscript=True, resting=True)

        room.sync(KINO, paused=False)

        assert genau(room) == HAND_DRIVES
        assert main_funestra(room) == [TCODE_OFF]

    def test_unscripted_video_drives_from_the_robot_hand(self, tmp_path):
        room = make_room(tmp_path)
        room.publish(has_funscript=False)

        room.sync(KINO, paused=False)

        assert genau(room) == HAND_DRIVES
        assert main_funestra(room) == [TCODE_OFF]

    def test_commands_written_only_on_change(self, tmp_path):
        clock = HandDrivenClock()
        room = make_room(tmp_path, clock)
        room.publish(has_funscript=True, resting=False)
        room.sync(KINO, paused=False)
        room.genau_cmd_file.unlink()
        room.main_funestra_cmd_file.unlink()

        clock.advance(AN_HOUR_S)
        room.sync(KINO, paused=False)

        assert not room.genau_cmd_file.exists()
        assert not room.main_funestra_cmd_file.exists()

    def test_a_verb_that_could_not_be_queued_is_stated_again_on_the_next_tick(self, tmp_path):
        room = make_room(tmp_path)
        room.publish(has_funscript=True, resting=False)

        def genau_channel_down(path, line, **kwargs):
            if path == room.genau_cmd_file:
                return False
            return real_append(path, line, **kwargs)

        with patch("funestra.osr2_turns.append_command", side_effect=genau_channel_down):
            room.sync(KINO, paused=False)

        room.sync(KINO, paused=False)

        assert genau(room) == HAND_YIELDS
        assert main_funestra(room) == [TCODE_ON]

    def test_a_script_is_never_switched_on_while_the_hand_has_not_been_told_to_stop(
            self, tmp_path):
        room = make_room(tmp_path)
        room.publish(has_funscript=True, resting=False)

        def genau_channel_down(path, line, **kwargs):
            if path == room.genau_cmd_file:
                return False
            return real_append(path, line, **kwargs)

        with patch("funestra.osr2_turns.append_command", side_effect=genau_channel_down):
            room.sync(KINO, paused=False)

        assert main_funestra(room) == []

    def test_entering_a_gap_flips_the_driver(self, tmp_path):
        room = make_room(tmp_path)
        room.publish(has_funscript=True, resting=False)
        room.sync(KINO, paused=False)

        room.publish(has_funscript=True, resting=True)
        room.sync(KINO, paused=False)

        assert genau(room)[-2:] == HAND_DRIVES
        assert main_funestra(room)[-1] == TCODE_OFF

    def test_in_genau_mode_the_hand_drives_and_the_main_funestras_script_is_off(self, tmp_path):
        room = make_room(tmp_path)
        room.publish(has_funscript=True, resting=False)

        room.sync(GENAU, paused=False)

        assert genau(room) == HAND_DRIVES
        assert main_funestra(room) == [TCODE_OFF]

    def test_switching_to_genau_mode_under_the_main_funestras_script_takes_it_off_the_osr2(
            self, tmp_path):
        room = make_room(tmp_path)
        room.publish(has_funscript=True, resting=False)
        room.sync(KINO, paused=False)

        room.sync(GENAU, paused=False)

        assert main_funestra(room)[-1] == TCODE_OFF
        assert genau(room)[-2:] == HAND_DRIVES

    def test_coming_back_to_kino_mode_hands_the_device_back_to_the_script(self, tmp_path):
        room = make_room(tmp_path)
        room.publish(has_funscript=True, resting=False)
        room.sync(KINO, paused=False)
        room.sync(GENAU, paused=False)
        room.genau_cmd_file.unlink()

        room.sync(KINO, paused=False)

        assert genau(room) == HAND_YIELDS


class TestASideFunestraThatHasTheOsr2:
    def test_drives_it_from_its_own_videos_funscript(self, tmp_path):
        room = make_room(tmp_path)
        room.publish(has_funscript=True, resting=False)
        room.publish(SIDE)

        room.sync(KINO, paused=False, holder=SIDE)

        assert side(room, SIDE) == [TCODE_ON]
        assert genau(room) == HAND_YIELDS
        assert main_funestra(room) == [TCODE_OFF]

    def test_leaves_the_stretches_its_video_does_not_script_to_the_robot_hand(self, tmp_path):
        room = make_room(tmp_path)
        room.publish(has_funscript=True, resting=False)
        room.publish(SIDE, resting=True)

        room.sync(KINO, paused=False, holder=SIDE)

        assert side(room, SIDE) == [TCODE_OFF]
        assert genau(room) == HAND_DRIVES
        assert main_funestra(room) == [TCODE_OFF]

    def test_drives_it_in_genau_mode_as_well(self, tmp_path):
        room = make_room(tmp_path)
        room.publish(OTHER_SIDE)

        room.sync(GENAU, paused=False, holder=OTHER_SIDE)

        assert side(room, OTHER_SIDE) == [TCODE_ON]
        assert genau(room) == HAND_YIELDS

    def test_a_side_funestra_that_never_had_it_is_told_nothing(self, tmp_path):
        room = make_room(tmp_path)
        room.publish(has_funscript=True, resting=False)
        room.publish(SIDE)

        room.sync(KINO, paused=False)
        room.sync(KINO, paused=False, holder=SIDE)

        assert side(room, OTHER_SIDE) == []

    def test_the_funestra_it_took_the_osr2_from_stops_sending(self, tmp_path):
        room = make_room(tmp_path)
        room.publish(SIDE)
        room.publish(OTHER_SIDE)
        room.sync(KINO, paused=False, holder=SIDE)

        room.sync(KINO, paused=False, holder=OTHER_SIDE)

        assert side(room, SIDE)[-1] == TCODE_OFF
        assert side(room, OTHER_SIDE)[-1] == TCODE_ON

    def test_the_main_funestra_taking_it_back_in_genau_mode_quiets_the_side_funestra(self, tmp_path):
        room = make_room(tmp_path)
        room.publish(SIDE)
        room.sync(GENAU, paused=False, holder=SIDE)

        room.sync(GENAU, paused=False, holder=MAIN)

        assert side(room, SIDE)[-1] == TCODE_OFF

    def test_the_main_funestra_taking_it_back_in_genau_mode_starts_the_robot_hand_again(
            self, tmp_path):
        room = make_room(tmp_path)
        room.publish(SIDE)
        room.sync(GENAU, paused=False, holder=SIDE)

        room.sync(GENAU, paused=False, holder=MAIN)

        assert genau(room)[-2:] == HAND_DRIVES

    def test_a_side_funestra_let_go_of_under_omnipause_is_off_the_osr2_once_the_room_comes_back(
            self, tmp_path):
        room = make_room(tmp_path)
        room.publish(SIDE)
        room.sync(GENAU, paused=False, holder=SIDE)
        room.sync(GENAU, paused=True, holder=SIDE)
        room.sync(GENAU, paused=True, holder=MAIN)

        room.sync(GENAU, paused=False, holder=MAIN)

        assert side(room, SIDE)[-1] == TCODE_OFF
        assert genau(room)[-2:] == HAND_DRIVES

    def test_a_side_funestra_let_go_of_while_the_room_is_paused_leaves_the_robot_hand_paused(
            self, tmp_path):
        room = make_room(tmp_path)
        room.publish(SIDE)
        room.sync(GENAU, paused=False, holder=SIDE)

        room.sync(GENAU, paused=True, holder=MAIN)

        assert not the_hand_is_playing(room)
        assert side(room, SIDE)[-1] == TCODE_OFF

    def test_a_hold_switches_off_every_funestra_that_has_had_it(self, tmp_path):
        room = make_room(tmp_path)
        room.publish(SIDE)
        room.sync(KINO, paused=False, holder=SIDE)

        room.sync(KINO, paused=False, control=OSR2_PARKED, holder=SIDE)

        assert side(room, SIDE) == [TCODE_ON, TCODE_OFF]
        assert side(room, OTHER_SIDE) == []
        assert main_funestra(room)[-1] == TCODE_OFF

    def test_the_flip_to_its_script_waits_for_the_touch_its_trace_chose(self, tmp_path):
        clock = HandDrivenClock()
        room = make_room(tmp_path, clock=clock)
        room.publish(SIDE, resting=True, position_ms=1_000)
        room.sync(KINO, paused=False, holder=SIDE)

        room.publish(SIDE, resting=False, position_ms=1_200, touch_ms=1_600)
        room.sync(KINO, paused=False, holder=SIDE)

        assert side(room, SIDE) == [TCODE_OFF]

    def test_the_holders_are_stopped_in_the_order_they_are_named(self, tmp_path):
        room = make_room(tmp_path)
        room.publish(SIDE)
        room.publish(OTHER_SIDE)
        room.sync(KINO, paused=False, holder=SIDE)
        room.sync(KINO, paused=False, holder=OTHER_SIDE)
        stopped: list[Path] = []

        def noting_each_stop(path, line, **kwargs):
            if line == TCODE_OFF:
                stopped.append(path)
            return real_append(path, line, **kwargs)

        with patch("funestra.osr2_turns.append_command", side_effect=noting_each_stop):
            room.sync(KINO, paused=False, control=OSR2_PARKED)

        assert stopped[:3] == [room.cmd_files[MAIN], room.cmd_files[SIDE], room.cmd_files[OTHER_SIDE]]


def test_a_funscript_drives_only_while_its_video_shows():
    driving = ScriptedStatus(funscript_driving=True)

    assert driving.drives(kino_shows=KINO) is True
    assert driving.drives(kino_shows=GENAU) is False
    assert ScriptedStatus().drives(kino_shows=KINO) is False
