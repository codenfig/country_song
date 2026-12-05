"""Add a music-driven singing performance to the rigged I See You edit."""
import argparse
from array import array
import math
from pathlib import Path
import subprocess
import sys
import tempfile

import bpy

def packed_song():
    editor = bpy.context.scene.sequence_editor
    tracks = editor.strips if hasattr(editor, "strips") else editor.sequences
    sound = next(s.sound for s in tracks if s.type=="SOUND" and not s.mute)
    if not sound.packed_file:
        raise RuntimeError("The project soundtrack must be packed in the .blend file.")
    return sound.packed_file.data

def signal(path,filters):
    command=["ffmpeg","-v","error","-i",str(path),"-af",filters,"-ar","9000","-ac","1","-f","f32le","-"]
    data=array("f")
    data.frombytes(subprocess.run(command,check=True,stdout=subprocess.PIPE).stdout)
    return data

def feature(values, samples, radius=1):
    peaks=[]
    for begin in range(0,len(values),samples):
        chunk=values[begin:begin+samples]
        peaks.append(math.sqrt(sum(v*v for v in chunk)/max(1,len(chunk))))
    return [sum(peaks[max(0,i-radius):i+radius+1])/len(peaks[max(0,i-radius):i+radius+1]) for i in range(len(peaks))]

def quantile(a, r):
    ranked=sorted(a)
    return ranked[min(len(ranked)-1,int(r*len(ranked)))]

def smoothstep(x):
    x=max(0,min(1,x))
    return x*x*(3-2*x)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project",required=True,type=Path)
    parser.add_argument("--output",type=Path)
    parser.add_argument("--draft-frames",type=Path)
    parser.add_argument("--draft-only",action="store_true",help="Continue an existing draft render")
    args=parser.parse_args(sys.argv[sys.argv.index("--")+1:])
    bpy.ops.wm.open_mainfile(filepath=str(args.project.resolve()))
    scene=bpy.context.scene
    if args.draft_only:
        if args.draft_frames is None:
            parser.error("--draft-only requires --draft-frames")
        render_draft(scene,args.draft_frames)
        return
    if args.output is None:
        parser.error("--output is required when creating the performance project")
    with tempfile.TemporaryDirectory() as tmp:
        source=Path(tmp)/"packed-song"
        source.write_bytes(packed_song())
        mid=feature(signal(source,"pan=mono|c0=0.5*c0+0.5*c1,highpass=f=250,lowpass=f=3100"),300)
        side=feature(signal(source,"pan=mono|c0=0.5*c0-0.5*c1,highpass=f=250,lowpass=f=3100"),300)
        treble=feature(signal(source,"pan=mono|c0=0.5*c0+0.5*c1,highpass=f=1550,lowpass=f=4000"),300)
    center=[max(0,m-s*.58) for m,s in zip(mid,side)]
    floor=quantile(center,.35)
    upper=quantile(center,.93)
    jaw=bpy.data.objects["Singer | human head"].data.shape_keys
    action=jaw.animation_data.action
    for curve in list(action.fcurves):
        if curve.data_path=='key_blocks["Jaw and lower lip"].value':
            action.fcurves.remove(curve)
    opening=jaw.key_blocks["Jaw and lower lip"]
    rounding=bpy.data.objects["Singer | human head"].shape_key_add(name="Sung vowel rounding")
    base=jaw.key_blocks["Neutral"]
    for vert,v_base in zip(rounding.data,base.data):
        v=v_base.co
        region=math.exp(-((v.x/.045)**4)-((v.z-1.463)/.022)**2)*smoothstep((-v.y-.097)/.036)
        vert.co.x-=v.x*.29*region
        vert.co.y-=.006*region

    actor=bpy.data.objects["Singer"]
    curves=actor.animation_data.action.fcurves
    features=[]
    for f in range(1,scene.frame_end+1,2):
        t=(f-1)/30
        i=min(f-1,len(center)-1)
        energy=smoothstep((center[i]-floor)/max(.005,upper-floor))
        prev=center[max(0,i-3)]
        transient=smoothstep((center[i]-prev+.009)/.045)
        envelope=energy*(.54+.46*transient)
        fade=smoothstep((t-3)/3)*smoothstep((205-t)/4)
        apertura=fade*(.04+envelope*.92)
        opening.value=apertura
        opening.keyframe_insert("value",frame=f)
        low_ratio=1-min(1,treble[i]/max(.008,mid[i]))
        rounding.value=apertura*(.22+.61*low_ratio)
        rounding.keyframe_insert("value",frame=f)
        features.append((f,energy))

    performance_windows=[(64,81),(89.9,101),(106,117),(143,161),(194.8,203.4)]
    def acting_weight(t):
        return max((smoothstep((t-a)/.5)*smoothstep((b-t)/.6)
                    for a,b in performance_windows if a<t<b),default=0)
    for path,axis in (('pose.bones["head"].rotation_euler',0),
                      ('pose.bones["head"].rotation_euler',2),
                      ('pose.bones["fore.R"].rotation_euler',0),
                      ('pose.bones["upper.R"].rotation_euler',2)):
        channel=next(c for c in curves if c.data_path==path and c.array_index==axis)
        frames=[point.co.x for point in channel.keyframe_points]
        for point,f in zip(channel.keyframe_points,frames):
            t=(f-1)/30
            power=features[min(len(features)-1,int((f-1)/2))][1]
            stage=acting_weight(t)
            if "head" in path:
                change=(.06*sinus(t,.58)+.056*power*sinus(t,1.2)) if axis==0 else .095*sinus(t,.43)
                change*=.28+.72*stage
            else:
                change=stage*power*(.23+.15*sinus(t,.41))*(1 if axis==0 else -1)
            point.co.y+=change
        channel.update()
    for curve in jaw.animation_data.action.fcurves:
        if "Jaw and lower lip" in curve.data_path or "Sung vowel rounding" in curve.data_path:
            for point in curve.keyframe_points:
                point.interpolation='LINEAR'

    actor["singing_performance"]="Center-channel music envelope drives jaw and vowel rounding. No phoneme alignment."
    scene.frame_set(1)
    args.output.parent.mkdir(parents=True,exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(args.output.resolve()),compress=True)
    if args.draft_frames:
        render_draft(scene,args.draft_frames)

