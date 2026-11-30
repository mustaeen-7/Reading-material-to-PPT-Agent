# Saving and Managing Maps with map_saver_cli

## Learning objectives

After working through this reading you will be able to:

- explain why a generated map must be saved;
- describe the relationship between the live `/map` topic and the saved map files;
- save a map with `map_saver_cli` and understand its options and the output location;
- identify the generated image (`.pgm`) and metadata (`.yaml`) files;
- explain the purpose of occupancy values, **resolution**, **origin** and the **occupancy thresholds** in the metadata;
- verify that the expected files were created, and organise map files in a sensible directory;
- recognise and fix common map-saving errors.

## Prerequisites and assumptions

- **Ubuntu 22.04 LTS** with **ROS2 Humble** (Desktop).
- **The Module 3 simulation.** The simulator is **Gazebo Classic 11**, the robot is the **`scout`** differential-drive robot, and the code is the **`amr_sim`** package built in the Module 3 materials (workspace `/home/nxtwave/robot_ws/amr_ws` there; use your own path if it differs). In every terminal:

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

- **SLAM Toolbox is still running** and publishing a map on `/map`, from the mapping activity in the previous unit. If you stopped it, repeat that activity first: a map that is no longer being published cannot be saved.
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

## 1. Introduction and motivation

A map built by SLAM Toolbox exists only as long as the node is running; it lives in the node's memory and is published on `/map`. Close the node and the map is gone. To use the map again, for localisation or to compare maps, you must **save** it to files. This unit shows how to save a map, what the saved files contain and how to check them.

## 2. The live `/map` topic and the saved files

```text
 SLAM Toolbox  ──►  /map  (live nav_msgs/msg/OccupancyGrid)  ──►  map_saver_cli  ──►  lab_v1.pgm   (image)
 (running)                                                                      └──►  lab_v1.yaml  (metadata)
```

- The **live map** is a message stream that changes as mapping continues.
- **`map_saver_cli`** is a command-line tool of the Nav2 map server package. It subscribes to the map topic, takes **one snapshot** of the map and writes it to files.
- The saved files are a **snapshot**: they do not update when the live map changes. Save again (with a new name) after further mapping.

## 3. Saving a map

Create the directory first, then save:

```bash
mkdir -p ~/maps/lab
ros2 run nav2_map_server map_saver_cli -f ~/maps/lab/lab_v1
```

- `ros2 run nav2_map_server map_saver_cli` starts the saving tool.
- `-f` gives the **file name prefix** including the directory (without an extension). The tool creates `lab_v1.pgm` and `lab_v1.yaml` in `~/maps/lab/`.
- By default the tool reads the topic named `map`.

Example of the messages (wording differs between versions; this is illustrative):

```text
[INFO] [...] [map_saver]: Saving map from 'map' topic to '/home/<user>/maps/lab/lab_v1' file
[INFO] [...] [map_saver]: Map saved successfully
```

### Command options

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

---

## 4. The saved files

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

### The image file

The `.pgm` file is a greyscale image with one pixel per map cell. In the default mode, **dark pixels are occupied**, **light pixels are free** and **mid-grey pixels are unknown**. You can view it with an image viewer (for example `eog ~/maps/lab/lab_v1.pgm`). The image's **top row is the top of the map**, while the `/map` message stores its **first row at the bottom**; the tools take care of the flip.

### Occupancy values, resolution and size

- Inside ROS the map is an occupancy grid of values `-1` (unknown), `0` (free) up to `100` (occupied). The image stores the same information as grey levels.
- **Resolution** relates the image to real size: a map 200 pixels wide at 0.05 m per pixel is 10 m wide.
- **Origin** places the map: with `origin: [-1.2, -3.6, 0.0]` the lower-left corner of the image is at x = −1.2 m, y = −3.6 m in the `map` frame. The `map` frame's own origin is where the robot started (for the Module 3 `scout`, the spawn pose x = −3.0 m, y = 0.5 m in the Gazebo world), so a world position `(x, y)` appears in the map at about `(x + 3.0, y − 0.5)`.
- **Thresholds** tell a program that loads the map how to turn grey levels back into free, occupied and unknown. Unknown cells may be loaded as free or occupied if the thresholds do not fit the saved grey levels, so the thresholds should be left at the values the saver wrote unless you have a reason to change them (the next unit shows how to check a loaded map).

