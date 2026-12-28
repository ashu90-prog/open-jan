---
name: song-film
description: Make a vertical film to a song, purely with code, where one camera travels without a cut through a world of small blocks and every sung word stands in that world as big 3D blocks that build up when sung and burst afterwards. Use for a music video, lyric video, song reel, "video for this song", Hindi song with 3D words, voxel or Minecraft-like music film, "gaane ka video". Blender, with the kit in scripts/songkit.py.
---

# Song film

What makes this kind of film work (learned from a 56 second Hindi reel with only a handful of cuts):

1. **One camera, no visible cuts, and it moves in a rhythm: REST, RUSH, REST.** Measured in the example (56 s): it rests 53 percent of the time, 0.5 to 2 s at a time, creeping a little; 40 rushes, each 0.4 to 1 s long with about 0.3 s of strong blur (1.5 to 2.7 picture widths a second), then it settles softly. 5 to 7 stops in 10 seconds. An even glide looks like a different, duller film. It rushes in, back out until all is small, dives, whips sideways, circles, and goes THROUGH things: a doorway, the bars of a cage, an eye glass, a lantern, a cloud. When something close fills the picture for a moment, the place behind it changes.
2. **One thing is followed and keeps changing**, every 6 to 10 seconds, block by block: a nest becomes a house, a cage, a cage of flowers, a tiny planet, floating islands. A child can tell the story without the words.
3. **The sung words are part of the world.** Not captions: big block letters beside the person, on the roof, in the water, one or two at a time, in the colour and material of the place. They fly together from left to right in 0.25 s when they are sung, stand still in the world while the camera rests, and burst into blocks as it leaves.
4. **The light tells the time:** day, golden evening, blue night with one lamp, white morning. Rich, warm, saturated; haze in the depth; petals or sparks in the air; motion blur.
5. **The end is the beginning.** The last picture is the first one, so the reel starts over without a seam.

## The whole film in one frame of code (use these, do not write your own)

```python
import sys; sys.path[:0] = [r"<blender-film>/scripts", r"<song-film>/scripts"]
from filmkit import *; from songkit import *
film(32.0, fps=60, size=(720, 1280), quality=12)
LOW = look("day")                            # clear toy colours, sun, sky, block clouds. Also "evening", "night" (stars), "white". Instead of sky()
# ... ground, houses, trees with cubes({(x, y, z): "#rrggbb"}, size, at)
boy = blockman((0, 0, 0), top="#a8283a", glasses=True); girl = blockman((1.2, 0, 0), dress="#2f62b8", long_hair=True)
act(boy, .8, arm_r=(-150, 0, 20), head=(0, 0, 25)); face(girl, 1.2, "laugh"); blinks(boy, 1.6)      # quick poses with a small swing over
step(boy, [(0, 0, 0), (-4, 4, 0)], 2.4, 4.0, hop=.15)                                                  # walks, runs, hops
build(house_cells, .3, at=(-7, 9, 0), start=3.0, end=9.0); build(cage_cells, .3, at=(-7, 9, 0), start=9.0)      # one thing bursts, the other flies together: a change
confetti((0, 0, 1.4), 12.0)                                                                            # the big beat
cam = travel([(0, .5, (0, -9, 5), (0, 0, 1.2)),            # arrive, leave, where the camera is, what it looks at
              (1.0, 2.3, (0, -4.2, 1.5), (0, 0, 1.3)),
              (3.0, 4.1, (-3, -2, 2.6), (-5, 9, 2.2), (3, -4, 3))])      # the fifth: the rush bends through this point
stand(cam, letters(), lambda w: material("#f4f1ea", rough=.6, bump=0, emit=.3), y=.5)                 # every sung word, turned to the camera; y=.5: over the heads
far_pale(*LOW)                                             # last: everything far pales into the horizon
```

