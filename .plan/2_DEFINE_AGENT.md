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
  - external: to control external devices
  - hmi: to observe/control the hmi 
  - vehicle: to control/observe the vehicle states and signals