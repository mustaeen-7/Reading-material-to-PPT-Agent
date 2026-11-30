# Saving and Managing Maps

## Learning objectives

After working through this reading you will be able to:

- explain why the live map needs saving, and what a saved version lets you do later;
- describe the relationship between the live `/map` topic and the saved map files;
- save a map with `map_saver_cli` and understand its options and the output location;
- identify the generated image (`.pgm`) and metadata (`.yaml`) files;
- explain the purpose of occupancy values, **resolution**, **origin** and the **occupancy thresholds** in the metadata;
- verify that the expected files were created, and organise map files in a sensible directory;
- match a map-saving symptom to the first thing to check, and act on what you find.

## Prerequisites and assumptions

- **Ubuntu 22.04 LTS** with **ROS2 Humble** (Desktop).
- **The Module 3 simulation.** The simulator is **Gazebo Classic 11**, the robot is the **`scout`** differential-drive robot, and its software is in the `amr_sim` package (a bundle of ROS software). The **workspace** is the project folder where you built that package in Module 3: `/home/nxtwave/robot_ws/amr_ws` in the course example. **Supplementary reminder:** *sourcing* loads setup into the current terminal. If you built in a different workspace, use that workspace’s `install/setup.bash` for the last line. In every terminal you use for this activity:

  ```bash
  source /opt/ros/humble/setup.bash
  source /usr/share/gazebo/setup.sh
  source ~/robot_ws/amr_ws/install/setup.bash        # your workspace's install folder
  ```

- **Starting the simulation (Terminal 1).** `ros2 launch amr_sim bringup.launch.py` starts Gazebo with the lab world (`lab_empty.world`), `robot_state_publisher`, and spawns the `scout` at x = −3.0 m, y = 0.5 m, facing +x. (`ros2 launch amr_sim whole_system.launch.py` starts the same system plus the `command_guard` safety layer used in Unit 3. Use one of the two, not both.)
- **What the Module 3 materials say this simulation provides:**

  | Item | Name | Details (as documented in Module 3) |
  |---|---|---|
  | LiDAR scan | `/scan` (`sensor_msgs/msg/LaserScan`) | 10 Hz, 360 beams from −π to +π, valid range 0.12 to 8.0 m, Gaussian noise (σ = 0.01 m), frame `lidar_link` |
  | Odometry | `/odom` (`nav_msgs/msg/Odometry`) | about 50 Hz, integrated from the wheel motion (so it **drifts**), starts at zero at the spawn pose |
  | Odometry transform | `odom → base_link` | published by the `scout_diff_drive` Gazebo plugin |
  | Robot transforms | `base_link → lidar_link` (static), wheels, IMU, camera | published by `robot_state_publisher` |
  | Map frame | `map` | **not published** until a SLAM or localisation node runs |
  | Velocity commands | `/cmd_vel` (`geometry_msgs/msg/Twist`) | read by `scout_diff_drive` |
  | True pose | `/ground_truth` (`nav_msgs/msg/Odometry`) | the simulator's true pose in the Gazebo world frame; for **checking only**, a real robot has no such topic |
  | Clock | `/clock` | simulated time: ROS2 nodes started by hand need `use_sim_time:=true` |

- **The base frame is `base_link`** (the robot has no `base_footprint`) and the LiDAR frame is `lidar_link`.
- The lab is the 8 m × 6 m room of Module 3 (outer walls, a dividing wall with a 0.9 m doorway, a corridor in the south-east corner, two pillars, a barrel and a crate; layout in Unit 3).
- These names come from the Module 3 reading materials. The author of this module has **not run** the simulation, ROS2, SLAM Toolbox or Nav2, and could not consult online documentation, so **confirm every name on your system** with the checks shown in each unit. All terminal outputs are **examples**, and map-related outputs are not real results.

Specific to this unit:

- **SLAM Toolbox is still running** and publishing a map on `/map`, from the mapping activity in the previous unit. If you stopped it, repeat that activity first: `map_saver_cli` saves the map that is currently being published, so the map needs to be live on `/map` when you save.
- Package: `ros-humble-nav2-map-server` (it provides `map_saver_cli`). The map saver needs only the live `/map` topic; it does not need the teleoperation program. Check with `ros2 pkg list | grep nav2_map_server`; install with `sudo apt install ros-humble-nav2-map-server` if needed.
- Example file names used throughout the rest of this module: directory `~/maps/lab/` and map name `lab_v1` (the Module 3 world is called `lab`). Use your own names if you prefer, but keep them consistent.
- The **active map topic** is `/map`. If your SLAM node publishes the map on another topic, adapt the `-t` option (section 3).

How to read the statements in this unit:

| Kind of statement | How it is marked in this reading |
|---|---|
| Required by the course syllabus | stated in the objectives and the main sections |
| Additional teaching example | introduced as an "example" (values, file names and thresholds are illustrative) |
| Environment-specific assumption or optional extension | listed under *Prerequisites and assumptions* or labelled *optional* |

---

## 1. Introduction: keep the scout’s map

In the previous unit you drove the scout around the lab while SLAM Toolbox built a map, and you watched that map grow in RViz2. The scout has now explored the lab and is parked. This unit turns that map into something you can keep: a checked pair of files on disk.

Stopping the scout’s drive is not the same as stopping SLAM Toolbox. While SLAM Toolbox is running, it holds the lab map in memory and sends a grid of small areas called **cells**: walls can be marked occupied, explored floor free, and unseen space unknown.

**Supplementary reminder from Module 1.** A running ROS program is called a **node**. A named channel such as `/map` is a **topic**. SLAM Toolbox sends, or **publishes**, grid messages on `/map`; the saving tool listens, or **subscribes**, to them. The message type, `nav_msgs/msg/OccupancyGrid`, is the name of the format used for those grid messages.

