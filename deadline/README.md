# Unreal Engine Deadline Repository Plugin

This Unreal Engine plugin enables users to execute any scriptable task in Unreal Engine on Deadline

> **_Note:_** It was tested with Deadline version 10.1.23.6. Workers can sync
> a Perforce workspace to the job's changelist, or render from a shared copy of
> the project. See the Perforce section of the user guide in the `docs` directory.


# Usage

To use the Deadline plugin:

- Copy the contents of the `plugins` and `scripts` directory into the `custom` folder
 in your Deadline repository. This replaces the UnrealEngine5 plugin that comes
 with Deadline.

- Set the plugin's settings in the Monitor under Tools > Configure Plugins >
 UnrealEngine5 (in Super User Mode).

- Use the `Unreal Engine` submitter in the Deadline `Submit` menu to submit a 
  commandline job to Deadline.

# Documentation

Extensive documentation on the plugin and its functionality can be found in the `docs` directory in the repository.
Start with "Setting up the Deadline repository" in `docs/source/deadline/01-user_guide.rst`, which lists every
setting and what the workers need.