---

## 5. Verify the saved files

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
- the first line of the `.pgm` is `P5`, and `file` identifies it as a PGM/Netpbm image of the expected size.

### A ROS-free check script

This script (Python, standard library plus `PyYAML`, which ROS2 Humble installs) reads the YAML and the image and prints the size and the proportion of dark, light and mid-grey pixels. Save as `check_map.py`:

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

For a real map of the Module 3 lab, expect an image of roughly 8.2 m × 6.2 m of explored area (about 164 × 124 cells at 0.05 m per cell, plus a border of unknown space), free area inside the walls, grey (unknown) outside, and possibly some "other" pixels along uncertain edges. (These sizes are computed from the lab layout: inner size 8 m × 6 m plus 0.1 m thick walls; they are expectations, not results.) The size reported by the script is that of the whole image, which SLAM Toolbox may have made larger than the explored area.

---

## 6. Organising map files

A little discipline avoids losing or mixing maps:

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
- Do not rename only one of the two files. If you rename the image, edit the `image:` line in the YAML.
- Do not overwrite a good map: save new versions under new names.
- Optionally keep a short text note beside the maps (date, environment, robot, remarks).

## 6A. Code: save, check and install the map

Three small tools turn the manual steps of this unit into a repeatable routine: one saves the map under a new version number, one checks the files, and one copies the map into the package so that the launch files of the next units find it.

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
while [ -e "$dir/${env_name}_v${n}.yaml" ]; do n=$((n + 1)); done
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

```bash
ros2 run amr_sim map_check ~/maps/lab/lab_v1.yaml
```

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
echo "Installed into $dest:"
ls -l "$dest"
echo "Now rebuild:  cd ~/robot_ws/amr_ws && colcon build --packages-select amr_sim && source install/setup.bash"
```

```bash
tools/install_map.sh ~/maps/lab/lab_v1.yaml
cd ~/robot_ws/amr_ws && colcon build --packages-select amr_sim && source install/setup.bash
ls $(ros2 pkg prefix amr_sim)/share/amr_sim/maps
```

What it does: it reads the `image:` line of the YAML, finds that image file, and copies the YAML and the image into `maps/` of the package. After the rebuild, the installed package contains `maps/lab_v1.yaml` and `maps/lab_v1.pgm`, which the launch files of the next units use as their default map.

### Register the program

Add to the `entry_points` of `setup.py`:

```python
            'map_check = amr_sim.map_check:main',
```

**What was tested.** On a computer, with a stand-in for the `ros2` command: `save_map.sh` created `lab_v1`, then `lab_v2` on the second call; `install_map.sh` copied a YAML and its image and refused a missing file; `map_check` ran on the synthetic test image shown in section 5. `map_saver_cli` itself, and the option `-t`, were **not run**; confirm with `ros2 run nav2_map_server map_saver_cli -h`.

---

## 7. Optional: other ways to save from SLAM Toolbox

SLAM Toolbox also offers its own services, for example to save the map image and to **serialize** its internal pose graph so that mapping can later continue from it. These are optional extensions beyond the syllabus, and their exact service names and request fields must be confirmed on your installation (`ros2 service list -t | grep slam_toolbox`). In this module the maps are saved with `map_saver_cli`.

---

## 8. Step-by-step practical activity: save the map from the previous unit

**Purpose.** Save the map built through teleoperation and verify the files.

**Prerequisites.** SLAM Toolbox is running and `/map` shows your completed map in RViz2; `nav2_map_server` is installed.

**Steps**

1. Confirm the live map: `ros2 topic info /map` shows a publisher (`slam_toolbox`); the map in RViz2 looks complete. The simulation and SLAM Toolbox are still running from the previous unit.
2. Create the directory: `mkdir -p ~/maps/lab`
3. Save: `ros2 run nav2_map_server map_saver_cli -f ~/maps/lab/lab_v1`
4. List the files: `ls -l ~/maps/lab/`
5. Read the YAML: `cat ~/maps/lab/lab_v1.yaml`
6. Run the check script (section 5) and compare the map size with the lab (about 8 m × 6 m inside the walls); note the `origin` in the YAML and compare it with the expected corner (about −1.1, −3.6).
7. View the image (`eog` or another viewer). Note: walls dark, free space light, unknown grey.
8. **Prediction:** what would change if you changed `resolution` in the YAML? (Answer: the image size in metres would be wrong; the resolution must match how the image was made.)
9. Now you may stop SLAM Toolbox. Keep the saved files for the next two units.

**Expected observations and verification.** Two files `lab_v1.pgm` and `lab_v1.yaml` exist in `~/maps/lab/`; the YAML names `lab_v1.pgm`; the check script reports a plausible size; the image resembles the explored area.

> **No result is claimed here.** The author has not saved a real map; the example output above is from a synthetic test image.

---

## 9. Troubleshooting

| Symptom | Likely cause | Remedy |
|---|---|---|
| *Failed to spin map subscription* (or the tool times out) | no map is being published, the topic name differs, or a QoS mismatch | check `ros2 topic info /map`; use `-t <topic>`; make sure SLAM Toolbox is still running; retry |
| the tool starts but no files appear | the directory does not exist, or no permission | `mkdir -p` the directory; check permissions |
| files are saved in an unexpected place | a relative path in `-f` is relative to the **current directory** | use a full path such as `~/maps/lab/lab_v1` |
| the saved map is empty or tiny | the map was saved before mapping, or from another topic | map first; check the topic |
| the YAML names a missing image | the image was renamed or moved | keep the files together or fix `image:` |
| unknown regions look free after later loading | thresholds do not fit the saved grey levels | see the next unit; keep the saver's thresholds |
| an older map was overwritten | the same name was reused | use new version names |
| `Package 'nav2_map_server' not found` | not installed | `sudo apt install ros-humble-nav2-map-server` |

If a timeout occurs even though the map is being published, the tool's timeout can often be extended through a parameter (the parameter `save_map_timeout` in recent versions); confirm with `ros2 run nav2_map_server map_saver_cli -h` and the Nav2 documentation.

## 10. Common mistakes

- Closing SLAM Toolbox before saving.
- Saving to a directory that does not exist, or using `~` inside quotation marks (the shell does not expand it there).
- Giving `-f` an extension (it adds `.pgm` and `.yaml` itself).
- Moving only one of the two files.
- Believing the saved map updates by itself.

## 11. Recap

- A live map is lost when SLAM Toolbox stops; `map_saver_cli` saves a **snapshot** of `/map` to files.
- `ros2 run nav2_map_server map_saver_cli -f <path/name>` writes `<name>.pgm` (image) and `<name>.yaml` (metadata); `-t` selects another topic.
- The YAML holds the image name, resolution (m/pixel), origin, mode and thresholds.
- Verify with `ls`, `cat`, a viewer and a check script; keep the two files together and use one directory per environment.

## 12. Knowledge check

1. Why is the saved map called a snapshot?
2. Which two files does `map_saver_cli` create, and what does each contain?
3. What do `resolution` and `origin` tell you?
4. What happens if `-f` is given a relative path?
5. The tool reports *Failed to spin map subscription*. What do you check?

**Answers.** (1) it records the map at the moment of saving and does not follow later changes; (2) a `.pgm` image of the cells and a `.yaml` file with the metadata; (3) resolution is the cell size in metres, origin is the position of the lower-left pixel in the map frame; (4) the files are written relative to the current directory; (5) that SLAM Toolbox is running and publishing `/map`, the topic name (`-t`), and the QoS/timeout.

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