Seeing the map in RViz2 shows the map that SLAM Toolbox holds in memory; writing it to files is a separate step. In this workflow the live map is available for as long as SLAM Toolbox runs, and it stops being available when SLAM Toolbox stops. So save it to files first, while SLAM Toolbox is still running, if you want to use it later for localisation or compare it with another map.

**A helpful question before you close anything:** *what will you have tomorrow?* If you save now, you will have two files that still describe today’s lab map after every program has been closed. **Example:** you want to compare today’s scout map with a later mapping run. The later run can only be compared with today’s map if today’s map was saved as files before SLAM Toolbox was stopped.

**Everyday comparison.** The live map is like a document open in a word processor: you can see it and it keeps changing as you work, but it is held by the running program. Saving writes a copy to disk that stays exactly as it was at that moment, and you can open it again after the program has been closed.

## 2. From grid to snapshot: the live `/map` topic and the saved files

```text
 SLAM Toolbox  ──►  /map  (live nav_msgs/msg/OccupancyGrid)  ──►  map_saver_cli  ──►  lab_v1.pgm   (image)
 (running)                                                                      └──►  lab_v1.yaml  (metadata)
```

- The **live map** is a message stream that changes as mapping continues.
- **`map_saver_cli`** is a command-line tool of the Nav2 map server package. It subscribes to the map topic, takes **one snapshot** of the map and writes it to files.
- The saved files are a **snapshot**: they do not update when the live map changes. Save again (with a new name) after further mapping.

Reading the diagram from left to right: SLAM Toolbox keeps **updating** the grid as the scout explores; `/map` is the **live map topic** that carries the latest grid; `map_saver_cli` is the **saving tool** that reads one message from that topic; and the two files on the right are **one fixed version** of the map.

**Example: which map changes?** Suppose you save `lab_v1` and then drive the scout further, for example into the corridor in the south-east corner of the lab. As the scout explores new floor, more grid cells can be mapped, so the live map on `/map` may change. The `lab_v1.pgm` and `lab_v1.yaml` files already written stay exactly as they were. To keep the improved map as well, save it again under a new name such as `lab_v2` (section 6 shows how to organise versions).

## 3. Saving a map: name the saved pair

A snapshot needs a place and a name. Create the directory first, then save:

```bash
mkdir -p ~/maps/lab
ros2 run nav2_map_server map_saver_cli -f ~/maps/lab/lab_v1
```

- `ros2 run nav2_map_server map_saver_cli` starts the saving tool.
- `-f` gives the **file name prefix** including the directory (without an extension). The tool creates `lab_v1.pgm` and `lab_v1.yaml` in `~/maps/lab/`.
- By default the tool reads the topic named `map`.

**Reading the command as a tool plus a destination.** The first line uses `mkdir -p` (from Module 1) to prepare the directory `maps/lab` inside your home directory, which `~` stands for. The second line starts the program `map_saver_cli` from `nav2_map_server`, a bundle of ROS software called a **package**. Everything after `-f` is the **prefix**: the shared start of both output paths. You supply neither file extension; the tool adds `.pgm` and `.yaml` itself. The prefix only says where to write and what to call the files; it says nothing about which topic to read (that is the job of `-t`, below).

**Examples of prefixes and the files they produce:**

| Prefix given to `-f` | Files written |
|---|---|
| `~/maps/lab/lab_v1` | `~/maps/lab/lab_v1.pgm` and `~/maps/lab/lab_v1.yaml` |
| `~/maps/lab/lab_v2` | `~/maps/lab/lab_v2.pgm` and `~/maps/lab/lab_v2.yaml` |
| `lab_v1` (relative), with the terminal in `~/robot_ws/amr_ws` | `~/robot_ws/amr_ws/lab_v1.pgm` and `~/robot_ws/amr_ws/lab_v1.yaml` |

The last row shows why the course example anchors the path at the home directory: a relative `-f` path starts from the terminal’s current directory, so the same short prefix writes to different places depending on where the terminal happens to be.

Example of the messages (wording differs between versions; this is illustrative):

```text
[INFO] [...] [map_saver]: Saving map from 'map' topic to '/home/<user>/maps/lab/lab_v1' file
[INFO] [...] [map_saver]: Map saved successfully
```

With the example command, warnings about unspecified free and occupied thresholds (cutoffs) or an unspecified image format report that the saver is using defaults. On their own, these warnings are informational: they tell you which default values the saver chose. The validation record for these messages is from ROS2 Humble on WSL2 with a substitute robot publisher, not the course Gazebo Classic `scout`. Even if you see a success message, use section 5 to verify locally that both files exist and that the YAML names the right image.

**Example from that validation record (substitute robot publisher, not the course simulation; your wording and numbers will differ).** The save printed lines including `Received a 161 X 121 map @ 0.05 m/pix`, `Free threshold unspecified. Setting it to default value: 0.250000`, a similar line setting the occupied threshold to `0.650000`, `Image format unspecified. Setting it to: pgm`, and `Map saved successfully`. The first line already lets you estimate the size of the saved image: 161 × 0.05 m = 8.05 m wide and 121 × 0.05 m = 6.05 m tall. These numbers describe the substitute setup only; they are not a result for the course lab.

### Command options: choose the map source and the destination

An **option** changes one choice when you start the tool. The two you will meet most often describe the two sides of the saver: `-t` says where to **read** (the input topic) and `-f` says where to **write** (the output prefix).

