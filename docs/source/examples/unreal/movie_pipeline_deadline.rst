.. Copyright Epic Games, Inc. All Rights Reserved.

=======================
Movie Pipeline Deadline
=======================

The Unreal Engine's cinematic sequence rendering system, called **Movie Render Queue**,
enables users to output rendered sequence frames or movies to disk.
For more information about **Movie Render Queue**, please refer to the `Movie Render Queue <https://docs.unrealengine.com/5.1/en-US/render-cinematics-in-unreal-engine/>`_ documentation.

This section explains how to use the **Movie Pipeline Deadline** plugin to submit cinematic render jobs to a deadline repository.

.. warning::
    This documentation assumes that you have enabled the **Deadline Service** plugin
    and created a **Deadline Job Preset**, see :doc:`/source/unreal/02-quickstart`.

Enabling the Plugin
-------------------

To enable the Movie Pipeline Deadline plugin:

#. From the main menu, select **Edit > Plugins** to open the plugin browser.
#. Search for **Movie Pipeline Deadline** in the search dialog.
#. Enable the plugin and restart the Editor.

.. note::
    If you cannot find the plugin, ensure that the plugin files are located under **<EngineVersion>/Engine/Plugins**,
    any custom subdirectory in the **Engine/Plugins** folder or **<CustomProjectDirectory>/Plugins**. Also, make sure
    that the plugin is compiled for the current engine version. The Editor
    will notify you on the next launch if the plugin has not been compiled and will suggest that you compile
    the plugin from source.

Setting Project Settings
------------------------

These settings are optional and are typically used when you want to set a
project wide default configuration.

**Default Job Preset**: The Deadline Job Preset that jobs use when they don't
set their own, see :doc:`/source/unreal/02-quickstart`.

The `Movie Render Queue` project settings need to use the executors defined
by the Movie Pipeline Deadline plugin. The plugin sets them when the project
still uses the engine's default executors, so most projects don't need to do
anything. Projects that set other executors keep them.

.. note::
    Make sure that the **Movie Render Queue** plugin is enabled on the project.

To set the project settings for **Movie Render Queue** by hand:

#. From the main menu, select **Edit > Project Settings** to open the project settings browser.
#. Search for **Movie Render Pipeline** in the search browser.
#. In the **Default Remote Executor** option, search for *MoviePipelineDeadlineRemoteExecutor* and set the option. This setting determines how a job is submitted when the **Render Remote** button clicked.
#. In the **Default Executor Job** option, search for *MoviePipelineDeadlineExecutorJob* and set the option. This setting augments the details panel in the Movie Render Queue UI with our custom Deadline job definition.

Submitting a Deadline Job
-------------------------

There are two ways to submit from the editor:

- **Render (Remote)** in the Movie Render Queue window submits one Deadline job
  per job in the queue, straight from your editor. Use this one unless you have
  a reason not to.
- **Deadline > Submit Movie Render Queue Asset** submits a saved queue asset.
  This first submits a *submission job*. A worker runs it: it opens the project,
  loads the queue asset and submits the render jobs from there.

Render (Remote) can also be run from a command prompt on your machine, see
`Rendering a level without opening it`_.

Make your jobs Deadline jobs
~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Both ways submit the jobs of a Movie Render Queue. Only *Deadline jobs* have
their own Deadline settings: a batch name, a job preset, preset overrides and
the output overrides. A plain Movie Render Queue job still renders, but with a
preset it didn't choose: the project's **Default Job Preset** for Render
(Remote), or the remote preset of Submit Movie Render Queue Asset. Everything
that preset sets, such as the pool or **Editor Arguments To Leave Out**, still
applies, but the job gets no output overrides, and the submit log warns
``... is not a Deadline job``.

A job's kind is decided when its sequence is added to the queue, and is saved
with the queue and queue assets. To make sure you get Deadline jobs:

#. Check **Default Executor Job** in **Edit > Project Settings > Movie Render
   Pipeline**. It must be *MoviePipelineDeadlineExecutorJob*. While a project
   still has Unreal's default there, the plugin sets it for every editor
   session, so you only need to change it when the project chose another job
   class.
