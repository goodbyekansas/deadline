.. Copyright Epic Games, Inc. All Rights Reserved.

==========
Quickstart
==========

This quickstart guide demonstrates how to configure and submit a Deadline job.

Create a Deadline Job Preset
----------------------------

A **Deadline Job Preset** asset holds the settings of a Deadline job: its **Job Info**, such as the pool, group and
priority, and its **Plugin Info**, the settings of the Deadline plugin that runs it.

.. seealso::

   | `Job Info <https://docs.thinkboxsoftware.com/products/deadline/10.1/1_User%20Manual/manual/manual-submission.html#job-info-file-options>`_
   | `Plugin Info <https://docs.thinkboxsoftware.com/products/deadline/10.1/1_User%20Manual/manual/manual-submission.html#plug-in-info-file>`_

To create a preset:

#. Right-click in the Content Browser and select **Miscellaneous > Deadline Job Preset**.
#. Give the preset a name that says what it is for, and open it.

    .. _job-info-preset:

#. Fill in the job settings, such as **Pool**, **Group** and **Priority**. See `Job Info`_ for the available options. To
   add options that the preset doesn't show, add them as key-value pairs to **Extra Job Options**.

    .. _plugin-info-preset:

#. **Plugin Info** holds the parameters of the Deadline plugin as key-value pairs. See `Plugin Info`_ for examples.
   A new preset leaves **Executable** and **ProjectFile** empty. Jobs then use the editor and project of the person who
   submits them, so the preset works for everyone. Fill them in only when every job must use the same paths.
#. Save the preset, and submit it to source control so others can use it.

To give every Movie Render Queue job in a project this preset, set it as **Default Job Preset** in
**Edit > Project Settings > Plugins > Movie Pipeline Deadline**.

Submit Deadline Job
-------------------

Movie Render Queue renders are submitted from the Movie Render Queue window, see
:doc:`/source/examples/unreal/movie_pipeline_deadline`.

**Deadline > Submit Deadline Job** submits a preset as it is, for jobs that are not Movie Render Queue renders. It is
hidden unless **Show Submit Job Menu** is turned on in **Edit > Project Settings > Plugins > Deadline Service**, and
shows after the editor restarts. To submit a job:

#. In Unreal Editor's main menu bar, click the **Deadline** menu and select **Submit Deadline Job**.
#. Select the Deadline Job Preset.
#. Click Submit.

    .. warning::
        If a job could not be submitted, make sure to check the output logs for details.
