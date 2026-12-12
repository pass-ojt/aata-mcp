# Agent

## Goal

- The final goal of the agent is to test whether the HMI (in-car infotainment system) works as expected
- So imagine that the agent is sitting inside the Car and performing the test scenario
- The final goal of the agent is to ensure that the HMI controls things inside the car
- Point: the HMI works seamlessly inside the car:
  - the HMI can control things
  - application works
  - ...

## Testing environment

Imagine the agent is sitting inside a car, and its task to perform the steps in the test scenario and see the result, inspect and verify whether a step/task sucessfully performed or not against the post-conditions, generate the detailed report for the test scenario

- HMI
- external devices:
  - smartphone
  - usb
  - ... (can add more)
- vehicle's states, vehicle's signals (which can be affected directly from the interaction of the HMI)

Because of the limitations, we aren't provided real devices nor a good-enough virtual environment to hook the agent to the environment, we are forced to create a simple emulation of the environment using emulation applications like:

- Android Studio's built-in emulations: HMI, Android smartphone, ...
- Somehow design and implement softbase-based USB devices (simple)
- Vehicle's states and vehicle's signals supported by Android Studio's built-in emulations

But lucky enough, Android Studio's built-in emulation for AAOS actually has something called FakeVehicleHardware and we can exploit that for the emulation of the vehicle states and signals:

- AAOS apps/HMI -> CarService - CarPropertyManager -> DefaultVehicleHal -> FakeVehicleHardware -> In-memory property store
- Google provides its implementation as part of the AOSP (Android Open Source Project)
- OEMs must implement their own hardware-specific IVehicleHardware for production vehicles

## Agent-facing tools

The agent's facing tools are implemented in packages:

- audio: currently skipped
- env: to view and manage the whole testing environment
- external: to control external devices (usb skipped)
- hmi: to observe/control the hmi
- vehicle: to control/observe the vehicle states and signals

## Notes:
Here is an emulator (AAOS) that I have prepared for you to use the adb over it

```bash
❯ adb devices -l
List of devices attached
emulator-5554          device product:sdk_gcar_x86_64 model:Car_on_x86_64_emulator device:emulator_car64_x86_64 transport_id:3
```
### Should

- Think about the core usage of the tool before implementing it
- Implement tools using adb command for full control over the devices
- I have turned on a head unit device, so please use adb (already installed) to check the devices if not sure about the result of adb when implementing
- Because this is a multi-devices testing environment, thus we need somehow for the agent to distinguish between devices, so please notice that
- The result of adb should be processed rather sending the raw results back to the models (keep important information)
- The Input and Output models must be defined (strictly typed) inside ./aata_mcp/models
- The MCP server should be self-description, so that the agent doesn't need system prompt to understand the tools provided, swapping MCP server is possible
- For adb commands that result exceptionally long result -> Keep only the necessary
- Changes are loged inside ./CHANGELOGS.md (write simple, short for each change, 1 line no more)
- Please research about adb tools if not fully sure about its function or adb --help to read the docs or man adb to have a better understand over the tool adb
- The agent system will be deployed within the virtual testing environment (simulated) so feel free to think that the agent can access/interact with things inside the virtually emulated testing environment
- During coding, if you have any useful ideas about new tools, please write the ideas/tools (short usage) as comments inside ./aata_mcp/main.py, I'll check that later

### Shouldn't

- Don't hardcode anything
- Don't write useless testcases to test the tools, only necessary testcases if really needed
- Don't let the mcp's tools to return the raw, long, unprocessed commands
- Don't over-engineer