#. Add the sequence in the Movie Render Queue window with **+ Render**.
#. Select the job. A Deadline job has a **Deadline** section in the details
   panel, with **Batch Name** and **Job Preset**. A plain job doesn't.

Queues and queue assets saved with plain jobs keep them. Remove those jobs, add
their sequences again, set their configuration and Deadline settings, and save
the queue asset again.

Render (Remote)
~~~~~~~~~~~~~~~

#. Open the Movie Render Queue (MRQ) user interface by selecting **Window > Cinematics > Movie Render Queue** from the main menu.
#. Add a sequence to the job queue.
#. In the details panel under **Deadline**, set the Batch Name for the render job.
#. Set **Job Preset** to the Deadline Job Preset to render with. If you leave it
   empty, the project's **Default Job Preset** is used. **Preset Overrides**
   change single settings of the preset for this job, such as its priority.
#. Set **Output Directory Override** to a shared folder that everyone can reach,
   see `Before you submit`_. Optionally, override the file name format too.
#. Click **Render (Remote)**.

Each job in the queue becomes a Deadline job named after the MRQ job, with one
task per shot. When the preset sets a job name, the Deadline job is named
``<preset job name> - <MRQ job name>``, unless the MRQ job's name already starts
with the preset's. Jobs that share a preset can then be told apart in the
Monitor.

With a **Chunk Size** above 1 in the preset, the tasks split the job's frames
instead: each task renders that many frames of every shot in them, so several
workers render one long shot together. A job of one shot shows the frames of
each task in the Monitor. A graph that sets its own frame range is rendered a
shot per task.

Movie Render Queue treats the first frame of each task like the start of a shot,
so each task runs the warmup of its anti-aliasing settings again:

- **Render Warm Up Count** frames are rendered and thrown away before the first
  frame, to build up the history of temporal effects. This costs the same for
  every task, so keep the chunks long enough to make it worthwhile.
- **Engine Warm Up Count** holds the sequence at the task's first frame while
  particles and physics run. They don't get what happened in the frames before,
  so a simulation can jump where one task's frames end and the next task's
  begin.
- With **Use Camera Cut For Warm Up**, the sequence plays from the start of the
  shot's camera cut up to the task's first frame without rendering, so
  simulations match the frames before. A task late in a long shot then spends
  longer on its warmup.

Shots with particles, cloth or physics that run through the shot render a shot
per task with a **Chunk Size** of 1, unless they use Use Camera Cut For Warm Up.

Jobs submitted together share one Deadline job when their Deadline settings and
command line are the same and they wait for the same jobs, which wait for them
in turn. Each of them is then one or more tasks of that job, and a worker keeps
Unreal open from one task to the next, so it doesn't start Unreal for every job.
Such a job is named after the jobs' names with the part that differs left out and
their number added, like ``Dome - tile ... of 4, frames 0-7 (4 jobs)``. Up to 100
jobs share one Deadline job. Workers report each
task's progress to Deadline, and the job's output folder can be opened from the
Monitor.

With **Render Dependent Jobs On One Worker** in the Deadline job preset, jobs
with the same settings that wait for each other also share one Deadline job,
like the tiles of a panorama and the job that stitches them. The jobs that wait
come last, and one worker renders the tasks in order (**Machine Limit** 1 and
**Sequential**). Files the jobs pass on to each other, like the tiles, can then
stay on that worker's own drive. Each range of frames still renders on its own
worker, but its tiles no longer spread over several workers, so a range takes
as long as all its tiles together. The setting is off by default.

The first worker that starts a job fills the Extra Info columns of its tasks
with what each task renders. Show them from the menu of the task list's column
headers:

- **Job** is the name of the MRQ job.
- **Shots** lists the shots of the task.
- **Frames** holds the frames of the task. It is empty when the task renders
  whole shots of a classic or Basic job.
- **Output** is the output folder, with the file name format when the job
  overrides it.

The output overrides work for all three kinds of jobs: a classic preset, a Movie
Render Graph and the Basic configuration that new jobs get in Unreal Engine 5.8.
For a graph, the worker puts the output folder on a Global Output Settings node
in front of the graph's output and the file name format on every file output
node, in memory only, so the graph asset itself is not changed.

