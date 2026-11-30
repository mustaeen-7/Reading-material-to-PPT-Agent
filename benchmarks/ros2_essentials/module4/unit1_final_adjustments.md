Final adjustments to the APPROVED plan (instructor). Make only these targeted changes; keep everything else,
keep the total at exactly 60 minutes and add no concept beyond the approved Unit 1 scope. Slide numbers are
PLAN numbers.

- Plan 3 -> 4: do not re-explain pose on slide 4. Slide 3's transition and slide 4's opening move from
  "we understand pose" to comparing what information the robot is GIVEN and what it must ESTIMATE.
- Plan 4 -> 5: keep the current transition (an immediate check of localisation).
- Plan 8 (Scan, Pose and Map): a `process` flow whose steps are revealed one at a time; the notes explain
  each stage before the complete feedback loop is shown (loop_back true).
- Plan 11 (From Sensor Hit to Map): make the assumptions visually explicit on the slide: sensor centred on
  the robot, heading 0, sensor axes aligned with the map axes. Keep the verified calculation unchanged.
- Plans 14-15: make the distinction especially clear on the slides: a FRAME is a spatial reference (a
  coordinate system: origin and axes); a TOPIC is a named channel that carries messages. Use the same
  example pairs (odom vs /odom, map vs /map).
- Plans 19-23 (practical): keep the preflight and both fallbacks. The practical must still work as a lesson
  if Gazebo does not start or the frame-tree PDF cannot be generated. Every recording step distinguishes
  "observed on this machine" from "documented expectation".
- Plan 25 (recap): one connected, editable workflow diagram: use the `process` layout with loop_back true
  (sensors observe -> odometry gives a first pose guess -> pose places the scan on the grid (mapping) ->
  comparing later scans with the map refines the pose (localisation) -> SLAM does both while exploring;
  revisits enable loop closure). Short labels and one-line details, no separate cards, no long paragraphs.
- Interactions: replace pair discussions with individual thinking or an instructor question unless talking
  in pairs is genuinely needed; every interaction keeps a purpose, a short time and an expected response.
- Speaker notes (teaching_notes) for every slide: what to explain, what to point at, a simple example where
  useful, the expected answer for any question, a short wrap-up and a natural transition.
