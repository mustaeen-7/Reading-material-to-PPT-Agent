# Programming Your First Microcontroller: ESP32-S3 and Circuit Designer

## From Understanding a Microcontroller to Programming One

In the previous reading, you learned what a microcontroller is: a small computer on a chip, with a processor, memory and peripherals, whose **GPIO pins** connect software to the electrical world. You saw a short program that read a button and lit an LED, but it was only a sketch. It contained placeholders where real pin names should be, and there was no board to run it on.

This reading closes that gap. By the end of it, you will have built a real ESP32-S3 circuit in a browser-based simulator, written and run a program on it, watched it print a message, wired an LED and made a pin switch it on and off, changed the program and observed the behaviour change, and worked out what to do when something does not work.

The path we will follow is:

```text
Microcontroller → ESP32-S3 board → Pins → Firmware → Circuit Designer (IDE) → First program → Modify → Observe → Debug
```

We start with the hardware, because you cannot program something you cannot identify. Then we look at the software that lets you program it, and at how your code actually reaches the chip. Finally, we put everything together in a few small programs, built and run in **Circuit Designer**.

### What You Will Be Able to Do After This Reading

- Identify the ESP32-S3 as the microcontroller platform used in this course, and explain the role of a development board.
- Identify the main features of your board and describe the purpose of its important pins at a high level.
- Explain what firmware is, and how CircuitPython and Arduino C/C++ are two different ways of writing the program that runs on top of it.
- Describe how Circuit Designer, your code, the simulated board and the simulated hardware relate to one another.
- Explain the `setup()` / `loop()` structure that every Arduino C/C++ program follows, and use `Serial` to see what your program is doing.
- Write and run a basic Arduino C/C++ program in Circuit Designer, modify it and observe the change.
- Build and run a simple LED-blink circuit in Circuit Designer, and trace the signal from your code to the LED.
- Troubleshoot common first-run problems in a systematic order.

> **How to read the labels in this material.** As before:
> - **Teaching model** — a simplification that is useful for thinking but not the full truth.
> - **Example values** — numbers chosen to make a calculation clear. Real parts vary, and the datasheet or documentation of your actual board always wins.
> - **Assumption** — something this reading assumes because it depends on your specific hardware or course setup.

> **Assumptions about your setup.**
> - **Board.** Development boards built around the ESP32-S3 differ from one another. Where this reading needs a concrete example of a real board, it uses Espressif's **ESP32-S3-DevKitC-1**, whose documentation is public. Circuit Designer's own ESP32-S3 simulation model is what you will actually wire and program in this reading.
> - **Editor.** This course uses **Circuit Designer**, a browser-based circuit design and simulation tool, for all the hands-on work in this reading. You do not need to install anything.
> - **Language.** The hands-on programs in this reading are written in **Arduino C/C++**, which is the language Circuit Designer's ESP32-S3 simulation uses. You will also meet **CircuitPython** conceptually in this reading — it is the language used on real hardware elsewhere in this course — but you will not write CircuitPython code here.
> - **Pin numbers.** Because you are working in a simulator rather than an unlabelled real board, this reading gives you a concrete pin to wire to. On real hardware, you would instead discover the right pin name using your board's own documentation.

> **A note on CircuitPython.** This course also uses CircuitPython, Python for microcontrollers, on real hardware elsewhere. CircuitPython and Arduino C/C++ are two different *languages* for writing the same kind of program, on the same ESP32-S3 chip, using the same GPIO pins and the same underlying ideas: firmware, a program that runs continuously, reading inputs and driving outputs. Only the syntax differs. This reading introduces CircuitPython conceptually, so that the two feel like dialects of the same idea rather than unrelated tools, and then does all of its hands-on work in Arduino C/C++ through Circuit Designer.

---

# The ESP32-S3 Board

## From a Chip to a Development Board

### The ESP32-S3 in an IoT System

The microcontroller you will use throughout this course is the **ESP32-S3**, made by Espressif Systems. In terms of the loop you know so well, it fills the middle box:

```text
Sensor  ──►  ESP32-S3  ──►  Actuator
```

