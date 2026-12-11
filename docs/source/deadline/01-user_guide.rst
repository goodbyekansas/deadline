.. Copyright Epic Games, Inc. All Rights Reserved.

==========
User Guide
==========

This guide discusses the plugin's expectations and how to submit jobs.

.. _repository-setup:

Setting up the Deadline repository
++++++++++++++++++++++++++++++++++

The Deadline side of the plugin is the ``deadline`` folder of this repository. Install it into the Deadline repository like this:

#. Copy ``deadline/plugins/UnrealEngine5`` to ``<repository>/custom/plugins/UnrealEngine5``. A plugin in ``custom/plugins`` is
   used instead of the built-in plugin with the same name, so this replaces the *UnrealEngine5* plugin that comes with Deadline.
#. Copy ``deadline/scripts/Submission/UnrealEngine5Submission.py`` to ``<repository>/custom/scripts/Submission/``. It adds the
   **Unreal Engine** submitter to the Monitor's **Submit** menu.
#. Optionally, copy ``deadline/scripts/Jobs/GetUnrealMoviePipelineManifest.py`` to ``<repository>/custom/scripts/Jobs/``. It adds
   a job script that saves the Movie Render Queue manifest of a job, to render it locally when looking into a problem.
#. Optionally, copy ``deadline/scripts/Jobs/RemoveUnrealUserDir.py`` to ``<repository>/custom/scripts/Jobs/``. It adds a job
   script that removes ``-UserDir`` from the selected jobs and the other jobs of their batches, so every worker uses its own
   folder from **Local folder for Saved and Intermediate**. Use it on jobs that carry another machine's folder, then requeue
   their failed tasks.
#. Optionally, copy ``deadline/scripts/Jobs/WaitForEarlierJobsInBatch.py`` to ``<repository>/custom/scripts/Jobs/``. It adds
   a job script for jobs that read what the jobs before them in their batch write, like stitch jobs that were submitted
   without dependencies. Each selected job waits for the jobs submitted before it in its batch, back to the selected job
   before it, so with several stitch jobs selected each waits for its own tiles. A job run on alone waits for every job
   before it, which suits a last stitch job that publishes the whole render. Running it again replaces the dependencies it
   set. Selected jobs that haven't started become pending, so Deadline starts them when the jobs they wait
   for are complete. Jobs that already started keep their state.
#. Set the plugin's settings in the Monitor: switch on **Tools > Super User Mode**, open **Tools > Configure Plugins** and select
   **UnrealEngine5**. The settings are listed below. Without Perforce, the defaults work.

Workers load the plugin from the repository when they start a job, so nothing has to be installed on them for the plugin itself.
To update the plugin, copy the folders again. Jobs that start after that use the new version.

The Unreal side of the plugin, which submits jobs from the editor, is installed into the Unreal project or engine. See the
Unreal Engine part of this documentation.

Plugin settings
---------------

.. list-table::
   :header-rows: 1

   * - Setting
     - Default
     - Description
   * - RPC Process Wait time
     - ``300``
     - Seconds a worker waits for Unreal to connect before it fails the task.
   * - Render offscreen
     - on
     - Starts Unreal with ``-RenderOffscreen``, so it renders without opening a window. Workers without a display, or
       running as a service, need it. Turn it off to watch Unreal's window while it renders.
   * - Local folder for Saved and Intermediate
     - ``~/DeadlineUnreal/{worker}/{project}``
     - Where Unreal writes the project's *Saved* and *Intermediate* folders and its virtual texture cache (``-UserDir``),
       instead of into the project. Empty writes into the project.
   * - p4 executable
     - ``p4``
     - The ``p4`` command line client on the workers.
   * - Perforce user
     - *empty*
     - The user workers sync as. Empty uses ``P4USER`` on the worker.
   * - Workspace name
     - ``deadline_{worker}_{source}``
     - Name of each worker's workspace.
   * - Workspace root
     - ``~/DeadlinePerforce/{workspace}``
     - Directory of each worker's workspace.
   * - Shared copy
     - *empty*
     - Directory of a shared copy to render from instead of a workspace on every worker.
   * - Shared copy workspace
     - *empty*
     - Workspace that keeps the shared copy synced.

