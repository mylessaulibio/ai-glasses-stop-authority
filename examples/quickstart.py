from ai_glasses_stop_authority import GlassesStopController

glasses = GlassesStopController("glasses-assistant", stop_owner="Jordan Lee",
                                allow=["show_cue", "capture_photo"])
glasses.grant_consent("camera", by="Jordan Lee", purpose="meeting notes")

print("capture before pause:", glasses.check_capture("camera").allowed)
glasses.pause_capture(by="wearer", reason="temple button")
print("capture after pause: ", glasses.check_capture("camera").allowed)
print("cue card after pause:", glasses.guard_action("show_cue").allowed)
glasses.hard_stop(by="anyone", reason="stop drill")
print("cue card after stop: ", glasses.guard_action("show_cue").allowed)