def sinus(seconds,frequency):
    return math.sin(seconds*frequency*2*math.pi)

def render_draft(scene,folder):
    folder.mkdir(parents=True,exist_ok=True)
    scene.render.use_persistent_data=True
    scene.render.use_sequencer=False
    scene.render.resolution_x=352
    scene.render.resolution_y=198
    scene.render.resolution_percentage=100
    scene.render.image_settings.file_format='PNG'
    scene.render.image_settings.color_mode='RGB'
    scene.render.image_settings.compression=5
    scene.cycles.samples=2
    scene.cycles.use_denoising=False
    # Sample every camera at least once at its cut, plus a regular 2 fps cadence.
    frames=set(range(1,scene.frame_end+1,15))
    frames.update(m.frame for m in scene.timeline_markers if m.camera)
    for beginning,ending in ((64,81),(90,101),(123,142)):
        frames.update(range(beginning*30+8,ending*30+1,15))
    frames=sorted(f for f in frames if f<=scene.frame_end)
    (folder/"timing.txt").write_text("".join(f"{f}\n" for f in frames))
    for i,f in enumerate(frames):
        target=folder/f"{f:06}.png"
        if target.exists():
            continue
        scene.frame_set(f)
        scene.render.filepath=str(target.resolve())
        bpy.ops.render.render(write_still=True)
        print(f"Draft frame {i+1}/{len(frames)} at timeline frame {f}",flush=True)

if __name__=="__main__":
    main()
