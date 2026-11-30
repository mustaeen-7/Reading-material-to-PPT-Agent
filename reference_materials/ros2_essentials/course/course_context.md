# ROS2 Essentials: course context

## Unit sequence (teaching order)


**Module 1**
- Unit 1: Linux Terminal Fundamentals
- Unit 2: ROS2 Development Environment
- Unit 3: ROS2 Nodes and Computation Graph
- Unit 4: Topics, Publishers and Subscribers
- Unit 5: Services, Actions and Parameters
- Unit 6: Custom Messages and Launch Files

**Module 2**
- Unit 1: URDF: Links and the Robot Description
- Unit 2: URDF: Joints and Robot Structure
- Unit 3: XACRO: Reusable Robot Models
- Unit 4: Attaching Sensors to the Robot Model
- Unit 5: Coordinate Frames, Transforms and Orientation
- Unit 6: TF2 Transform Tree and RViz2

**Module 3**
- Unit 1: Gazebo Architecture, Worlds and Models
- Unit 2: Building a Custom SDF World
- Unit 3: Spawning a URDF Robot in Gazebo
- Unit 4: Differential-Drive Control and Odometry
- Unit 5: LiDAR, IMU and RGB-D Camera Sensor Plugins
- Unit 6: ROS2 Sensor Topics and Data Verification

**Module 4**
- Unit 1: SLAM Problem and Mapping Concepts
- Unit 2: Running SLAM Toolbox
- Unit 3: Teleoperation for Map Building
- Unit 4: Saving and Loading Maps
- Unit 5: Interpreting /map and /scan Topics
- Unit 6: Mapping Quality and Localisation Diagnosis

**Module 5**
- Unit 1: Autonomous Navigation and Nav2 Overview
- Unit 2: Nav2 Costmaps
- Unit 3: Planner Server and Path Planning
- Unit 4: Controller Server and Motion Execution
- Unit 5: Sending Navigation Goals
- Unit 6: Waypoint Navigation and Integrated System

## Course description and module outcomes (from the course brochure)

ROS2 ESSENTIALS
Build a strong foundation in the Robot Operating System 2 and the
professional robotics development environment. Work with Linux, the ROS2 computation graph, URDF and XACRO robot models, Gazebo simulation, SLAM and Nav2 autonomous navigation, and deploy a complete autonomous robot in simulation.
Linux & ROS2 Foundations
Build fluency in the Linux terminal and the ROS2 development environment, the professional foundation of robotics software engineering. Set up Ubuntu 22.04, install ROS2 Humble, and create your first workspace and packages.
Linux for Robotics
Terminal Orientation	 Ubuntu 22.04 LTS Setup	 Filesystem Navigation
File Permissions & Ownership
chmod, chown, sudo	 pwd, ls, cd, mkdir
ROS2 Development Environment
Why ROS2	 Installing ROS2 Humble	  Workspace Anatomy
src, build, install, log	 Python Packages
ROS2 Communication
Understand the ROS2 computation graph and how nodes talk to each other. Write publishers and subscribers, define custom messages, build services and actions, and bring up whole systems with launch files.
odes & Graph
Nodes	 rqt_graph	 Computation Graph
Topics
Publisher	 Subscriber	  Custom Messages (.msg)
Build & Use Messages
Services & Actions
Services	 Request / Response	 Actions
Goal, Feedback, Result
Parameters & Launch Files
Robot Modelling
Describe a robot's physical structure in URDF and XACRO, attach sensors, and visualise it in RViz2. Learn the mathematics of coordinate frames and motion, and how TF2 keeps every part of the robot in the right place.
URDF & XACRO
Robot Motion Math
Coordinate Transforms	 Forward Kinematics	 Orientation Representations
RViz2 & TF2
Robot Model Display	 TF2 Transform Tree	 map → odom → base_link
Sensor Frames
Gazebo Simulation
Bring your robot to life in Gazebo. Build custom worlds, spawn your URDF robot, configure the drive and sensor plugins, and check that simulated sensor data is flowing correctly into the ROS2 graph.
Gazebo Architecture
Worlds	 Models	 Plugins
ROS2 Bridge
Custom Worlds
SDF World Files	 Static Obstacles	 Navigable Spaces
Spawning a URDF Robot
Robot Plugins
SLAM & Mapping
Let the robot build its own map. Run SLAM Toolbox, drive the robot to map an environment, save and reload the result, and learn to judge the quality of a map and localise within it.
SLAM Toolbox
The SLAM Problem	 Running SLAM Toolbox	 Mapping by Teleoperation
Saving & Loading Maps
map_saver_cli	 map_server	  Loading a Saved Map
Map Quality & Localisation
Interpreting /map	 Interpreting /scan	 Diagnosing Mapping Quality
AMCL-style Localisation
Autonomous avigation
Make the robot drive itself. Understand how the Nav2 stack is put together, tune its costmaps and planners, and send navigation goals, including a full route of waypoints.
av2 Architecture
Stack Overview	 Planner Server	 Controller Server
Costmaps
Costmap Basics	 Planner Configuration	 Controller Configuration
avigation Goals
Sending Goals	 Waypoint Navigation
Course Project
Autonomous Waypoint avigation Robot
Model a differential-drive robot with LiDAR, IMU and camera, simulate it in a custom Gazebo world, map the space with SLAM Toolbox, and deploy it to navigate a route of waypoints with Nav2.
Tools
Ubuntu 22.04 LTS	 ROS2 Humble
Python	 rqt_graph
URDF / XACRO	 RViz2
TF2	 Gazebo
SLAM Toolbox	 Nav2
Declare & Get Parameters | Set Parameters | Parameter Callbacks
Python Launch Files
Multi-node Bringup | Launch Arguments | Conditions
Links
Continuous Joints | Fixed Joints Prismatic Joints | Revolute Joints XACRO
Sensor Plugins
LiDAR | Camera | IMU
Differential-drive Plugin | cmd_vel In | odom Out
Simulated Sensors | 
LiDAR
Sensor Topics | IMU
Data Quality Checks | RGB-D Camera