| Option | Meaning |
|---|---|
| `-f <prefix>` | output file name prefix (directory plus name, no extension) |
| `-t <topic>` | map topic to read, if it is not `map` |
| `--occ <value>` | threshold above which a cell is saved as occupied (probability, 0 to 1) |
| `--free <value>` | threshold below which a cell is saved as free |
| `--fmt <format>` | image format, such as `pgm` (the default) or `png` |
| `--mode <mode>` | how occupancy values become pixel values: `trinary` (default), `scale` or `raw` |
| `-h` | list the options of your installed version |

Run `ros2 run nav2_map_server map_saver_cli -h` to confirm the options of **your** version. The defaults are appropriate for this module; the option you are most likely to need is `-t`.

**Example.** The Unit 3 map is published on `/map`, which is the saver’s default, so the lab save command in this unit needs no `-t` option. If your SLAM node published its map on a different topic, you would add `-t` followed by that topic name to the same command. (The validation record mentioned above shows `-t` in the installed help but does not include a save made with `-t`.) The help command is a local check of the installed tool: it lists the options without saving anything.

---

## 4. Reading the saved files

The image on its own is a grid of grey pixels. The YAML file is the description that tells a program (or you) which picture it belongs to, how large each pixel is in metres, where the picture sits in the map, and what the shades mean.

### The YAML metadata file

```bash
cat ~/maps/lab/lab_v1.yaml
```

