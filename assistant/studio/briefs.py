"""What the maker of a short is told. The script and the voice are finished by then: the pictures follow the voice."""

HEAD = """Make this vertical short purely with code, start to finish, in the current folder. You run without a person: ask nothing, wait for no approval, open no windows, work only inside this folder.

FINISHED ALREADY, use as it is:
- voice/voice.wav is the narration, {seconds:.1f} seconds. It is the clock of the film: the film is exactly as long, the first word starts at once, no intro, no outro. Do not change, shorten or speak it again.
- voice/words.json has the start and end of every sentence and every word. voice/captions.srt has the captions.
{kit}
{plan}

TIME: you have {minutes} minutes in all, so build simply. Test every shot with ONE still before rendering. All pictures together must be rendered in {render} minutes on an RTX 3050 with 6 GB:
time three frames first and make it cheaper until that fits (EEVEE instead of Cycles, fewer samples, 720x1280 scaled up to 1080x1920), but always 60 pictures a second in the finished film. Never render something twice that is good.
{style}

THE FILM
- 1080x1920, 60 fps, h264, yuv420p, encoded on the graphics card (h264_nvenc). Every shot starts and ends exactly when PLAN.md says.
- Second one: a character big, sharp and readable, the oddity visible without sound. Something moves in every shot; the camera hardly ever stands still.
- Captions burned in from captions.srt: big, heavy, white with a dark outline, one to three words at a time, in the lower third at about 68 percent of the height, never over a face, always the same place and size. Nothing important in the lowest 18 percent and at the right edge: the apps put their buttons there.
- Sound: the narration, clear and in front; under it soft music and a few spot sounds made in code, at least 18 dB quieter. The whole at -14 LUFS.
- Everything is your own: no brands, no real persons, no characters, pictures or sounds of others.
{part}
AT THE END look at one picture of every shot together on one sheet and correct what is wrong: things that float or cut into each other, heads or limbs that come off the body when it moves (draw a neck, hang every part on its parent), people seen from behind, a covered face, cut off words, empty or black pictures. Check with ffprobe.
Put what the next film of this channel can use again (people, places, scripts, with a short README.md) into the folder kit/, under 150 MB, without rendered pictures.
Save the film as "{name}.mp4" in this folder. End with exactly one line: VIDEO: <full path of the mp4>, or VIDEO: none - <why>."""

TOWN = """
LOOK: a blocky Roblox-like town. Read the skill roblox-in-this-town (SKILL.md, references/directing.md, camera_and_shots.md, animation_and_effects.md) for story telling and staging, but Roblox Studio is NOT on this PC: build it with the blender-film skill.
People are blocks (square torso, block arms and legs, a rounded block head) with simple drawn faces: dot eyes, strong brows, a plain mouth, changed at turning points. The hero has one signature piece and looks the same in every film (see kit/).
Real places with their own people doing what the place is for, readable signs, one warm mood light for each place, saturated colours, soft shadows. The camera travels like a player's: wide lens, a little above the heads, two or more people in the picture often.
Acting: walk, point, turn, jump, look at each other; poses hold, then change fast."""

EXPLAINER = """
LOOK: drawn figures in deep, softly lit places. The skill ricks-clips-check holds what was measured in this kind of short: research/results/stage_03_patterns/01_MAIN_ANALYTICAL_DOCUMENT.md, section 2 is the summary. Learn the craft from it, not the drawings: our people, places and jokes are our own.
People: an oversized round pale head on a bean body with stick limbs, a dark even outline, told apart by a hat or hair and one colour. Faces are a few drawn lines that change in one picture and then hold. Flat outlined figures stand in detailed places with volume, light and lettering.
Every shot has two colour families and one bright accent; dark shots stay colourful. The camera nearly always moves, mostly forward, with easing, through the cuts. Most joins are cross dissolves of about 6 frames at 30 fps; 10 to 20 shots.
Show the mechanism itself when it is explained: a cut open thing, arrows of light, a tiny world inside. Sweat drops, sparks, glints and dust accent the action.
Fastest way here: drawn SVG or canvas figures on several depth layers with GSAP or Three.js in HyperFrames, rendered with --fps 60 --gpu --browser-gpu (skills hyperframes, gsap-timeline, threejs-fundamentals). Blender only when a place needs it."""

SONG = """
LOOK: the skill song-film (SKILL.md, read it first) says how this kind of film works and has the kit: words out of blocks (word3d), a world out of blocks (cubes). Build with it and the blender-film skill, in one Blender scene.
A warm, blocky world of small cubes: people with a big block head and a face drawn in pixels, one signature piece each; trees, houses, animals, clouds, all from the same cubes. Rich saturated colours, sun low from one side, haze in the depth, petals, sparks or dust in the air, soft shadows."""

STYLES = {"town": TOWN, "explainer": EXPLAINER, "song": SONG}

