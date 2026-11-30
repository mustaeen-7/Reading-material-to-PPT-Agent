# Cirkit Designer: A Starter Guide

## Welcome to Cirkit Designer

Cirkit Designer is an online platform for designing, simulating and prototyping circuits. It supports a wide range of microcontroller platforms — including Arduino, ESP32, Raspberry Pi and other IoT systems — and runs entirely in your browser, with nothing to install.

This guide walks you through everything you need to build your first working circuit: adding components, wiring them together, writing code for the board, and running a simulation to see it all work.

## Why Cirkit Designer?

- **Faster prototyping with AI.** Use intelligent suggestions for wiring, coding and debugging your circuits, which can noticeably cut down your design time.
- **Real-time circuit testing.** Build and test circuits in a real-time simulation environment, so you can iterate quickly and get immediate feedback.
- **Safe experimentation.** Mistakes won't damage virtual components, so you can explore and test confidently, without risk.
- **Easy collaboration.** Share your circuit with a simple link to get instant feedback or assistance from the community.
- **Unlimited components.** Use as many virtual parts as you need, without worrying about availability or cost.

## Unique Features

- **AI-powered design tools.** Automated suggestions for optimal circuit design and debugging, built into your workflow.
- **Custom parts creator.** Create simulation components for your own projects, and optionally submit them for review for the public library.
- **Extensive component library.** Over 30,000 community-contributed components, ready to use immediately.
- **Integrated Arduino IDE.** Write, compile and debug Arduino code directly within Circuit Designer, powered by the same engine as VS Code.

---

## Creating Your First Circuit With Cirkit Designer

In this tutorial, you will build a simple circuit to blink an LED with an **ESP32-S3**. Along the way, you will practise the three skills you need for every circuit you build in Cirkit Designer:

- Creating a circuit wiring diagram
- Writing code for an ESP32-S3
- Compiling and simulating

Here is the circuit you are about to build:

![The finished circuit: an LED and a resistor wired to an ESP32-S3 board](https://s3.ap-south-1.amazonaws.com/new-assets.ccbp.in/frontend/loading-data/niat_java/niat_coding_questions/m1-guide-01-final-circuit-preview.png)

### Step 1: Creating the Wiring Diagram

To get started, open the Circuit Designer app at **https://app.cirkitdesigner.com** and select **Start From Scratch** to create an empty circuit project.

![The Circuit Designer start screen, with Start From Scratch selected](https://s3.ap-south-1.amazonaws.com/new-assets.ccbp.in/frontend/loading-data/niat_java/niat_coding_questions/m1-guide-02-landing-start-from-scratch.png)

#### Adding Electronic Components

Next, add the following parts to your circuit: an **ESP32-S3**, a red **LED**, and a **Resistor**.

To add a component, search for its name in the components panel on the left, then click and drag it onto the circuit canvas.

![The components panel, with Simulation Parts selected and the ESP32-S3 highlighted](https://s3.ap-south-1.amazonaws.com/new-assets.ccbp.in/frontend/loading-data/niat_java/niat_coding_questions/m1-guide-03-component-search-panel.png)

![Dragging the ESP32-S3 onto the canvas and exploring its Component Properties](https://s3.ap-south-1.amazonaws.com/new-assets.ccbp.in/frontend/loading-data/niat_java/niat_coding_questions/m1-guide-adding-esp32s3-part.gif)

#### Wiring Together the Components

For this circuit to work, you need to connect the LED to the ESP32-S3. You will use **pin 10** to control the LED's on/off state. Place the following wires:

- **Pin 10 on the ESP32-S3** ↔ one end of the resistor
- **The other end of the resistor** ↔ the anode of the LED
- **The cathode of the LED** ↔ a **GND** pin on the ESP32-S3

![Wiring the resistor, LED and ESP32-S3 together on the canvas](https://s3.ap-south-1.amazonaws.com/new-assets.ccbp.in/frontend/loading-data/niat_java/niat_coding_questions/m1-guide-wiring-led-resistor.gif)

#### Changing the Resistance

Double-click the resistor. A **Component Properties** panel opens on the right-hand side of the screen. Edit the **Resistance** value to **20 Ω**.

![Editing the resistor's value to 20 ohms in the Component Properties panel](https://s3.ap-south-1.amazonaws.com/new-assets.ccbp.in/frontend/loading-data/niat_java/niat_coding_questions/m1-guide-setting-resistor-value.gif)

Once you are done wiring, look at the top-middle section of the screen. You will find the tab bar that moves you through the rest of the workflow:

![The Design, Code, Simulate and Upload tabs](https://s3.ap-south-1.amazonaws.com/new-assets.ccbp.in/frontend/loading-data/niat_java/niat_coding_questions/m1-guide-04-design-code-simulate-upload-tabs.png)

### Step 2: Writing the Code

You have been in the **Design** tab so far, building the circuit. Now it's time to write code, so click **Code**. This takes you to the code editor.

![The code editor, showing the default setup()/loop() template and the ESP32-S3 microcontroller selected](https://s3.ap-south-1.amazonaws.com/new-assets.ccbp.in/frontend/loading-data/niat_java/niat_coding_questions/m1-guide-05-code-editor-sketch.png)

Start writing your code. Once you are done, click **Verify** to compile it. If there are any errors, you will see them in the console; if not, you can move on to the Simulation tab.

```cpp
#define LED_PIN 10

void setup() {
  // put your setup code here, to run once:
  pinMode(LED_PIN, OUTPUT);
}

void loop() {
  // put your main code here, to run repeatedly:
  digitalWrite(LED_PIN, HIGH);  // LED ON
  delay(500);
  digitalWrite(LED_PIN, LOW);   // LED OFF
  delay(500);
}
```

### Step 3: Simulating

After verifying your code, switch to the **Simulation** tab.

![The Verify button and the Start Simulation / debug controls](https://s3.ap-south-1.amazonaws.com/new-assets.ccbp.in/frontend/loading-data/niat_java/niat_coding_questions/m1-guide-06-start-simulation-button.png)

Click the **Start Simulation** button, and your circuit will start working — the LED should blink on and off every half second.

![The LED blinking in the running simulation](https://s3.ap-south-1.amazonaws.com/new-assets.ccbp.in/frontend/loading-data/niat_java/niat_coding_questions/m1-guide-led-blink-simulation.gif)

---

That's all you need to know to start using Circuit Designer. All the best!