The Monitor's **View Output** and **Explore Output** work as soon as a job is
submitted. Jobs with a classic preset show their files, such as
``shot.####.exr`` and ``shot.mov``, and graph and Basic jobs their output
folder. Workers update them with the files they write, since time tokens can
resolve differently by then.

A ``{version}`` token in the output directory or file name format is resolved
when you submit, the same way Unreal does when a render starts: the next version
after the highest ``vNNN`` next to it, or the job's own version when auto
versioning is off. Every task of the job then writes to that version. Queue
jobs of one submission that write next to the same versions, like the tiles of
an OWL render, get the same version. Its folder is created right away, so a
second submission of the same output gets the version after it. When the path
has a ``{shot_name}`` or another per-shot token before ``{version}``, all shots
of the job get the highest of their versions.
Graph and Basic jobs set their file name format per output node, so only a
``{version}`` in their output directory is resolved when you submit.

Jobs that are unchecked in the queue are not submitted.

The settings of a job can add to Unreal's command line on the worker, for
example the scalability and texture streaming of the game overrides. For a
graph, the nodes on the Globals branch add them, like they do for a local render
in a new process.

Plain Movie Render Queue jobs in the queue are submitted with the project's
default preset, or with an empty preset when the project has none, and get no
output overrides, see `Make your jobs Deadline jobs`_.

A preset can leave **Executable** and **ProjectFile** in its plugin info empty,
and new presets start with them empty.
Jobs then use the editor and project of the user who submits them, so one
preset works for everyone, whatever their install path. This works the same for
Submit Movie Render Queue Asset, below.

Jobs also get the command line of the editor that submits them, like Movie
Render Queue's own renders in a new process. When it points at files only your
computer has, such as ``-plugin`` for a plugin installed for your user, list
those arguments in the preset's **Editor Arguments To Leave Out**, which MRQ
jobs also show and can override. The entries are wildcard patterns that ignore
case: ``-plugin`` leaves out every ``-plugin=...``, and
``-plugin=*AppData*`` only plugins under *AppData*. By default, the list leaves
out plugins in a user's home folder, such as ``C:\Users\<name>`` or
``/home/<name>``, which workers don't have. The submit log lists the
arguments that were left out. Arguments in the preset's own
**CommandLineArguments** are always kept. ``-execcmds``, ``-run``, ``-script``
and ``-nullrhi`` are always left out, since they would run your editor's
scripts or submit the job again on the worker. So is ``-UserDir``, since
workers write to a folder of their own, see the Deadline plugin's **Local
folder for Saved and Intermediate**.

Rendering a level without opening it
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Every job in the queue has a **Map**, the level that the worker opens to render
the sequence. Your editor never has to open that level, so you can submit
levels that are too heavy for your machine.

In the editor:

#. Open a light level, for example an empty one from **File > New Level**. You
   don't have to save it.
#. In the Movie Render Queue, add the sequence with **+ Render**. The job gets
   the open level as its map.
#. Select the job and pick the level to render in **Map** in its details. This
   doesn't open the level.
#. Click **Render (Remote)**. Don't click **Render (Local)** or open the
   sequence in Sequencer, since both open the level.

From a command prompt, without opening the editor window:

.. code-block:: bat

    "D:\UnrealEngine\Engine\Binaries\Win64\UnrealEditor-Cmd.exe" "D:\Projects\MyGame\MyGame.uproject" -run=pythonscript -script="mrq_cli.py sequence MySequence MyLevel MyPreset --remote --batch_name MyBatch --deadline_job_preset MyDeadlinePreset" -unattended -nullrhi -nosplash -stdout

This submits one Deadline job, like Render (Remote), and exits when it is
submitted. The three names after ``sequence`` are the level sequence, the level
to render and the Movie Render Queue preset or Movie Render Graph. Each can be
an asset name or a path such as ``/Game/Cinematics/MySequence``. The preset or
graph must be saved in the project: a command prompt editor doesn't find the
engine's own assets, such as *DefaultRenderGraph*. Options go after the three
names:

