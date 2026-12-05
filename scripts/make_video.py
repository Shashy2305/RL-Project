#!/usr/bin/env python3
"""Time-lapse video + frame strip of one real pick (2026-11-03, run 19, lab handoff recording, full-rate camera frames).
Writes report/media/pick_timelapse.mp4, pick_poster.png, pick_filmstrip.png.  Needs ffmpeg."""
import os
import subprocess
import tempfile
from PIL import Image, ImageDraw, ImageFont
import matplotlib.font_manager as fm

SRC = '/mnt/ros_workspace/reward_model_rlproject/camera_scratch_full/run19_frames'
OUT = '/mnt/ros_workspace/reward_model_rlproject/report/media'
os.makedirs(OUT, exist_ok=True)
BOLD = fm.findfont(fm.FontProperties(family='DejaVu Sans', weight='bold'))
REG = fm.findfont(fm.FontProperties(family='DejaVu Sans'))


def tsec(f):
    return int(f[0:2]) * 3600 + int(f[2:4]) * 60 + int(f[4:6]) + int(f.split('_')[1]) / 10


names = sorted(f[:-8] for f in os.listdir(SRC) if f.endswith('_rs1.jpg') and '184255' <= f[:6] <= '184425'
               and os.path.exists(f'{SRC}/{f[:-8]}_wrist.jpg'))
t0 = tsec(names[0])
speed = None


def panel(name, t):
    a = Image.open(f'{SRC}/{name}_rs1.jpg').convert('RGB').resize((640, 360))
    b = Image.open(f'{SRC}/{name}_wrist.jpg').convert('RGB').resize((640, 360))
    im = Image.new('RGB', (1280, 432), '#00205F')
    im.paste(a, (0, 36)); im.paste(b, (640, 36))
    d = ImageDraw.Draw(im)
    d.text((14, 8), 'Workspace camera (RS1)', font=ImageFont.truetype(BOLD, 18), fill='#FDB71A')
    d.text((654, 8), 'Wrist camera', font=ImageFont.truetype(BOLD, 18), fill='#FDB71A')
    d.text((14, 402), f'real time  +{t - t0:4.0f} s   |   2026-11-03, lab recording (time-lapse)', font=ImageFont.truetype(REG, 16), fill='#E6ECF7')
    return im


with tempfile.TemporaryDirectory() as tmp:
    for i, n in enumerate(names):
        panel(n, tsec(n)).save(f'{tmp}/f_{i:04d}.png')
    span = tsec(names[-1]) - t0
    fps = 8
    subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-framerate', str(fps), '-i', f'{tmp}/f_%04d.png', '-c:v', 'libx264', '-pix_fmt', 'yuv420p',
                    '-crf', '24', '-movflags', '+faststart', f'{OUT}/pick_timelapse.mp4'], check=True)
    # poster = the frame where the gripper is at the cup
    k = names.index('184334_7')
    Image.open(f'{tmp}/f_{k:04d}.png').save(f'{OUT}/pick_poster.png')
print(f'{len(names)} frames, {span:.0f} s of real time, {len(names) / fps:.1f} s video, speed x{span / (len(names) / fps):.1f}')

# filmstrip: six labelled RS1 frames of the same pick
steps = [('184300_0', '1  Start: arm above the table'), ('184324_8', '2  Reach toward the cup'), ('184334_7', '3  Grasp the cup'),
         ('184339_6', '4  Lift'), ('184353_8', '5  Carry'), ('184400_9', '6  Release at the new spot')]
W, H = 640, 360
strip = Image.new('RGB', (W * 3, (H + 48) * 2), '#00205F')
d = ImageDraw.Draw(strip)
for i, (n, label) in enumerate(steps):
    x, y = (i % 3) * W, (i // 3) * (H + 48)
    strip.paste(Image.open(f'{SRC}/{n}_rs1.jpg').convert('RGB').resize((W, H)), (x, y + 48))
    d.text((x + 14, y + 12), label, font=ImageFont.truetype(BOLD, 22), fill='#FDB71A')
strip.save(f'{OUT}/pick_filmstrip.png')
print('wrote', os.listdir(OUT))