- `travel` prints how much it rests and how many stops there are. Correct the stops until it says what is right. Put the arrivals just before a sung word or a beat. Never look exactly straight down (tilt by a few degrees).
- Between a stop and its thing nothing may stand in the way (a tree crown before a word is the usual mistake). Neighbouring stops must look very different: size, side, height.
- Something moves at every stop: a pose about every second, blinks, steps, things that fly together.
- Another light (night) in the same film: build that place far away (500 m aside), rush there through white or through something close, and key the world and the sun at that moment, or render it as a second scene that fits exactly.

## Build it by hand

Needs the blender-film skill beside this one (filmkit.py: light, sky, materials, render).

```python
import sys; sys.path[:0] = [r"<blender-film>/scripts", r"<song-film>/scripts"]
from filmkit import *; from songkit import *
L = letters("voice/letters.json")            # every word that is shown: word, start, end, line, rows (its blocks), in seconds of the film
before_camera(bpy.context.scene.camera, L[0], away=4, x=-.3, y=.4, mat=material("#c23b4a", rough=.6))
cubes({(0, 0, 0): "#dd3333", (1, 0, 0): "#ffffff"}, .1, at=(0, 0, 0))
```

- **`before_camera(cam, word, away=4, x=0, y=.22, share=.62, mat=...)` is the normal way to place a word**: it stands still in the world, but exactly where the camera looks while it is sung, turned to it and inside the picture. x and y run from -1 to 1 (left to right, bottom to top). Key the camera's path first. Keep y above -0.6 (the apps put buttons lower down) and x below 0.5.
- `word3d(word, at, high, mat, turn, deep, burst, wide, stay, early)` for a word that belongs on a thing (a roof, a boat). Readable from the side of smaller y; to face a camera: `turn = degrees(atan2(cam.x - at.x, -(cam.y - at.y)))`. Mirrored letters mean it is seen from behind.
- Check that nothing stands between the camera and the word (`away` shorter than the distance to the subject), and that it is not over a face.
- Contrast: light words before dark places, dark or strong colours before bright ones. A little emission at night.
- Quick words follow each other: give two neighbours different places (left, right, higher), or the next grows out of the falling blocks of the last.
- `cubes(cells, size, at)`: one mesh for hundreds of thousands of blocks, inner faces left out. Build ground, houses, trees, people's heads (12 to 16 blocks wide, face as pixels on the front side) from dictionaries of cells. Never one object for each cube.
- People: big block head, body, arms and legs as separate `cubes`, every part parented to the next, so that they can turn, nod, point and walk.
- Something that changes into something else: two block things at the same spot; the first shrinks block by block (word3d's trick: scale and offset by `order`), the second grows. Hide the change behind a spin of the camera or a burst of blocks.

## Camera

`travel()` is the camera. Only if it cannot do what you need, key one yourself with the same rhythm: rests with a slow creep, rushes of 0.4 to 1 s, a soft arrival. Motion blur on, shutter 0.5 to 0.6 (that is what makes the rushes look right).

Render ranges of frames of the same .blend, so several computers can share the work. The ranges fit together exactly because it is one file. A saved .blend needs neither kit nor letters.json on the other computer: put the .blend and a small render script into the pack.

## Time

`voice/words.json` has every line and word. Big changes come on the first beat of a chorus or a new line. The first word begins about half a second after the start: something already moves then.

## Hindi letters

Blender and Pillow draw Hindi wrongly (matras and joined letters fall apart). That is why `letters.json` carries finished grids of 0 and 1. For a word that is not in it, on Windows: `from letters import grid; grid("चाँद")` with letters.py in scripts/. Never type Hindi into a Blender text object.

## Look before you render

One still for every shot and for every third word, on one sheet: is the word whole, not mirrored, not over a face, readable in a blink on a phone? Does the picture have a clear subject? Is the last picture the first?

## Songs and rights

Use a song that is your own (ACE-Step 1.5, MIT, sings Hindi) or freely licensed. A film for a famous song is made to its times, but is published without its sound; the person adds the official song inside the Instagram app. Show only single words of a song that belongs to others, not its text.
