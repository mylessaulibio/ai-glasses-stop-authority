"""Notional company policy: capture starts paused for meetings.

A notional company wants glasses in meeting rooms to start with capture
paused. The meeting owner, named as the stop owner, resumes capture only
after consent is on record. Anyone can pull the hard stop.
"""
import tempfile

from ai_glasses_stop_authority import GlassesStopController

with tempfile.TemporaryDirectory() as folder:
    glasses = GlassesStopController("meeting-glasses", stop_owner="Meeting Owner",
                                    allow=["show_cue", "capture_photo"], state_dir=folder)
    glasses.pause_capture(by="enterprise policy", reason="meetings start with capture paused")
    glasses.grant_consent("microphone", by="Meeting Owner", purpose="notional meeting notes", minutes=60)

    print("state:", glasses.state.value)
    print("microphone capture:", glasses.check_capture("microphone").code)
    print("cue card:", glasses.guard_action("show_cue").code)

    glasses.resume_capture(by="Meeting Owner", reason="consent confirmed")
    print("after owner resumes, microphone capture:", glasses.check_capture("microphone").code)

    glasses.hard_stop(by="anyone in the room", reason="stop requested")
    print("after hard stop, cue card:", glasses.guard_action("show_cue").code)
    print("audit log:", glasses.audit.verify()[2])