The Perforce settings only matter for jobs that name a Perforce changelist, see `Perforce`_. ``{worker}`` is the worker's name,
``{project}`` the name of the job's ``.uproject``, ``{source}`` the job's stream or depot path and ``{workspace}`` the
workspace name. On workers that render concurrent tasks,
``{worker}`` gets the task thread's number added for every thread after the first, for example ``render01_1``, so each task
has its own workspace and folder. ``~`` is the home folder of the user the Deadline worker runs as. For a worker running as a
Windows service, that is the system profile under ``C:\Windows\System32\config\systemprofile``, so set the folders to a drive
with room instead.

Setting up the workers
----------------------

* Every worker needs Unreal Engine, at the path the jobs name in **Executable**, or in the Perforce workspace or shared copy when
  the engine is kept in Perforce. Deadline path mappings apply to the executable and project file.
* For Perforce jobs, every worker needs the ``p4`` command line client and a valid login for the Perforce user, see `Perforce`_.
  Workers that sync their own workspace need room for the whole stream on the drive of **Workspace root**.
* Workers don't need a display. They render offscreen, see `Platforms`_.

To check the setup, submit a short job with the **Unreal Engine** submitter in the Monitor, with the **Perforce** tab filled in
when you use Perforce, and read the worker's log of the task.

Job options
+++++++++++

Every job gives the plugin these options:

.. _executable:

* **Executable**:
  This option specifies the full path to the Editor executable, typically named **UnrealEditor-Cmd**.  The *Cmd* executable allows attaching and piping
  the log outputs to the current spawned process. The plugin resolves any Deadline Path Mappings and a custom key ``{ProjectRoot}`` in the executable path.
  ``{ProjectRoot}`` allows users to specify implicit project root locations provided in an environment variable.
  This option enables a preprocessing step like a source control sync/build system to specify the current project root for the executable.

* **ProjectFile**:
   This option specifies the full path to the Unreal *.uproject* file. The *.uproject* file specifies the project to load when the editor is launched.
   Similar to the executable option, the plugin resolves any ``{ProjectRoot}`` and Deadline Path Mappings in the *.uproject* path.

* **CommandLineArguments**:
   This option specifies the startup/launch command-line arguments, which determine the automated job/task that the editor is expected to execute.
   The plugin appends the following arguments to the supplied arguments:

        * ``-log``: Outputs the editor logs in the current process.
        * ``-unattended``: Disables anything requiring user feedback.

.. seealso::

    `Unreal Engine Command-Line Arguments <https://docs.unrealengine.com/5.1/en-US/command-line-arguments-in-unreal-engine/>`_

.. _commandline_mode:

* **CommandLineMode**:
    This option determines whether a new session of the Editor should be launched for every task or if one editor session should be used for all tasks.
    The former behaves similarly to a classical command-line process where the Editor's exit error code determines the success of the task.
    The latter relies on an internal Editor process to communicate the task success via an `RPC <https://docs.python.org/3/library/xmlrpc.html>`_ protocol.
    The default option is set to ``true``.

* **PerforcePort**, **PerforceStream**, **PerforceDepotPath**, **PerforceChangelist**, **PerforceShelvedChangelist**, **PerforceForceSync**:
    When ``PerforceChangelist`` is set, the worker gets the project from Perforce before Unreal starts and sets ``ProjectRoot``,
    so ``{ProjectRoot}`` in the executable and project file point into it. ``PerforceStream`` or, for workspaces without a stream,
    ``PerforceDepotPath`` says what to sync. ``PerforceShelvedChangelist`` is unshelved after syncing, and ``PerforceForceSync``
    set to ``true`` syncs every file again. See `Perforce`_ below.

The following is an example snippet of the plugin options, which launches the editor and executes a custom Python script:

.. code-block:: python

    {
        "Executable": "{ProjectRoot}/Engine/Binaries/Win64/UnrealEditor-Cmd.exe",
        "ProjectFile": "{ProjectRoot}/MyCustomProject/MyCustomProject.uproject",
        "CommandLineArguments": '-execcmds="py mycustomscript.py arg0 arg1 --key=value"',
        "CommandLineMode": "true"
    }