Inside, according to Espressif's documentation, it has a dual-core processor running at up to 240 MHz, 512 KB of on-chip SRAM, 45 programmable GPIOs and a range of peripherals. It also has built-in Wi-Fi and Bluetooth Low Energy. In an IoT system, this means one chip can take on the **Compute** role and also the **Communicate** stage of the journey. For now, we focus on the first: reading inputs, running a program and driving outputs. Communication comes later in the course.

![The ESP32-S3 development board, with its chip, GPIO pin headers and USB connection labelled](https://s3.ap-south-1.amazonaws.com/new-assets.ccbp.in/frontend/loading-data/niat_testing_1/niat_coding_questions/m1-rm3-01-meet-esp32s3.png)

### Chip, Module and Development Board

The ESP32-S3 is a small silicon chip, and you cannot easily wire anything to it directly. In practice, you will meet it in three forms, and knowing which is which avoids a lot of confusion:

```text
┌──────────────────────────── Development board ────────────────────────────┐
│                                                                           │
│   USB connection(s)     Power regulator      Buttons     LED(s)   Pin      │
│                                                                   headers │
│          ┌──────────────── Module ────────────────┐                       │
│          │  ESP32-S3 chip + flash memory + antenna │                       │
│          └─────────────────────────────────────────┘                       │
└───────────────────────────────────────────────────────────────────────────┘
```

- The **chip** is the ESP32-S3 itself: a bare silicon package, the actual microcontroller, very small and delicate, and hard to use directly.
- A **module** is the chip mounted with the parts it needs to operate, such as flash memory for storing programs and an antenna for Wi-Fi and Bluetooth, on a small board. Espressif's ESP32-S3-WROOM-1 is an example.
- A **development board** takes a module and adds everything you need to *use* it: a USB connection to a computer, a circuit that converts the 5 V from USB into the 3.3 V the chip needs, buttons for resetting and starting up, an indicator light or two and **pin headers**, rows of pins that bring the chip's connections out to where you can plug in jumper wires or a breadboard.

Why does a development board exist? Because the bare chip is tiny and has no convenient way to power it or load programs onto it. A development board turns it into something a student can plug in — in simulation or in real life — and program in minutes.

> **Assumption.** In the example board used in this reading, Espressif's ESP32-S3-DevKitC-1, the board carries an ESP32-S3 module and brings most of the module's I/O pins out to pin headers on both sides, so it can be used with jumper wires or plugged into a breadboard. Circuit Designer's simulated ESP32-S3 board follows the same general shape. Boards from other makers follow the same general idea, but their layouts differ.

![Side by side: the bare ESP32-S3 chip, the module built around it, and a complete development board](https://s3.ap-south-1.amazonaws.com/new-assets.ccbp.in/frontend/loading-data/niat_testing_1/niat_coding_questions/m1-rm3-02-chip-module-dev-board.png)

### Getting to Know Your Board

Whether you are holding a real board or looking at Circuit Designer's model of one, nearly every ESP32-S3 development board has the same kinds of features, even if they are in different places:

| Feature | What it does | What to check on your board |
|---|---|---|
| **USB connector(s)** | Powers the board and connects it to your computer for programming and communication | How many USB connectors are there, and how are they labelled? |
| **Power indicator LED** | Lights up when the board is powered | Does it light when you plug the board in? |
| **BOOT button** | Used, together with RESET, to put the chip into a special mode for loading firmware | Where is it, and what is it labelled? |
| **RESET (or EN) button** | Restarts the chip | Where is it? |
| **Pin headers** | Bring the chip's pins out for wiring | Are the pins labelled? Which rows are power, ground and GPIO? |
| **On-board LED(s)** | Indicators driven by the chip | Does your board have one? Is it a plain LED or a special type? |
| **The module and antenna** | The chip, its memory and its wireless antenna | Keep the antenna area clear of metal and wires |

A few facts about the example board, from Espressif's documentation, illustrate what to look for:

- It has **two USB Type-C connectors**: one connected to a USB-to-UART bridge chip (Espressif calls it the "USB-to-UART port") and one connected to the ESP32-S3's own **native USB** interface (the "ESP32-S3 USB port"). Espressif's documentation describes both as able to power the board.
- Holding **BOOT** and then pressing **RESET** starts the firmware download mode.
- It has an **addressable RGB LED**, driven from a single pin. Which pin depends on the board revision: Espressif states that the initial revision uses GPIO48 and version 1.1 uses GPIO38.

That last point is a good example of why board documentation matters. The pin that drives the on-board LED is different on two versions of the same board. It is also a warning that an "addressable" LED is not a simple LED you can switch on with a plain HIGH or LOW. It needs special handling, which we leave for later. That is why the LED experiment in this reading uses an external LED with a resistor, which you already know how to wire.

## Pins: The Board's Connection to the Physical World

In the previous reading, you learned that GPIO pins are where software meets the electrical world. Now you have a board — simulated, in this reading — with actual pins in front of you. Let us sort them.

### Kinds of Pins

Not all pins on the header do the same job. At a beginner level, you can sort them into a few groups:

| Kind of pin | What it does | Typical labels |
|---|---|---|
| **Power output pins** | Provide a supply voltage you can use to power small components | 3V3 (3.3 V), 5V |
| **Ground pins** | The common reference (0 V) for all voltages, to which every circuit must return | GND, G |
| **GPIO pins** | Pins your program can set as inputs or outputs | Numbers or names such as IO followed by a number, depending on the board |
| **Control pins** | Reset or enable the chip | EN, RST |
| **Special-purpose pins** | Used by the chip for internal jobs such as USB, memory or start-up configuration | Varies by board; the pinout diagram flags them |

Some of these are worth a closer look.

- **Power pins.** The 3V3 pin provides 3.3 V, the voltage the chip and its signals run on. Espressif describes the board as powered either through its USB connector(s), or through the 5V and GND pins, or through the 3V3 and GND pins, and these ways are alternatives to each other. Connecting several power sources at once is a mistake. Everything you learned about safety and polarity applies to these pins.
- **Ground pins.** There are usually several. They are all the same electrical point, and any of them can be used as the return path of your circuits. Recall that the load and the microcontroller must share a ground.
- **GPIO pins.** These are the pins you will program. Remember the logic-level rule from before: the chip works with **3.3 V** signals, so never connect a 5 V signal to a GPIO pin without checking that it is safe.
- **Special-purpose pins.** Some pins have jobs that are fixed or that are used when the chip starts up. On the ESP32-S3, for example, Espressif's design documentation refers to **strapping pins**, whose voltage levels at start-up help configure the chip. Others may be connected to on-board parts, used for the chip's native USB connection, or wired to the module's internal memory on some board variants.

> **Teaching model.** For a beginner, the rule is simple: **treat a pin as free for your experiments only if your board's documentation shows it as a general-purpose pin with no special role.** Pins marked for USB, start-up configuration, on-board features or memory should be left alone until you know why you need them.

![The ESP32-S3-DevKitC-1 pinout, with power, ground, GPIO and special-function pins colour-coded](https://s3.ap-south-1.amazonaws.com/new-assets.ccbp.in/frontend/loading-data/niat_testing_1/niat_coding_questions/m1-rm3-03-esp32s3-pinout.png)

### Three Names for the Same Pin

One more thing tends to confuse beginners. The same physical pin can be referred to in **three different ways**:

1. **The label printed on the board** (the silkscreen next to the pin) — for example, `IO10`.
2. **The chip's GPIO number**, as used in the chip's datasheet — for example, `GPIO10`.
3. **The name your programming environment uses in code.** In Circuit Designer and Arduino C/C++, this is usually just the plain pin number, such as `10`. On real hardware running CircuitPython, it would instead be a name from CircuitPython's own `board` module for that specific board, which is not always identical to the silkscreen label.

These are related but not always identical, and the exact mapping depends on the board. This is why you should not copy a pin name or number from a tutorial written for a different board without checking it against your own board's documentation.

### Choosing a Pin

When you choose a pin for an experiment, work through this short checklist:

1. Look at your board's **pinout diagram**. Choose a pin that is a plain general-purpose pin with no special function marked on it.
2. Avoid the pins used for USB, start-up configuration, on-board LEDs and buttons, and internal memory.
3. Note the **nearest ground pin**, so the return wire is short.

For the hands-on work in this reading, Circuit Designer removes some of this guesswork by telling you exactly which pin to wire to — you will use **pin 10**. On real hardware, or when you design your own circuit later in the course, come back to this checklist.

---

# Firmware, Languages and Circuit Designer: How Code Reaches the Board

## Firmware and Your Program

Your board can do nothing on its own until it has software inside it. There is a distinction that beginners often miss, and it makes everything else in this reading easier to understand.

**Firmware** is software that is stored permanently in the microcontroller's flash memory and runs directly on the hardware. It is what starts running when the chip is powered on, and it provides the basic behaviour of the device — the foundation that your own program runs on top of.

**Your program** is the instructions you write — in Python, in C/C++, or in another supported language — to make the board do something specific, such as blink an LED. It runs on top of the firmware, and you edit, upload and run it far more often than you ever touch the firmware itself.

```text
┌───────────────────────────────────────┐
│  YOUR PROGRAM                         │   you write and change this often
├───────────────────────────────────────┤
│  FIRMWARE                             │   the foundation; changes rarely
│  (interpreter or runtime support)     │
├───────────────────────────────────────┤
│  ESP32-S3 HARDWARE                    │   processor, memory, GPIO pins
└───────────────────────────────────────┘
```

Here is the whole journey a program takes, from the moment you write it to the moment it controls real hardware:

```text
Your Program  ──write──►  Programming Environment  ──compile & upload──►  Microcontroller  ──GPIO──►  Electrical Hardware
```

You write code in an editor. The programming environment (Circuit Designer, in this reading) converts it and sends it to the microcontroller. The ESP32-S3 stores and runs it. The GPIO pins then send electrical signals that control sensors, LEDs, buzzers and other hardware.

![How a program reaches the microcontroller: write, compile and upload, run, and control hardware through GPIO](https://s3.ap-south-1.amazonaws.com/new-assets.ccbp.in/frontend/loading-data/niat_testing_1/niat_coding_questions/m1-rm3-04-program-reaches-microcontroller.png)

## Two Languages, One Chip: CircuitPython and Arduino C/C++

There is more than one way to write the program that sits on top of the firmware. This course uses two, on the same ESP32-S3 chip:

- **CircuitPython** turns the board into something that reads and runs Python programs directly, without a separate compile step. You write Python, save it, and the board runs it immediately. This is the language used for real-hardware work elsewhere in this course.
- **Arduino C/C++** is a compiled language: you write code, a compiler turns it into machine instructions, and those are uploaded to the board before it runs. This is the language Circuit Designer's ESP32-S3 simulation uses, and the one this reading's hands-on work is built around.

```text
CircuitPython                              Arduino C/C++
import board                               void setup() {
import digitalio                             pinMode(2, OUTPUT);
led = digitalio.DigitalInOut(board.LED)    }
                                            void loop() {
                                              digitalWrite(2, HIGH);
                                            }
          \                                      /
           \____________  ESP32-S3  ____________/
                   Same GPIO pins, same concepts
```

Both languages end up doing the same job — reading inputs, running a loop and driving outputs through GPIO — on the same chip, often with the same external components. Only the syntax changes. If you already feel comfortable with CircuitPython from elsewhere in this course, you are not starting from zero here: `pinMode` is doing the same conceptual job as setting `digitalio.Direction.OUTPUT`, and `digitalWrite` is doing the same job as setting `.value`.

![Side-by-side comparison of CircuitPython and Arduino C/C++ code, both controlling the same ESP32-S3 GPIO pins](https://s3.ap-south-1.amazonaws.com/new-assets.ccbp.in/frontend/loading-data/niat_testing_1/niat_coding_questions/m1-rm3-05-circuitpython-vs-arduino.png)

## Meet Circuit Designer

**Circuit Designer** (also known by its web address, Cirkit Designer) is the online platform this course uses for designing, simulating and programming circuits. It runs entirely in your browser at **https://app.cirkitdesigner.com/** — nothing to install — and supports a wide range of microcontroller platforms, including the ESP32-S3, alongside thousands of components.

Inside Circuit Designer, you:

- **Drag and drop components** onto a canvas — your ESP32-S3, LEDs, resistors, sensors and more — from a searchable parts panel.
- **Wire them together**, the same way you would with jumper wires on a real breadboard.
- **Write code** for the microcontroller, in an integrated editor built on the same engine as VS Code.
- **Simulate** the whole circuit, watching LEDs light, consoles print and components respond, without risking any real hardware.



Circuit Designer organises a project into four tabs, which you will use in order for every hands-on activity in this reading:

```text
  Design  →  Code  →  Simulate  →  Upload
```

- **Design** is where you place and wire components — this is where you build the circuit you want.
- **Code** is where you write the program that will run on the simulated board.
- **Simulate** is where you run the circuit and program together and watch what happens.
- **Upload** is for sending a finished program to a real board, which is outside the scope of this reading.

## Every Program Has a Rhythm: setup() and loop()

An Arduino C/C++ program is built around two functions that every sketch defines, and the environment calls automatically:

```cpp
void setup() {
  // runs once
}

void loop() {
  // runs again and again
}
```

- **`setup()` runs once**, right after the board starts. This is where you initialise settings, configure pins and set things up — the equivalent of the code CircuitPython runs once at the top of `code.py`, before entering `while True:`.
- **`loop()` runs again and again**, forever, for as long as the board is powered. This is where your main logic lives: executing statements, repeating, responding to inputs — the equivalent of the body of CircuitPython's `while True:` loop.

```text
setup()  (run once)  ──►  loop()  (repeat forever)  ──┐
   ▲                                                   │
   └───────────────────────────────────────────────────┘
```

Every Arduino C/C++ sketch you write in this course, starting with the two below, follows this same rhythm.

## Give Your Board a Voice: Serial Communication

Just as CircuitPython's `print()` sends text to a serial console you can watch, Arduino C/C++ has its own way of talking back to you: the **`Serial`** object.

```cpp
void setup() {
  Serial.begin(115200);
  // start of communication
}
```

- **`Serial.begin(115200)`** starts serial communication between the board and your computer (or, in Circuit Designer, between the simulated board and the Simulation Console) over USB.
- **`115200`** is the **baud rate**: the communication speed, measured in bits per second. Both ends of a serial connection need to agree on the same baud rate, or the output looks like garbled characters. `115200` is a common default and the one this course uses.

Once serial communication is started, `Serial.println(...)` sends a line of text to the console — the Arduino C/C++ equivalent of CircuitPython's `print(...)`. You will use exactly this in your first program, next.

---

# Your First Program: Hello Hardware!!

Now you put the pieces together. This first program needs no external components at all, so you can check the whole chain — writing code, running it, seeing output — before adding any wiring.

1. **Open Circuit Designer.** Go to `https://app.cirkitdesigner.com/` in your browser and sign in.
2. **Start from scratch.** Choose **Start From Scratch** to create a new, empty circuit project.
3. **Add an ESP32-S3.** Search for **ESP32-S3** in the components panel, and drag it onto the canvas. This is the only component you need for this first program.
4. **Switch to the Code tab.** From the **Design** tab, click **Code** to open the editor.
5. **Write the following code**, replacing the default template:

```cpp
void setup() {
  Serial.begin(115200);
  Serial.println("Hello Hardware!");
}

void loop() {

}
```

Here is what each line does:

- `Serial.begin(115200)` opens the serial connection at 115200 baud, as described above.
- `Serial.println("Hello Hardware!")` sends the text `Hello Hardware!` to the console, followed by a line break, once — because it is inside `setup()`.
- `loop()` is left empty. The program has nothing to repeat; it only needed to say hello once.

6. **Verify your code.** Click the **Verify** button to compile your program and check it for errors. If there is a mistake, Circuit Designer shows it in the console — more on reading these messages later in this reading.
7. **Switch to the Simulate tab**, and click the green **Start Simulation** button (▶).
8. **Observe the Simulation Console.** You should see your string printed:

```text
Hello Hardware
```

Nothing about this is magic: it is the same chain you just read about. You wrote code, Circuit Designer compiled and sent it to the simulated ESP32-S3, the chip ran it, and `Serial.println` sent the result back over the (simulated) serial connection to the console you are watching.

---

# LED Blinking: Making a Pin Do Something

Hello Hardware proved the chain works. Now we connect it to the physical world, using the GPIO ideas from the previous reading: a program sets a pin HIGH or LOW, and an LED circuit responds.

## Building the Circuit

You already know this circuit shape: a GPIO pin drives current through a resistor and an LED to ground.

```text
    GPIO pin ──[ Resistor ]──►|── GND pin
                              LED
                       (anode)   (cathode)
```

1. **Add the parts.** In the **Design** tab, search for and drag onto the canvas: an **LED** and a **Resistor**, alongside your existing ESP32-S3.
2. **Wire them together.** Place the following connections:
   - **Pin 10 on the ESP32-S3** ↔ one end of the resistor.
   - The **other end of the resistor** ↔ the **anode** of the LED.
   - The **cathode** of the LED ↔ a **GND** pin on the ESP32-S3.
3. **Set the resistor value.** Double-click the resistor. A **Component Properties** panel opens on the right. Set **Resistance** to **20 Ω**.

![The wired circuit: pin 10 on the ESP32-S3, through a 20 ohm resistor, to an LED, returning to GND](https://s3.ap-south-1.amazonaws.com/new-assets.ccbp.in/frontend/loading-data/niat_java/niat_coding_questions/m1-rm3-07-led-circuit-wired.png)

> **Example values.** 20 Ω is noticeably lower than the 220–330 Ω you would typically choose for a real LED, following the current-limiting calculation from the previous reading — at 3.3 V and a ~2.0 V LED forward voltage, 20 Ω would in reality push a current well above what most small LEDs are rated for. It works safely here because Circuit Designer's simulation uses it as a teaching default and nothing is actually at risk of burning out. If you build this circuit on real hardware later in the course, use a resistor in the 220–330 Ω range instead, and calculate the current as you learned before.

## Writing the Code

4. **Switch to the Code tab.** Replace the template with:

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

Here is how each part connects to the hardware:

- `#define LED_PIN 10` gives the name `LED_PIN` to the number `10`, so the rest of the program can refer to the pin by a readable name instead of a bare number — the Arduino C/C++ equivalent of writing `LED_PIN = board.CHOSEN_PIN` in CircuitPython.
- `pinMode(LED_PIN, OUTPUT)`, in `setup()`, tells the chip that this pin will *drive* a signal rather than read one — the same "GPIO as output" idea as setting `digitalio.Direction.OUTPUT` in CircuitPython, just written as a function call.
- `digitalWrite(LED_PIN, HIGH)` sets the pin HIGH, about 3.3 V, so current flows through the resistor and LED and it lights — the same effect as setting `led.value = True`.
- `delay(500)` pauses for 500 milliseconds, half a second — the same pause you would write as `time.sleep(0.5)` in CircuitPython.
- `digitalWrite(LED_PIN, LOW)` sets the pin LOW, about 0 V, and the current stops.

Because `loop()` repeats forever, this on-half-second, off-half-second pattern continues indefinitely once the simulation starts.

5. **Verify your code** by clicking **Verify**.
6. **Switch to the Simulate tab**, and click **Start Simulation**.

![The LED blinking in the Circuit Designer simulation, driven by the digitalWrite/delay loop](https://s3.ap-south-1.amazonaws.com/new-assets.ccbp.in/frontend/loading-data/niat_java/niat_coding_questions/m1-rm3-led-blink-simulation.gif)

## What Actually Happened?

With the simulation running, you should see the LED blink on and off every half second. This is a chain of cause and effect, the same kind you traced in the previous reading:

```text
Program → ESP32-S3 → GPIO HIGH/LOW → Electrical signal → LED ON/OFF
```

![The full signal path: your program running on the ESP32-S3 sets a GPIO pin HIGH or LOW, which becomes an electrical signal that switches the LED on and off](https://s3.ap-south-1.amazonaws.com/new-assets.ccbp.in/frontend/loading-data/niat_testing_1/niat_coding_questions/m1-rm3-08-signal-path-what-happened.png)

Read it as a chain: your `digitalWrite()` call becomes an instruction the ESP32-S3 carries out, which sets the GPIO pin HIGH or LOW, which is an electrical signal, which drives current through the resistor and LED, which the LED turns into light.

## Modify and Observe

Now change the program and see how the behaviour changes. As always, predict first.

- Make the LED stay on for 2 seconds and off for 0.2 seconds.
- Make it blink twice quickly, then pause for a second, and repeat.
- Remove the `Serial.println` call from Hello Hardware's program and re-run it. Does anything print? What does that tell you about where `Serial.println` has to live to run at all?
- What happens if you make both `delay()` calls very short, such as `delay(1)`? What do you see, and why do you think that happens?

**Try it: predict, then verify.** Before you click **Start Simulation** after a change, write down what you expect to see. Then run it. If your prediction was wrong, that is useful information — it means your mental model of `setup()`, `loop()` or the pin values needs adjusting, and that is exactly what this exercise is for.

---

# When Something Does Not Work

Every engineer's first attempt at a new platform includes failures. That is normal, and learning to diagnose them is a skill worth as much as writing the code. The habits from earlier still apply: **Predict → Measure → Explain**, and working in a fixed order from the most likely, easiest-to-check cause to the least.

## A Troubleshooting Order for Circuit Designer

```text
Browser & account ─► Components placed ─► Wiring ─► Code verifies ─► Simulation starts ─► Expected behaviour
```

For circuit problems, the general method is **Observe → Isolate → Measure → Hypothesize → Test → Fix → Verify**. Observe exactly what you see. Isolate which link of the chain the problem is in. Check to find out. Form a hypothesis, test it with one change, fix and confirm that it worked.

## Common First-Run Problems

| What you observe | Likely causes | What to check |
|---|---|---|
| **Verify fails with an error** | A typo, a missing semicolon or brace, a misspelt function or pin name | Read the error message (see below) and fix the line it points to. |
| **Simulation will not start** | Code was changed after the last Verify, a component is not fully wired | Verify again after any code change. Check every wire has both ends connected — a half-connected wire shows as a loose end on the canvas. |
| **Nothing prints to the Simulation Console** | `Serial.begin()` missing or never called, `Serial.println` is inside a part of the program that never runs | Confirm `Serial.begin(115200)` is the first line of `setup()`. Check whether your `Serial.println` is in `setup()` (runs once) or `loop()` (runs repeatedly). |
| **LED does not light** | Wrong pin number in code vs. wiring, LED wired backwards, resistor or ground wire missing or loose, resistance set incorrectly | Check that `LED_PIN` in your code matches the pin you wired to. Check the LED's anode/cathode orientation and that the resistor and ground wires are both connected. |
| **LED is always on, or always off** | `digitalWrite` logic reversed, `delay` values swapped, `loop()` body commented out | Re-read your `loop()` line by line against what you expect each `digitalWrite`/`delay` pair to do. |
| **Program behaves correctly but slower or faster than expected** | `delay()` values not what you think, confusing milliseconds with seconds | Remember `delay()` takes **milliseconds**: `500` is half a second, not 500 seconds. |

## Reading a Verify Error

When Circuit Designer's compiler finds a problem in your code, it reports an error referencing a line number and a short description. The key rule is: **read the message, then look just above the line it names** — a missing semicolon or brace on one line often causes the *next* line to be flagged.

Typical first-day mistakes and what they look like:

- **A missing semicolon** — a line such as `pinMode(LED_PIN, OUTPUT)` without a trailing `;` — produces an error pointing at the line *after* it, because the compiler was still expecting the first statement to end.
- **A misspelt function name** — `digitalwrite` instead of `digitalWrite`, for example — produces an error saying the name was not recognised, since C/C++ is case-sensitive.
- **Mismatched braces** — a `{` with no matching `}`, or the reverse — produces an error about an unexpected end of file or an unmatched brace, often far from where the real mistake is. Count your opening and closing braces for `setup()` and `loop()` if this happens.

> **Assumption.** The precise wording of compiler messages can vary, but the structure — a line number and a description of what the compiler expected versus what it found — stays the same.

## Debugging Step by Step

Suppose the LED does not blink. Work through the chain in order, and stop as soon as you find the break:

1. **Does the code verify without errors?** Fix any compiler errors first; nothing downstream can work until it does.
2. **Does the simulation start at all?** If not, check for unwired components.
3. **Does anything print to the console?** This tells you whether the program is running at all, independent of the LED circuit.
4. **Is the pin number in your code the same as the pin you wired?** A mismatch here is one of the most common first-time mistakes.
5. **Is the circuit correct?** LED orientation, resistor present, ground connected.
6. **Is the resistance set to what you intended?** Double-click the resistor to check.

Every step is a check, not a guess. That is what makes this fast.

---

# What You Can Now Do, and What Comes Next

You started this reading with a microcontroller as an idea. You can now work with one as an object.

- You can identify the **ESP32-S3** as the course platform, and explain how a **development board** turns a chip into something you can plug in and use.
- You can find the important features of your board and tell power, ground, GPIO and special-purpose pins apart, and you know to check your board's documentation before choosing a pin.
- You understand that **firmware** is the foundation your own program runs on top of, and that **CircuitPython** and **Arduino C/C++** are two different languages for writing that program, on the same chip, using the same GPIO ideas.
- You can describe **Circuit Designer**'s Design → Code → Simulate → Upload workflow, and you know what each tab is for.
- You can write an Arduino C/C++ program using the `setup()` / `loop()` structure, and use `Serial.begin()` and `Serial.println()` to see what it is doing.
- You have built and run a circuit — pin, resistor, LED and ground — in simulation, changed the program and observed the effect, and worked through a fixed order when something went wrong.

The mental model to carry forward is this: **you write code in Circuit Designer, it is compiled and sent to the simulated ESP32-S3, the chip runs it, and the GPIO pins turn your instructions into voltages that drive the circuit.** The Simulation Console carries information back.

This is the point where the course shifts from understanding how systems work to building them. In the modules ahead, you will go deeper into digital inputs and outputs, read analog signals, control actuators with varying power, communicate with sensors and other devices, and eventually connect your boards to networks and the cloud. Every one of those steps uses the workflow you have just practised: write code, verify it, simulate, observe, predict, measure, explain and debug.

---

## References

1. Espressif Systems. *ESP32-S3-DevKitC-1 User Guide (v1.1)* (board components, USB ports, power options, BOOT and RESET, RGB LED GPIO by revision). https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32s3/esp32-s3-devkitc-1/user_guide_v1.1.html
2. Espressif Systems. *ESP32-S3 Series Datasheet* (processor, memory, peripherals). https://documentation.espressif.com/esp32-s3_datasheet_en.pdf
3. Espressif Systems. *ESP32-S3 Hardware Design Guidelines* (3.3 V supply, strapping pins). https://documentation.espressif.com/esp-hardware-design-guidelines/en/latest/esp32s3/index.html
4. CircuitPython documentation. *Espressif port* (native USB connection on the ESP32-S3, CircuitPython as a real-hardware language on this chip). https://docs.circuitpython.org/en/latest/ports/espressif/README.html
5. Adafruit. *CircuitPython project README* (relationship between CircuitPython and the underlying firmware/program layers). https://github.com/adafruit/circuitpython
6. Cirkit Designer. *Cirkit Designer app* (browser-based circuit design and simulation platform, ESP32-S3 support, Design/Code/Simulate/Upload workflow). https://app.cirkitdesigner.com/
7. Arduino. *Language Reference* (`pinMode`, `digitalWrite`, `delay`, `Serial.begin`, `Serial.println`, and the `setup()`/`loop()` structure). https://www.arduino.cc/reference/en/

> **Note.** Example values, such as LED forward voltage and resistor values, are illustrative. Board-specific details (pin names, which USB connector to use, the on-board LED) depend on your board. Always confirm them with your board's own documentation.