Example content (**illustrative** values; for the Module 3 lab the origin should be near the lower-left corner of the room in the map frame, which is about (−1.1, −3.6) m when the robot started from the default spawn, because the map frame's origin is the starting pose):

```yaml
image: lab_v1.pgm
mode: trinary
resolution: 0.05
origin: [-1.2, -3.6, 0.0]
negate: 0
occupied_thresh: 0.65
free_thresh: 0.25
```

| Field | Meaning |
|---|---|
| `image` | the file name of the map image, relative to the YAML file |
| `mode` | how pixels are interpreted (`trinary` by default: occupied, free, unknown) |
| `resolution` | metres per pixel (cell size) |
| `origin` | `[x, y, yaw]` of the **lower-left pixel** of the image in the map frame |
| `negate` | whether the image meaning is inverted (0: dark means occupied) |
| `occupied_thresh` | pixels whose occupancy probability is **above** this value are treated as occupied |
| `free_thresh` | pixels whose occupancy probability is **below** this value are treated as free |

**Supplementary path reminder.** A relative path starts from a specified directory rather than naming a full location. In this YAML, `image: lab_v1.pgm` means to look beside `lab_v1.yaml`, regardless of the terminal’s current directory. By contrast, when you give `-f` a relative path, the saver starts from the terminal’s current directory.

**Example.** Whether you open `~/maps/lab/lab_v1.yaml` from a terminal in your home directory or from one in `~/robot_ws/amr_ws`, its line `image: lab_v1.pgm` always points to `~/maps/lab/lab_v1.pgm`, the file beside it. This is also why the pair can be moved to another folder together and still work: the YAML looks for its image in whatever folder the YAML itself is in.

### The image file: three shades, three meanings

The `.pgm` file is a greyscale image with one pixel per map cell. In the default mode, **dark pixels are occupied**, **light pixels are free** and **mid-grey pixels are unknown**. You can view it with an image viewer (for example `eog ~/maps/lab/lab_v1.pgm`). The image's **top row is the top of the map**, while the `/map` message stores its **first row at the bottom**; the tools take care of the flip.

**Think of it like a floor-plan key.** In the scout’s lab, a dark line is a lab wall (occupied), the light area is floor the scout has explored (free), and the mid-grey area is space the LiDAR has not seen (unknown). The YAML records the rule for this key: `mode: trinary` is the default rule with three meanings, and `negate: 0` records that the meanings are not inverted (dark means occupied).

**Example.** A mid-grey area beyond an explored lab wall means *unknown*: the map does not establish that space as free or occupied. It is space the scout simply has not observed yet, not confirmed open floor.

**Which row comes first?** Picture the same small grid written out twice. In the live `/map` message the first stored row is the bottom row of the map; in the saved image the first row is the top row. The order in which the rows are written differs, but every cell still describes the same place in the lab. Because the tools handle this flip, you can leave the image exactly as the saver wrote it; there is no need to turn it over in the image viewer.

### Occupancy values, resolution and size

- Inside ROS, `-1` means unknown, and `0` to `100` runs from free to occupied. The default `trinary` image uses three shades for free, occupied and unknown; it does not preserve every value in the live numeric range.
- **Resolution** relates the image to real size: a map 200 pixels wide at 0.05 m per pixel is 10 m wide. (This 10 m is an illustrative number, not a measured lab width.) Picture each pixel as a square tile 0.05 m (5 cm) across: 20 tiles placed edge to edge make 1 metre, so 200 tiles make 200 × 0.05 m = 10 m. A second example: an image of 120 × 80 pixels at the same resolution covers 120 × 0.05 m = 6 m by 80 × 0.05 m = 4 m. The picture supplies the pixel count; the YAML supplies the size of each pixel.
- **Origin** places the image in the `map` frame, the coordinate reference used by the map. **Supplementary coordinate reminder:** in this top view, +x follows the scout’s initial heading and +y points to its left. Distances are in metres. **Yaw** is the rotation angle in the top view, measured in radians and positive counterclockwise. In the illustrative `origin: [-1.2, -3.6, 0.0]`, the image’s lower-left corner is at x = −1.2 m, y = −3.6 m, with no rotation. That corner is not the map’s `(0, 0)`: map zero is where the scout started. In the documented default start, the scout is at x = −3.0 m, y = 0.5 m in the Gazebo world and faces +x. With those axes aligned, a world position `(x, y)` appears in the map at about `(x + 3.0, y − 0.5)`. For example, the spawn point itself, world `(−3.0, 0.5)`, becomes map `(−3.0 + 3.0, 0.5 − 0.5) = (0, 0)`, and the world point `(0, 0)` appears at about map `(3.0, −0.5)`. This shift is specific to that start. The practical’s approximate image-corner comparison, `(−1.1, −3.6)` m, is not an exact target or the illustrative YAML value.
- **Thresholds** tell a program that loads the map how to turn grey levels back into free, occupied and unknown. The saved grey levels and the recorded thresholds belong together: if the thresholds do not match the saved grey levels, unknown cells may be loaded as free or occupied. For that reason, keep the thresholds at the values the saver wrote unless you have a reason to change them (the next unit shows how to check a loaded map).

**Worked example: reading the stored thresholds** (illustrative values from the example YAML, `occupied_thresh: 0.65` and `free_thresh: 0.25`). Start with a plain question about each cell: *how likely is it to contain an obstacle?* That likelihood is the cell’s **occupancy probability**. The two thresholds are cutoffs on that probability:

| Occupancy probability of a cell (example) | Compared with the cutoffs | Interpreted as |
|---|---|---|
| 0.9 | above `occupied_thresh` (0.65) | occupied |
| 0.1 | below `free_thresh` (0.25) | free |
| 0.5 | between the two cutoffs | neither condition is met, so unknown in the three-way interpretation |

These are example values to illustrate the comparison, not targets and not a map-loading procedure.

Cutoffs appear in three different places, each with its own job. The command options `--free` and `--occ` affect what the saver writes. The YAML fields `free_thresh` and `occupied_thresh` are settings for interpreting the saved image later: they compare how likely a cell is to contain an obstacle, its **occupancy probability**, with the recorded cutoffs. In the three-way interpretation, a cell that meets neither condition is unknown. The checker in section 5 only counts dark, light and other shades for inspection. Those counts do not tell you how the loader will classify the cells.

---

## 5. Verify the saved files: prove the pair exists

The saver’s status message tells you what the tool reports; the files themselves are the evidence of what was written. Each command below establishes one piece of that evidence, and none of them needs the Python checker or an image viewer:

| Command | What it lets you confirm |
|---|---|
| `ls -l ~/maps/lab/` | the names and sizes of the files: both exist and neither is empty |
| `cat ~/maps/lab/lab_v1.yaml` | which image the YAML names, and the recorded `origin` |
| `head -c 20 ... \| head -n 3` | the literal `P5` marker at the start of the image (an additional check) |
| `file ~/maps/lab/lab_v1.pgm` | the image type (PGM/Netpbm), and the pixel dimensions if it reports them |

**Example.** Two files can both exist while the YAML names a different image (for instance after one of them was renamed). That is why reading the `image:` line is a separate check from listing the directory.

```bash
ls -l ~/maps/lab/
cat ~/maps/lab/lab_v1.yaml
head -c 20 ~/maps/lab/lab_v1.pgm | head -n 3
file ~/maps/lab/lab_v1.pgm
```

Example of what to look for (illustrative):

```text
-rw-r--r-- 1 <user> <user>  ...  lab_v1.pgm
-rw-r--r-- 1 <user> <user>  ...  lab_v1.yaml

P5                       <- the first line of a binary PGM image
```

- both files exist and neither is empty;
- the YAML names the image file that exists next to it;
- the short `head` pipeline passes the beginning of the file to a second `head` so you can inspect the first lines without printing the whole binary image; record `P5` only if you see it as the first line;
- `file` identifies the image as PGM/Netpbm; record the pixel dimensions if it reports them. Judge whether the size is plausible separately, using the YAML resolution and the lab layout.

### A ROS-free check script

This script uses Python’s standard library and `PyYAML` to read the saved files without a live ROS topic. It follows `image:` in the YAML and reads the binary PGM header: `P5` identifies the format, width and height give the pixel dimensions, and the maximum value describes the grey-level range. The code assumes one byte per pixel as in the lab example; it does not use that maximum value to rescale the pixels. It multiplies the pixel dimensions by the YAML resolution to report the full image size in metres and counts dark, light and other shades for inspection. Use it to summarise the lab files, not to validate arbitrary PGM images. Save as `check_map.py`:

```python
#!/usr/bin/env python3
"""Summarise a saved ROS map (PGM image + YAML metadata) without ROS.

Usage: python3 check_map.py path/to/map.yaml
"""
import sys
from pathlib import Path

import yaml


def read_pgm(path):
    """Read a binary (P5) PGM file. Returns (width, height, maxval, bytes)."""
    data = Path(path).read_bytes()
    pos = 0
    tokens = []
    while len(tokens) < 4:
        while data[pos:pos + 1].isspace():
            pos += 1
        if data[pos:pos + 1] == b'#':           # comment line
            while data[pos:pos + 1] != b'\n':
                pos += 1
            continue
        start = pos
        while not data[pos:pos + 1].isspace():
            pos += 1
        tokens.append(data[start:pos])
    pos += 1                                     # single whitespace after maxval
    magic, width, height, maxval = tokens
    if magic != b'P5':
        raise ValueError('not a binary PGM (P5) file')
    return int(width), int(height), int(maxval), data[pos:pos + int(width) * int(height)]


def main(yaml_path):
    yaml_path = Path(yaml_path).expanduser()
    meta = yaml.safe_load(yaml_path.read_text())
    print('YAML file      :', yaml_path)
    for key in ('image', 'mode', 'resolution', 'origin', 'negate',
                'occupied_thresh', 'free_thresh'):
        print(f'  {key:16}:', meta.get(key, '(missing)'))

    image = Path(meta['image'])
    if not image.is_absolute():                  # relative to the YAML file
        image = yaml_path.parent / image
    print('Image file     :', image, '(exists)' if image.exists() else '(MISSING)')
    width, height, maxval, pixels = read_pgm(image)
    res = float(meta['resolution'])
    print(f'Image size     : {width} x {height} pixels')
    print(f'Map size       : {width * res:.2f} m x {height * res:.2f} m')

    dark = sum(1 for p in pixels if p <= 50)            # occupied-like
    light = sum(1 for p in pixels if p >= 240)          # free-like
    other = len(pixels) - dark - light                  # unknown-like
    total = float(len(pixels))
    print('Pixel groups   :')
    print(f'  dark  (<= 50) : {dark:6d}  {100 * dark / total:5.1f} %  (occupied-like)')
    print(f'  light (>= 240): {light:6d}  {100 * light / total:5.1f} %  (free-like)')
    print(f'  other         : {other:6d}  {100 * other / total:5.1f} %  (unknown-like)')


if __name__ == '__main__':
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
```

```bash
python3 check_map.py ~/maps/lab/lab_v1.yaml
```

**Example output.** The output below was produced by running the script on a **synthetic test image made by the author** (a 6 m × 4 m empty rectangular room with walls, created by a short script) to test the script itself. It is **not a SLAM result**:

```text
YAML file      : test/synthetic_room.yaml
  image           : synthetic_room.pgm
  mode            : trinary
  resolution      : 0.05
  origin          : [-3.0, -2.0, 0.0]
  negate          : 0
  occupied_thresh : 0.65
  free_thresh     : 0.25
Image file     : test/synthetic_room.pgm (exists)
Image size     : 120 x 80 pixels
Map size       : 6.00 m x 4.00 m
Pixel groups   :
  dark  (<= 50) :    332    3.5 %  (occupied-like)
  light (>= 240):   6324   65.9 %  (free-like)
  other         :   2944   30.7 %  (unknown-like)
```

**Reading this example output.** The size line is the resolution calculation from section 4: 120 × 0.05 m = 6.00 m and 80 × 0.05 m = 4.00 m. The three pixel groups together account for the whole image: 332 + 6324 + 2944 = 9600 pixels, which is 120 × 80. The percentages are each count divided by 9600 (for example 6324 ÷ 9600 ≈ 65.9 %). Remember that these groups are diagnostic shade counts for inspection; they are not the stored thresholds or the save-time options.

For a real map of the Module 3 lab, expect an image of roughly 8.2 m × 6.2 m of explored area (about 164 × 124 cells at 0.05 m per cell, plus a border of unknown space), free area inside the walls, grey (unknown) outside, and possibly some "other" pixels along uncertain edges. (These sizes are computed from the lab layout: inner size 8 m × 6 m plus 0.1 m thick walls; they are expectations, not results.) The size reported by the script is that of the whole image, which SLAM Toolbox may have made larger than the explored area.

---

## 6. Organising map files: keep each version together

A simple, consistent layout keeps every map version easy to find and keeps each image beside the description that names it:

```text
~/maps/
└── lab/
    ├── lab_v1.pgm
    ├── lab_v1.yaml
    ├── lab_v2.pgm       (a later, improved mapping run)
    └── lab_v2.yaml
```

- One directory per environment; one name per version.
- Always keep the `.pgm` and `.yaml` of a map **together**; the YAML names the image.
- Rename the two files together. If you rename the image, edit the `image:` line in the YAML to the new image name.
- Keep each good map as it is: save new versions under new names.
- Optionally keep a short text note beside the maps (date, environment, robot, remarks).

File names are part of the link between the picture and its description: in the tree above, `lab_v1.yaml` names `lab_v1.pgm`, and `lab_v2.yaml` names `lab_v2.pgm`. Keep that link intact whenever you move, copy or rename a version.

**Example: renaming a version.** Suppose you want to call `lab_v1` “lab_first” instead. Rename both files, to `lab_first.pgm` and `lab_first.yaml`, and change the line inside the YAML from `image: lab_v1.pgm` to `image: lab_first.pgm`. The new YAML then names the image that sits beside it.

**Example: a short note beside the maps** (the wording is up to you):

```text
lab_v1  lab, scout, first mapping run from Unit 3
lab_v2  lab, scout, later run that also covered the corridor
```

## 6A. Code: save, check and install the map

Three small tools turn the manual steps of this unit into a repeatable routine: one saves the map under a new version number, one checks the files, and one copies the map into the package so that the launch files of the next units find it.

The whole routine, in order: **save** a new version (`save_map.sh`, which also checks that both files are nonempty) → **check** the saved files (`map_check.py`, which summarises them without a live map) → **copy** the checked pair into the package (`install_map.sh`) → **rebuild** the package → **source** the rebuilt workspace setup → **verify** that both files are present in the installed package. Copying into the package’s source folder is the first half of the last stage; the rebuild and source steps make the files part of the installed package, and the final listing confirms it.

### `tools/save_map.sh`: save with automatic versioning

```bash
#!/usr/bin/env bash
# Save the live map to ~/maps/<environment>/<environment>_vN.pgm and .yaml, choosing the next free N.
# Usage: tools/save_map.sh <environment> [map_topic]        (example: tools/save_map.sh lab)
set -e
env_name="${1:?usage: save_map.sh <environment> [map_topic]}"
topic="${2:-map}"
dir="$HOME/maps/$env_name"
mkdir -p "$dir"
n=1
while [ -e "$dir/${env_name}_v${n}.yaml" ] || [ -e "$dir/${env_name}_v${n}.pgm" ]; do n=$((n + 1)); done
prefix="$dir/${env_name}_v${n}"
echo "Saving the '$topic' topic to $prefix ..."
ros2 run nav2_map_server map_saver_cli -t "$topic" -f "$prefix"
for ext in pgm yaml; do
  if [ ! -s "$prefix.$ext" ]; then
    echo "ERROR: $prefix.$ext is missing or empty" >&2
    exit 1
  fi
done
echo "Saved:"
ls -l "$prefix.pgm" "$prefix.yaml"
```

```bash
cd ~/robot_ws/amr_ws/src/amr_sim
chmod +x tools/*.sh
tools/save_map.sh lab          # saves ~/maps/lab/lab_v1.pgm and lab_v1.yaml; the next call makes lab_v2
```

What it does: it creates `~/maps/<environment>/`, picks the first version number that does not exist yet (so a good map is never overwritten), runs `map_saver_cli` with that name, and then checks that both files exist and are not empty. The optional second argument is the map topic.

### `amr_sim/map_check.py`: check the saved files

This is the check script of section 5, now part of the package and runnable with `ros2 run` (it needs no ROS topics):

```python
"""Summarise a saved ROS map (PGM image + YAML metadata) without ROS.

Usage: ros2 run amr_sim map_check path/to/map.yaml     (or: python3 map_check.py path/to/map.yaml)
"""
import sys
from pathlib import Path

import yaml


def read_pgm(path):
    """Read a binary (P5) PGM file. Returns (width, height, maxval, bytes)."""
    data = Path(path).read_bytes()
    pos = 0
    tokens = []
    while len(tokens) < 4:
        while data[pos:pos + 1].isspace():
            pos += 1
        if data[pos:pos + 1] == b'#':           # comment line
            while data[pos:pos + 1] != b'\n':
                pos += 1
            continue
        start = pos
        while not data[pos:pos + 1].isspace():
            pos += 1
        tokens.append(data[start:pos])
    pos += 1                                     # single whitespace after maxval
    magic, width, height, maxval = tokens
    if magic != b'P5':
        raise ValueError('not a binary PGM (P5) file')
    return int(width), int(height), int(maxval), data[pos:pos + int(width) * int(height)]


def summarise(yaml_path):
    yaml_path = Path(yaml_path).expanduser()
    meta = yaml.safe_load(yaml_path.read_text())
    print('YAML file      :', yaml_path)
    for key in ('image', 'mode', 'resolution', 'origin', 'negate', 'occupied_thresh', 'free_thresh'):
        print(f'  {key:16}:', meta.get(key, '(missing)'))
    image = Path(meta['image'])
    if not image.is_absolute():                  # relative to the YAML file
        image = yaml_path.parent / image
    print('Image file     :', image, '(exists)' if image.exists() else '(MISSING)')
    width, height, _maxval, pixels = read_pgm(image)
    res = float(meta['resolution'])
    print(f'Image size     : {width} x {height} pixels')
    print(f'Map size       : {width * res:.2f} m x {height * res:.2f} m')
    dark = sum(1 for p in pixels if p <= 50)            # occupied-like
    light = sum(1 for p in pixels if p >= 240)          # free-like
    other = len(pixels) - dark - light                  # unknown-like
    total = float(len(pixels))
    print('Pixel groups   :')
    print(f'  dark  (<= 50) : {dark:6d}  {100 * dark / total:5.1f} %  (occupied-like)')
    print(f'  light (>= 240): {light:6d}  {100 * light / total:5.1f} %  (free-like)')
    print(f'  other         : {other:6d}  {100 * other / total:5.1f} %  (unknown-like)')


def main(args=None):
    argv = sys.argv[1:] if args is None else args
    if len(argv) != 1:
        sys.exit(__doc__)
    summarise(argv[0])


if __name__ == '__main__':
    main()
```

Before using `ros2 run`, add this entry to the existing list of console commands in `setup.py` so that `ros2 run` can find the checker:

```python
            'map_check = amr_sim.map_check:main',
```

In a terminal set up as shown under *Prerequisites and assumptions*, rebuild `amr_sim` and source the rebuilt workspace setup. If your Module 3 workspace is elsewhere, use its path in place of `~/robot_ws/amr_ws`:

```bash
cd ~/robot_ws/amr_ws && colcon build --packages-select amr_sim && source install/setup.bash
```

After the build and sourcing succeed, verify locally that you can run the checker on your saved files:

```bash
ros2 run amr_sim map_check ~/maps/lab/lab_v1.yaml
```

The checker reads the saved files; it does not need SLAM Toolbox to be running.

### `tools/install_map.sh`: put the map into the package

```bash
#!/usr/bin/env bash
# Copy a saved map (the .yaml and the .pgm it names) into the package's maps folder.
# Usage: tools/install_map.sh ~/maps/lab/lab_v1.yaml        then rebuild: colcon build --packages-select amr_sim
set -e
yaml="${1:?usage: install_map.sh path/to/map.yaml}"
[ -f "$yaml" ] || { echo "ERROR: $yaml not found" >&2; exit 1; }
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
dest="$here/../maps"
image="$(sed -n 's/^image:[[:space:]]*//p' "$yaml" | head -n 1)"
[ -n "$image" ] || { echo "ERROR: no 'image:' line in $yaml" >&2; exit 1; }
case "$image" in /*) image_path="$image" ;; *) image_path="$(dirname "$yaml")/$image" ;; esac
[ -f "$image_path" ] || { echo "ERROR: the image $image_path named in the YAML is missing" >&2; exit 1; }
mkdir -p "$dest"
cp "$yaml" "$dest/"
cp "$image_path" "$dest/$(basename "$image_path")"
echo "Copied into the source package at $dest:"
ls -l "$dest"
echo "Now rebuild:  cd ~/robot_ws/amr_ws && colcon build --packages-select amr_sim && source install/setup.bash"
```

```bash
tools/install_map.sh ~/maps/lab/lab_v1.yaml
cd ~/robot_ws/amr_ws && colcon build --packages-select amr_sim && source install/setup.bash
ls $(ros2 pkg prefix amr_sim)/share/amr_sim/maps
```

What it does: it reads the `image:` line of the YAML, finds that image file, and copies the YAML and the image into `maps/` of the package. After the rebuild, the installed package contains `maps/lab_v1.yaml` and `maps/lab_v1.pgm`, which the launch files of the next units use as their default map.

### What these checks cover

The author’s stand-in checks cover version naming (`lab_v1`, then `lab_v2`), copying a YAML and its image and rejecting a missing file, and summarising the synthetic image in section 5. These are not checks of the scripts on a live course map.

The separate ROS2 Humble validation record on Ubuntu 22.04 in WSL2 used a substitute robot publisher, not Gazebo Classic or the `amr_sim` scout. It supports the manual default-save command and its output format, and the installed help lists `-t`. It does not show a save with `-t`, verify the automation on the course simulation, or establish the course map’s origin or dimensions. Check the installed options and verify the practical on your own setup:

```bash
ros2 run nav2_map_server map_saver_cli -h
```

---

## 7. Optional: other ways to save from SLAM Toolbox

SLAM Toolbox also offers its own services, for example to save the map image and to **serialize** its internal pose graph so that mapping can later continue from it. These are optional extensions beyond the syllabus, and their exact service names and request fields must be confirmed on your installation (`ros2 service list -t | grep slam_toolbox`). In this module the maps are saved with `map_saver_cli`.

---

## 8. Step-by-step practical activity: save the map from the previous unit

**Purpose.** Save the map built through teleoperation and verify the files.

**Prerequisites.** Use the Module 3 simulation and built `amr_sim` workspace described under *Prerequisites and assumptions*. Follow the setup there in each terminal you use. You need the explored Unit 3 map still being published on `/map` by SLAM Toolbox, the `ros-humble-nav2-map-server` package, and a destination you can write to.

For the later checks, use `check_map.py` and `PyYAML` from section 5 and an image viewer. The file and YAML checks need only a terminal, so you can complete them even without the checker or viewer. Record which checks you completed and which you could not run. If a local save is not possible, treat the expected outputs below as a guide, not as observations.

**Steps**

1. Confirm the live map:

   ```bash
   ros2 topic info /map
   ```

   The publisher count tells you whether a program is sending on `/map`, not which program it is. Separately, check in RViz2 that the explored Unit 3 map is visible. These are two distinct observations: record whether `/map` has a publisher, and record whether the explored map is visible in RViz2. If the Unit 3 map is no longer being published, relaunch SLAM Toolbox and drive the Unit 3 route again. Repeat both checks before saving. Continue to step 2 only when both checks show the explored map; if the map cannot be brought back, pause here and record the save as unverified.
2. Prepare the destination directory:

   ```bash
   mkdir -p ~/maps/lab
   ```

   Before saving, check whether `lab_v1.yaml` or `lab_v1.pgm` already exists in that directory. If either exists, choose an unused version name, as in section 6. Use that name in the save command and in every check below in place of `lab_v1`, keeping the `.yaml` and `.pgm` extensions where shown.
3. Before you run the save, predict the two file names and the folder they will be written to. Then save: `ros2 run nav2_map_server map_saver_cli -f ~/maps/lab/lab_v1`. Record any message the tool prints as local wording only; the checks that follow establish what was actually written. Keep SLAM Toolbox running.
4. Use the file listing in section 5 to check that both files exist and neither is empty.
5. Read the YAML using section 5. Check that `image:` names the matching picture beside the YAML. Record `origin`. For the documented default start, use about `(−1.1, −3.6)` m in the map frame as a comparison, not an exact target.
6. Use the `file` command in section 5 to identify the image as PGM/Netpbm. If you also inspect the header, record `P5` only if you see it. Use the section 5 checker to record the **full image size** in metres. If the checker is unavailable and `file` reports dimensions in pixels, multiply each dimension by the YAML resolution. Compare the result with the lab’s roughly 8 m × 6 m **inside the walls**. The full image can be larger because it includes walls and may extend into unknown space.
7. View the image as described in section 4. Look for dark walls, light explored floor and mid-grey unknown space. If a check cannot be completed, note what is **not verified locally**. Do not substitute the documented expectation for an observation.
8. **Prediction:** what would change if you changed `resolution` in the YAML? (Answer: the image size in metres would no longer be correct; the resolution must match how the image was made.) Answer this without editing the file. The number of pixels stays the same; what changes is the metres per pixel and therefore the size in metres that a program calculates. **Worked example:** an image 164 pixels wide at the saved 0.05 m per pixel is 164 × 0.05 m = 8.2 m wide; if the YAML said 0.10 instead, the same 164 pixels would be read as 164 × 0.10 m = 16.4 m, twice the real width.
9. **Verify before you stop.** Stop SLAM Toolbox once you have checked that both files are nonempty, the YAML names the matching image, and the format, placement, size and appearance are plausible for your map. The literal `P5` header check is additional to the format identification. If a required check is unavailable or something does not agree, treat the verification as partial and keep SLAM Toolbox running while you investigate. Keep the verified files together for the next two units.

**Expected observations and verification.** Two files `lab_v1.pgm` and `lab_v1.yaml` exist in `~/maps/lab/`; the YAML names `lab_v1.pgm`; the check script reports a plausible size; the image resembles the explored area.

> **No result is claimed here.** The author has not saved a real map; the example output above is from a synthetic test image.

---

## 9. Follow the save symptom: what to check

Start from what you observe and match it to one side of the saver: the **input** (is the live map arriving?), the **output path** (where were the files written?), or the **link between the two files** (does the YAML name its image?). Then work through the checks for that side, starting with the basics.

| If you see… | Likely cause | What to check / do |
|---|---|---|
| *Failed to spin map subscription* (or the tool stops waiting for the map) | the intended map is not available yet, the saver is reading a different topic from the one that carries the map, or the sender and listener use communication settings that do not match (**Quality of Service**, or **QoS**) | Start with the live-map check in section 8. Confirm which topic carries the intended map and which topic the saver reads. Use `-t <topic>` only if the map is published on a different topic from the saver’s default. If the source and topic match, check QoS and the **timeout** (how long the saver waits). |
| the tool starts but no files appear | the directory has not been created yet, or you do not have write permission there | `mkdir -p` the directory; check permissions |
| files are saved in an unexpected place | a relative path in `-f` is relative to the **current directory** | use a full path such as `~/maps/lab/lab_v1` |
| the saved map is empty or tiny | the map was saved before mapping, or from another topic | map first; check the topic |
| the YAML names an image that is not beside it | the image was renamed or moved | keep the files together or update `image:` to the image’s current name |
| unknown regions look free after later loading | thresholds that do not match the saved grey levels | see the next unit; keep the saver's thresholds |
| an older map has been replaced by a newer save | the same name was reused | give each save a new version name (section 6) |
| `Package 'nav2_map_server' not found` | the package is not installed yet | `sudo apt install ros-humble-nav2-map-server` |

If a timeout occurs even though the map is being published, the tool's timeout can often be extended through a parameter (the parameter `save_map_timeout` in recent versions); confirm with `ros2 run nav2_map_server map_saver_cli -h` and the Nav2 documentation.

**Worked example: choose the first check.** The saver reports *Failed to spin map subscription*. Which do you check first: (A) whether SLAM Toolbox is still publishing on `/map`, (B) whether the output name has a version number, or (C) whether the image resolution should be changed? The answer is **A**. The saver needs to receive a live map before it can save a snapshot, and the output name and the resolution have no effect on whether a map message arrives. If a publisher is present, the next check is whether the saver reads that same topic; only after that do QoS and the timeout come into consideration.

**A second example.** If the files appear in a folder you did not expect, that symptom points to the output path (for example a relative `-f` prefix), not to the live map: `/map` can be perfectly available while the files are written somewhere else.

## 10. Good habits when saving maps

- Save, and verify, before you close SLAM Toolbox.
- Create the destination directory first, and write `~` outside quotation marks (the shell does not expand it inside them).
- Give `-f` the prefix without an extension (the tool adds `.pgm` and `.yaml` itself).
- Move, copy or rename the two files together.
- Remember that a saved map stays as it was written; when the live map improves, save again under a new name.

## 11. Recap

- The live map is available while SLAM Toolbox runs; `map_saver_cli` saves a **snapshot** of `/map` to files, so the map is kept after SLAM Toolbox stops.
- `ros2 run nav2_map_server map_saver_cli -f <path/name>` writes `<name>.pgm` (image) and `<name>.yaml` (metadata); `-t` selects another topic.
- The YAML holds the image name, resolution (m/pixel), origin, mode and thresholds.
- Verify with `ls`, `cat`, a viewer and a check script; keep the two files together and use one directory per environment.
- The complete workflow: **confirm** the live `/map` → **save** a named snapshot → **verify** the image and YAML → **keep** the pair together. When a save does not produce what you expect, start from the symptom and check the input, the output path or the link between the two files. Next unit: load a saved map.

## 12. Knowledge check

1. Why is the saved map called a snapshot?
2. Which two files does `map_saver_cli` create, and what does each contain?
3. What do `resolution` and `origin` tell you?
4. What happens if `-f` is given a relative path?
5. The tool reports *Failed to spin map subscription*. What do you check?
6. The scout explores more after you save a snapshot. What happens: (A) both the live map and the snapshot may change; (B) `/map` may change and the snapshot stays fixed; (C) only the snapshot changes?
7. Under the documented defaults, what does mid-grey beyond the explored lab walls mean in the saved image?

**Answers.** (1) it records the map at the moment of saving and does not follow later changes; (2) a `.pgm` image of the cells and a `.yaml` file with the metadata; (3) resolution is the cell size in metres, origin is the position of the lower-left pixel in the map frame; (4) the files are written relative to the current directory; (5) that SLAM Toolbox is running and publishing `/map`, the topic name (`-t`), and the QoS/timeout; (6) B: the snapshot records the map at the moment you save it, and keeping a later version requires another save; (7) unknown: the map does not establish that space as free or occupied.

---

## References

- ROS2 Humble documentation: https://docs.ros.org/en/humble/
- SLAM Toolbox repository (README, parameters, launch files): https://github.com/SteveMacenski/slam_toolbox
- Nav2 documentation: https://docs.nav2.org/
- Nav2 map server: https://docs.nav2.org/configuration/packages/configuring-map-server.html
- Nav2 AMCL: https://docs.nav2.org/configuration/packages/configuring-amcl.html
- `teleop_twist_keyboard` package: https://docs.ros.org/en/humble/p/teleop_twist_keyboard/
- REP 105 (coordinate frames for mobile platforms): https://www.ros.org/reps/rep-0105.html

> The links above were not re-checked by the author while preparing this material. Confirm them before publishing.