* ``--batch_name`` (required): the Deadline batch name.
* ``--deadline_job_preset`` (required): the Deadline job preset asset.
* ``--shots``: render only these shots, for example ``--shots sh010 sh020``.
* ``--output_override`` and ``--filename_override``: the output folder and file
  name format, like the overrides in the job's details.

Submit Movie Render Queue Asset
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

#. Save the queue asset, and submit it and its sequences to wherever the workers
   read the project from (Perforce or the shared copy). The submission job
   opens the queue asset on a worker, not in your editor.
#. Open the Queue Asset submitter by selecting **Deadline > Submit Movie Render Queue Asset** from the main menu.
#. Set the Batch Name similar to the Render (Remote) workflow.
#. Set the submission and remote Deadline Job Presets. The *submission preset*
   is used for the submission job, the *remote preset* for the render jobs it
   submits.

    .. note::
        For a detailed explanation on these settings, see the `Demo`_ video below.

Plain Movie Render Queue jobs in the queue asset are submitted with the batch
name and remote preset of the submission, so older queue assets still render.
To give each job its own settings, see `Make your jobs Deadline jobs`_.

In the Monitor you first see one job named after the queue asset, or after the
submission preset's job name. Its command line contains
``mrq_cli.py queue <queue asset> --remote``: that is expected, since
``--remote`` makes it submit the render jobs instead of rendering. When it
finishes, the render jobs appear in the same batch and render like jobs from
**Render (Remote)**.

This needs more from the farm than Render (Remote):

- The worker that runs the submission job must be able to submit Deadline jobs
  itself, with the same Deadline Service settings as an artist's editor.
- The render jobs are submitted by the worker's editor, which usually has no
  Perforce connection. They then carry no Perforce changelist, so workers
  render whatever files their copy of the project has. When that editor does
  use Perforce, the jobs carry its workspace's changelist. Files open in your
  workspace are never shelved this way, so submit them first.

Before you submit
-----------------

Render (Remote) checks the jobs before it submits them and asks whether to
submit anyway when it finds one of these mistakes:

- **The output folder isn't shared.** By default, Movie Render Queue renders
  into the project's *Saved* folder. On the farm that is each worker's own copy
  of the project, so the frames end up spread over the workers. The same goes
  for a relative folder or a drive of your own computer, such as ``C:``. Render
  to a network share instead, with **Output Directory Override** or the output
  folder of the job's configuration. Workers apply Deadline's path mapping to
  it, so a Windows path also works on Linux workers.
- **The sequence or map has unsaved changes.** The farm renders the saved files,
  so changes you didn't save in the save dialog are not rendered.
- **The pool or group doesn't exist.** A job with an unknown pool or group never
  starts.
- **OWL's intermediate folder isn't shared**, unless the tiles render on one
  worker with their stitch job. See `OWL 360 renders`_.

These checks can't see whether the farm has your files: submit them to Perforce
or let the submitter shelve them, see `Submitting from Perforce`_, or copy them
to the shared copy of the project.

OWL 360 renders
~~~~~~~~~~~~~~~

Off World Live's Livestreaming Toolkit renders a high resolution 360 camera as
one job per face and tile, which write intermediate files, and a *Final 360
Stitch* job that joins them. When its job renders on the farm, OWL submits those
jobs through Render (Remote) as one batch. The tile jobs of each intermediate
folder and frame range become the tasks of one Deadline job, and the stitch job
of that range waits for it, so it doesn't start before its tiles are rendered. When a stitch job was
submitted without them, for example by an editor with an older version of the
plugin, run the **WaitForEarlierJobsInBatch** job script on it.

The tile jobs and the stitch job can run on different workers, so set OWL's
**Intermediate Output Directory** to a network share. The checks above warn
when it is in the project, relative or on a drive of your own computer. To keep
the intermediates on the workers' own drives instead, turn on **Render Dependent
Jobs On One Worker** in the Deadline job preset: the tiles and the stitch job of
each range then render on one worker, see `Render (Remote)`_.

Good habits
~~~~~~~~~~~

Some things the checks can't catch:

- **Use Deadline jobs.** Jobs without a **Deadline** section render with a
  preset they didn't choose and without output overrides, see `Make your jobs
  Deadline jobs`_.
- **Give the project one Default Job Preset**, set in **Edit > Project Settings
  > Plugins > Movie Pipeline Deadline**, and leave its **Executable** and
  **ProjectFile** empty unless every job must use the same paths. Jobs then only
  need a preset of their own when they differ.
- **Keep your own plugins and scripts off the farm.** Jobs get your editor's
  command line. When a launcher adds plugins or scripts that only your computer
  has, list them in the preset's **Editor Arguments To Leave Out**.
- **Save a queue asset and its sequences to where the farm reads them**, such
  as Perforce, before Submit Movie Render Queue Asset, since a worker opens
  them, not your editor.
- **Set a Task Timeout in the preset** for renders that may hang without an
  error. Workers fail a task when Unreal crashes or exits, but not when it
  stops making progress. The preset's **Task Timeout Seconds** fails a task
  that runs longer, and **Enable Auto Timeout** lets Deadline work out a
  timeout from the job's finished tasks. Leave room for loading the project,
  warmup frames and compiling shaders.

Submitting from Perforce
------------------------

The submitter reads the workspace with the ``p4`` command line client, so it
needs to be installed on the artist's machine, not only Unreal's Perforce
connection. When the editor uses Perforce, a Render (Remote) job also names the Perforce
server, the stream or depot path and the changelist your workspace has synced,
and the executable and project file are given relative to the workspace.
Workers render the files of that changelist, see the Perforce section of the
Deadline plugin's user guide.

When the editor uses Perforce but can't read the workspace, for example because
the ``p4`` command line client is missing or your login has expired, the
submitter asks whether to submit without Perforce. Workers then render the
files at the job's paths instead of a changelist.

Files you have open but not submitted are not in that changelist. The submitter
lists them and asks whether to shelve them, so the workers render them too.
It also lists files in the project that changed without being opened, such as
assets saved after **Make Writable** and new files that aren't added yet, and
opens those for edit or add before shelving. Folders that Unreal fills itself,
like *Saved* and *Intermediate*, are left out. Workspaces with the
``allwrite`` option are not checked for such files, since all their files are
writable.
Your files stay open in your own changelists. Each shelve leaves a new pending
changelist with the shelved files in your workspace, named "Shelved for a
Deadline render of changelist ...". Delete it once the render is done, with
``p4 shelve -d -c <changelist>`` and ``p4 change -d <changelist>``, or in P4V. When rendering from a shared copy
of the project, shelved files are not possible, so submit them first.

Troubleshooting
---------------

Each task's log in the Monitor holds Unreal's output. When the Unreal plugin has
a **Logging Directory**, the full log of every render is also in
``<Logging Directory>/<job ID>``. The worker's Unreal log is in the *Saved/Logs*
folder of its copy of the project.

.. list-table::
   :header-rows: 1
   :widths: 40 60

   * - Error or symptom
     - What it means
   * - ``Render failed: ...`` with a *Last Movie Render Queue error*
     - Movie Render Queue stopped the render. The last error usually says why,
       for example a map or asset the worker doesn't have.
   * - ``Unreal crashed: ...``
     - Unreal stopped with a fatal error or a failed assertion, which the
       message names, often with the plugin and source file it came from. The
       task fails at once, also when Unreal hangs after the crash instead of
       exiting.
   * - ``The shots [...] are not in the job``
     - The worker's copy of the sequence doesn't have the shots that were
       submitted. The sequence was changed or renamed after submitting, or the
       worker has an older version of it.
   * - ``Unreal didn't start the render within ... seconds``
     - Unreal was still loading the project or compiling shaders. This takes
       longest the first time a worker renders a project. Raise **RPC Process
       Wait time** in the Unreal plugin's settings in the Monitor.
   * - ``Could not find ...``
     - The worker doesn't have the editor or project at the job's path. Check
       the preset's **Executable** and **ProjectFile**, or Deadline's path
       mapping.
   * - ``Could not sync the Perforce workspace``
     - The worker's Perforce user can't sync or unshelve. See the Perforce
       section of the Deadline plugin's user guide.
   * - ``Could not save ... Unreal's Saved folder must be writable``
     - The editor that submitted runs the project from a folder it can't write
       to, for example a worker running Submit Movie Render Queue Asset from a
       read-only share. Give it a writable folder with ``-UserDir=<folder>``,
       which workers get from the plugin setting **Local folder for Saved and
       Intermediate**.
   * - ``Failed to create Intermediate directory`` with another machine's
       folder
     - The job has the ``-UserDir`` of the machine that submitted it, for
       example a worker that submitted the jobs of a queue with remote
       rendering using an older version of the plugin. Run the
       **RemoveUnrealUserDir** job script on the jobs and requeue their failed
       tasks.
   * - ``The job has nothing to render``
     - The job has no Movie Render Queue job in it, for example because it was
       submitted with **Deadline > Submit Deadline Job** or by an older version
       of the plugin. Submit it with Render (Remote) or Submit Movie Render Queue
       Asset.
   * - ``... is not a Deadline job, it is submitted with ...``
     - The job is a plain Movie Render Queue job. It still renders, with the
       project's default preset or the submitter's batch name and remote preset,
       but without settings of its own, see `Make your jobs Deadline jobs`_.
   * - An error from a plugin or script that only you have, often with a path
       to your own user folder
     - Your editor was started with arguments that load it, and jobs inherit
       them. Add them to the preset's **Editor Arguments To Leave Out**.
   * - ``deadlinecommand failed`` or ``Could not find .../deadlinecommand``
     - Your computer can't submit to Deadline. Install the Deadline client, or
       check that it can reach the repository.
   * - The task finishes but no frames appear
     - Look in the output folder the Monitor opens. When it is under the
       project's *Saved* folder, the frames are on the worker, see
       `Before you submit`_.

Demo
----

This `video <https://epicgames.box.com/s/oa0rs2oayvfvpzqzvn1hv2dzc5yjf03q>`_ demonstrates how to enable the plugin and submit render
jobs using a shot-by-shot or queue rendering workflow. Below is the timestamp for the video.