|

Plugin options
++++++++++++++

All the available options on the Unreal Engine plugin are listed below:


.. code-block::

    [Executable]
    Type=String
    Label=Unreal Executable
    Category=Executable
    Index=0
    Description=Unreal Executable
    Required=true
    DisableIfBlank=false

    [LoggingDirectory]
    Type=string
    Label=Logging Directory
    Category=Executable
    Index=2
    Description=Folder for Unreal's log, with a subfolder per job and a file per worker. Empty writes it to the task log.
    Required=false
    DisableIfBlank=false

    [ProjectFile]
    Type=String
    Label=Project File
    Category=Project
    Index=0
    Description=The name of the .uproject file ("MyGame.uproject") within the Game folder.
    Required=true
    DisableIfBlank=false

    [CommandLineArguments]
    Type=string
    Label=Command Line Arguments
    Category=Project
    Index=1
    Description=What command line arguments should be passed to the executable?
    Required=false
    DisableIfBlank=false

    [CommandLineMode]
    Type=boolean
    Label=Command Line Mode
    Category=Project
    Index=1
    Description=Should the Editor process commands as commandline arguments
    Required=false
    DisableIfBlank=false
    Default=true

    [StartupDirectory]
    Type=string
    Label=Startup Directory
    Category=Command Line Options
    CategoryOrder=0
    Index=3
    Description=The directory to start the command line in (leave blank to use default)
    Required=false
    DisableIfBlank=true


Perforce
++++++++

Jobs that name a Perforce changelist render the files of that changelist. The Unreal submitter adds the Perforce options when
the editor uses Perforce, and the **Perforce** tab of the **Unreal Engine** submitter in the Deadline Monitor adds them for
jobs submitted from Deadline. In the Monitor, **Latest** is looked up when you submit, so every task renders the same changelist.

Workers get the project in one of two ways, chosen in the `plugin settings`_ in the Deadline repository:

* **A workspace on every worker** (the default):
    Each worker keeps one workspace per stream or depot path, which every job for it reuses, so later jobs only sync the
    files that changed. Unshelved files are reverted when the job ends, after Unreal has exited, and files the shelf added are deleted.
    Exclusive files (``+l``), the usual type for Unreal assets, can't be opened on the worker while the artist still has them
    open, so workers write those from the shelf without opening them and put them back the same way. The workspace root is set with **Workspace root**
    (default ``~/DeadlinePerforce/{workspace}``) and its name with **Workspace name** (default ``deadline_{worker}_{source}``),
    where ``{worker}`` is the worker name and ``{source}`` the stream or depot path.

* **A shared copy**:
    Set **Shared copy** to a directory on a network share that something else keeps synced, for example
    ``/mnt/projects/{source}``, and **Shared copy workspace** to the name of the workspace that syncs it. Workers render from the
    shared copy as it is, so they fail jobs that were submitted from another changelist than the one that workspace has, and jobs
    with shelved files. The changelist is the newest one of all files the workspace has synced, including files a stream imports
    from other depot paths. **Force Full Sync** has no effect here, since workers don't sync the shared copy.

Workers run ``p4`` (set with **p4 executable**) as the operating system user of the Deadline worker, as the Perforce user in
**Perforce user**, or ``P4USER`` when that is empty. That user needs a valid login ticket on every worker, for example from
running ``p4 -u <user> login -a`` once as the worker's user. A user in a group with a long ticket timeout works well for
render nodes. It needs ``open`` access to unshelve files, while ``read`` access is enough when nobody shelves files for the
farm and with a shared copy. Don't put passwords in the job or the plugin settings, which Monitor users can read.

Platforms
+++++++++

Workers add ``-RenderOffscreen`` unless the job already has it or **Render offscreen** is turned off. Unreal then renders
without a window, which workers without a display or running as a service need. When the job's
executable doesn't exist on the worker, the worker uses the same executable in its own platform's *Binaries* folder, so jobs
from Windows artists can render on Linux workers when the engine has binaries for both, for example in Perforce.