SONG_SHAPE = "a vertical reel for a phone, 9:16, 1080x1920, one song from the first to the last second; there is no narrator"
SONG_PLAN = """A SONG FILM: one travelling camera through one world of small blocks, as if there were no cuts at all.
- THE RHYTHM is what makes this kind of film (measured in the owner's example, keep to it): the camera RESTS 0.5 to 2 seconds at one thing, creeping only a little, while a word is sung and something happens; then it RUSHES to the next in 0.4 to 1 second, strongly blurred, and settles softly. 5 to 7 such stops in every 10 seconds, resting about half of the time. Never a slow, even glide, never a long wait. So a shot has 1 to 4 stops: name each one in "move" with its seconds and what is seen there (stop 0.0-1.2 the boy's face; rush; stop 1.8-3.0 the nest from below).
- The stops differ strongly: wide from above, then a face that fills the picture, from below, from behind, straight down. The rushes too: into something, back out until everything is small, round it, down in a dive, sideways in a whip, and THROUGH things (a door, a lantern, the bars of a cage, an eye glass, a cloud). Where one place ends and the next begins, something close fills the picture for a moment: there the place changes, hidden. "join" is always "match", and every shot's "from" is exactly the end ("to") of the one before.
- One thing is followed through the whole song and CHANGES before our eyes, block by block, every 6 to 10 seconds (small to huge, thing to being, inside to outside). The light changes with it: day, golden evening, blue night with one lamp, white morning.
- The sung words stand IN the world as big blocks, one or two at a time, in the colour and material of the place: beside the person, on a roof, in the water. They fly together block by block when they are sung, stand while the camera rests, and burst when it leaves. Say for every shot where they stand; never over a face, and always turned to the camera.
- Somebody ACTS at every stop, quick and clear like a toy figure: jumps, turns the head, throws the arms up, falls, runs, laughs. Hair, cloth, leaves or petals follow.
- The movement follows the song: the stops and rushes sit on its beats and words; big changes and passages where the chorus begins, small tender things in the verses.
- The last picture is the first one again, same place, same framing, so that the reel starts over without a seam.
- The colours are clear, bright and saturated like a toy world, also at night; never "aces" among the techniques. A face is never hidden behind the thing that is held.
- "Sentences" are the sung lines. Use engine blender only."""

SONG_EYES = ". It is a song film: the sung words stand in the pictures as big letters out of blocks that build up and fall apart, so half-built words are meant to be there, and so is a world out of cubes"

SONG_HEAD = """Make this vertical song film purely with code, start to finish, in the current folder. You run without a person: ask nothing, wait for no approval, open no windows, work only inside this folder.

FINISHED ALREADY, use as it is:
- voice/voice.wav is the song, {seconds:.1f} seconds, mixed and loud enough. It is the clock and the ONLY sound of the film: no narrator, no other music, no effects over it. The film is exactly as long, and the song begins with the first picture.
- voice/words.json has the start and end of every sung line and word. voice/letters.json has the words that stand in the pictures, already drawn as blocks, with their times: use word3d of the song-film kit, all of them, and no other words. No burned in captions.
{kit}
{plan}

TIME: you have {minutes} minutes in all, so build simply. Look at one STILL of every shot before rendering. All pictures together must be rendered in {render} minutes on an RTX 3050 with 6 GB:
EEVEE, time three frames first and make it cheaper until that fits (fewer samples, 720x1280 scaled up to 1080x1920), but always 60 pictures a second in the finished film. Never render something twice that is good.
{style}

THE FILM
- 1080x1920, 60 fps, h264, yuv420p, encoded on the graphics card (h264_nvenc). One Blender file, one camera with one path through all shots; a shot of PLAN.md is only a range of frames, so that several computers can render it. No fades between them. Motion blur on.
- USE THE KIT'S OWN FUNCTIONS, they carry the movement of the owner's example: look() and far_pale() for sky, sun and colours, travel() for the camera (it prints whether the rhythm is right: 45 to 65 percent rest, 5 to 7 stops in 10 s), stand() for all words, build() for what grows, changes and bursts, blockman(), act(), step(), face(), blinks() for people, confetti() for the big beat. Do not write your own camera, and leave the tone of look() as it is (no ACES, no AgX): the clear colours belong to the example.
- Second one: the person or thing big, bright and readable, already moving.
- Every word is large (a third to two thirds of the picture's width), whole inside the picture, turned to the camera, clear against what is behind it, not over a face, not in the lowest 18 percent and not at the right edge.
- Everything is your own: no brands, no real persons, no characters or pictures of others.
{part}
AT THE END look at one picture of every shot and one of every third word together on one sheet and correct what is wrong: words cut off, mirrored or hidden, a camera inside a wall, floating things, empty or black pictures, a jump between two shots. Compare the last picture with the first. Check with ffprobe.
Put what the next song film can use again (people, places, scripts, with a short README.md) into the folder kit/, under 150 MB, without rendered pictures.
Save the film as "{name}.mp4" in this folder. End with exactly one line: VIDEO: <full path of the mp4>, or VIDEO: none - <why>."""

REPAIR = """

THIS IS A REPAIR. The film "{name}.mp4" is in this folder already, made from the sources here. It failed the check: {why}
Correct exactly that, render only what must be rendered again, and write the film over the old one. You have {minutes} minutes."""

LOOK = """These are pictures from one short video in the order of time; it is to be published without a person looking at it. The story: {story}
Would a viewer see something BROKEN: empty, black or single-coloured pictures, missing people, a camera inside a wall, a head, arm or leg that floats apart from its body (a missing neck) in two or more pictures, faces covered by text, cut off or garbled words, error messages, or something unfit for thirteen-year-olds?
Plain or simple drawing is not a fault. At the top of the sheet stands a code of four digits.
Reply with ONLY JSON: {{"code": "<the four digits>", "fit": true or false, "why": "<what is broken, in which picture>"}}"""