Timestamps
-----------

`00:00:00`   -  Introduction

`00:00:25`   -  Meerkat Demo Project

`00:01:15`   -  Enable Movie Pipeline Deadline plugin

`00:02:05`   -  What is a Deadline Data Asset Preset Library

`00:03:32`   -  How to create a Deadline Data Asset

`00:03:55`   -  What is a Deadline Data Asset Preset

`00:05:30`   -  Set Deadline Job Info Settings

`00:07:48`   -  Set Deadline Plugin info Settings

`00:09:40`   -  Setup Movie Pipeline Deadline Project Settings

`00:12:50`   -  Set Movie Render Pipeline Project Settings

`00:13:30`   -  Set Movie Render Pipeline Remote Executor Project Settings

`00:13:45`   -  Set Movie Render Pipeline Executor Job Project Settings

`00:14:22`   -  Open Movie Render Pipeline UI

`00:14:35`   -  How to Submit a Movie Render Pipeline Job to Deadline

`00:15:26`   -  Set Movie Render Pipeline Deadline Job Settings

`00:17:38`   -  Submit Movie Render Pipeline Job to Deadline

`00:17:55`   -  Job rendering on Deadline Monitor

`00:20:30`   -  Movie Render Pipeline Queue Rendering on Deadline

`00:22:11`   -  Submit Movie Render Pipeline Queue to Deadline

`00:24:11`   -  Deadline Monitor Movie Render Pipeline Queue Render

|

API Reference
-------------

.. _mrq-cli:

CommandLine Interface
~~~~~~~~~~~~~~~~~~~~~

.. automodule:: mrq_cli
   :members:
   :undoc-members:
   :show-inheritance:

.. automodule:: mrq_cli_modes
   :members:
   :undoc-members:
   :show-inheritance:

Remote Procedure Call (RPC)
~~~~~~~~~~~~~~~~~~~~~~~~~~~

.. automodule:: mrq_rpc
   :members:
   :undoc-members:
   :show-inheritance:
