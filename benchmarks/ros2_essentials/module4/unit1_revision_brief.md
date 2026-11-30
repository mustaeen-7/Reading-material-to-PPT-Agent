Unit-specific revision brief: ROS2 Essentials, Module 4, Unit 1 (instructor requirements)

Treat the presentation as one connected 60-minute teaching journey. Apply the whole-deck review findings and these
unit-specific requirements. Slide numbers below are DECK numbers (deck slide = plan slide + 2).

Title and framing
- Presentation title: "Understanding SLAM". No slide title may frame a concept as a problem or failure (avoid e.g.
  "Understanding the SLAM Problem", "Why Robots Fail", "The Problem with Odometry"). Technical terms such as drift,
  error and loop closure are fine and are explained constructively.

Opening sequence (deck slides 4-6)
- Deck slide 4 keeps the title "A Wall Two Metres Ahead": the LiDAR measures a wall two metres ahead; the question is
  what else the robot needs to place it on a map (where it is and which way it faces).
- Deck slide 5 keeps the title "The Robot's Pose: Position and Direction": pose = position (x, y) + orientation
  (theta); the same reading lands somewhere else when the robot moves or turns; the pose is expressed in a frame.
- Deck slide 6 is titled "Three Ways to Understand a Robot's World" and opens with this connection (spoken and/or as
  the lead): "We now know that a robot needs its pose to understand where its sensor measurements belong. But how does
  a robot obtain this information? And how does it build a map while moving through an unfamiliar environment? These
  questions lead us to three important robotics capabilities." It then explains mapping (pose known, build the map),
  localisation (map known, estimate the pose) and SLAM (neither known, estimate both together) using ONE consistent
  robot-and-environment example (the scout robot in the Module 3 lab).
- The transition from deck slide 6 to deck slide 7 must follow naturally from what slide 6 established.

Explanations
- Do not assume students remember coordinate frames, odometry, occupancy grids, LiDAR scans or transforms: briefly
  reactivate what earlier modules covered (Module 2: frames and TF2, map -> odom -> base_link; Module 3: odometry,
  LiDAR /scan, sensor topics) before building on it.

Practical (Guided ROS2 sensor-pipeline inspection)
- State the prerequisites explicitly on the slide and in the notes (see the session's practical prerequisites) and
  give the instructor-led fallback. Keep commands documented in the reading separate from expected observations to
  verify locally and from illustrative output. Never claim the commands were run.

Recap
- The final recap connects the ideas rather than listing them: sensors observe the environment; the pose tells the
  robot where those observations belong; mapping builds a representation of the environment; localisation estimates
  the robot's position within a known map; SLAM combines both while the robot explores; odometry, sensor measurements
  and loop closure all contribute to the estimate.

Constraints
- The total stays exactly 60 minutes (individual timings may change). Do not add content from later units (SLAM
  Toolbox usage, saving/loading maps, AMCL, Nav2).
