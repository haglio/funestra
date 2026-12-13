"""Names the dead-code scan reports that are not dead: callers it cannot read.

The family's dead-code gate fails on an entry that no longer suppresses anything,
so an entry leaves with the code it names.
"""


# --- called by Python or a library, never by our code ---
_.redirect_request  # tools/harvest_eroscripts.py: urllib asks a redirect handler
_.ab_loop_a  # mpv_engine: python-mpv sets mpv's ab-loop-a property on assignment
_.ab_loop_b  # mpv_engine: python-mpv sets mpv's ab-loop-b property on assignment
_.vo  # mpv_engine: python-mpv sets mpv's vo option on assignment, which builds a new video output


# --- called by the other apps' tests, which this scan does not read ---
_.other_shows  # testing.BeatInProcess: Origenerator's tests play Genau telling what it shows
_.last_told  # testing.BeatInProcess: Origenerator's tests read the beat its OSR2 controls told
_.kino_nav_map  # Fun Time sends it until its next pin of this package; the field goes with this line
