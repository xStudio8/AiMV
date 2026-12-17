import unreal
out = []
out.append(str([n for n in dir(unreal) if "EventTrack" in n or "EventSection" in n or "EventEntry" in n]))
seq = unreal.LevelSequence()
track = seq.add_track(unreal.MovieSceneEventTrack)
sec = track.add_section()
out.append(type(sec).__name__)
out.append(str([m for m in dir(sec) if "event" in m.lower() or "key" in m.lower()]))
methods = [m for m in dir(sec) if not m.startswith("_")]
out.append(str(methods[:40]))
open("D:/Project/VirtualStudio/Saved/Logs/event_api_probe.txt", "w").write("\n".join(out))
