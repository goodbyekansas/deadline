.. Copyright Epic Games, Inc. All Rights Reserved.

==========
Setup
==========

This setup guide demonstrates how to enable and set up the Deadline plugin.

The plugins work with Unreal Engine 5.5 to 5.8. On engines before 5.8, Movie Render Graph jobs render to the output of their
graph and ignore the Deadline output overrides, and before 5.6 their Globals nodes add nothing to the command line of the render.

Building the plugins
--------------------

The plugins are C++ plugins, so the Editor has to compile them unless they come with binaries for its engine build. To spare
artists a compiler, build them once on one machine with ``unreal/Build-DeadlinePlugins.ps1`` and share the result:

.. code-block:: powershell

    .\Build-DeadlinePlugins.ps1 -EngineRoot D:\UnrealEngine -Output D:\Build\Deadline

#. Run the script on a machine that can build plugins for the platform, with the engine the artists use. Windows binaries need
   Windows with Visual Studio, Linux binaries Linux with the engine's toolchain. ``-Platforms Win64,Linux`` builds both on Windows
   when the Linux cross-compile toolchain is installed.
#. The script builds both plugins in a temporary project and copies them, with their *Binaries* and without *Intermediate*, to the
   output folder.
#. Copy the two plugin folders from the output into the engine, for example **Engine/Plugins/Marketplace/Deadline**, or into a
   project's **Plugins** folder, replacing older copies. When the engine is in source control, submit them there.

Build again after every engine update, because the Editor only loads plugin binaries built for its own engine build. Always build
from the plugin sources in this repository and then copy the output over the installed copies.

.. note::
    The Editor compiles the rules of every plugin in **Engine/Plugins/Marketplace** together. When a plugin is in there twice,
    for example an old copy next to a new one, every plugin build fails with ``error CS0101: The namespace '<global namespace>'
    already contains a definition for ...``, and builds of plugins that depend on one in there fail with ``Expecting to find a type
    to be declared in a module rules named ...``. The script checks for this first and lists the duplicate files. Remove the extra
    copies, also folders that are only renamed backups.

Enabling the Deadline Plugin
----------------------------

To enable the plugin:

#. Open the plugin browser by selecting **Edit > Plugins** from the main menu.
#. Search for **Epic Deadline Service** in the search dialog.
#. Enable the plugin and restart the Editor.

.. note::
    If you cannot find the plugin, ensure that the plugin files are located under **<EngineVersion>/Engine/Plugins**
    or any custom subdirectory in the **Engine/Plugins** folder. Make sure that the plugin is compiled for the current
    engine version. The Editor will notify you on the next launch if the plugin has not been compiled and will suggest that you compile
    the plugin from source.

    The Deadline service depends on the python **urllib3** library. For legal reasons, this library is not packaged with the plugin.
    If the python interpreter running in the Editor has this library installed, then no further configuration is needed. Otherwise, you will need
    to download *urllib3* via an external source and copy the site packages into the **Content/Python/Lib/<Platform>/** directory in the **UnrealDeadlineService** plugin.
    ("Platform" on a windows operating system is **Win64**). The Editor will automatically load any python libraries in the specified path.

.. image:: _images/unreal_deadline_plugins_browser.png
    :align: center
    :width: 1000px

|

Project Settings
-----------------

To configure the project settings:

#. Open the project settings browser by selecting **Edit > Project Settings** from the main menu.
#. Search for Deadline in the search browser.
#. In the Deadline Host, type the address and port to the webservice. For example, **http://127.0.0.1:8081** for a locally hosted deadline repository webservice listening on port **8081**.

.. note::

    | **Deadline Host**: This setting specifies the webservice address to submit Deadline jobs to. The expected value is **<ip/hostname>:<port>**.
        **This is the most important setting**.

    | **Script Category**: This setting allows you to specify a named directory path. You can create a list of key-value pairs describing directories. Each
        key can be used in the Deadline data asset to reference a directory without explicitly typing it.
        The full path is resolved later in the submission process.

.. image:: _images/unreal_deadline_project_settings.png
    :align: center
    :width: 1000px

|
