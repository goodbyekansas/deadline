# Copyright Epic Games, Inc. All Rights Reserved

# Built-in
import sys
from pathlib import Path

# Third-party
import unreal

import remote_executor
import mrq_cli
import owl_jobs  # noqa: F401
import goodbyekansas  # noqa: F401

plugin_name = "MoviePipelineDeadline"


# Add the actions path to sys path
actions_path = Path(__file__).parent.joinpath("pipeline_actions").as_posix().lower()

if actions_path not in sys.path:
    sys.path.append(actions_path)

from pipeline_actions import render_queue_action

# Register the menu from the render queue actions
render_queue_action.register_menu_action()


def use_deadline_by_default():
    """
    Makes "Render (Remote)" submit to Deadline without project setup

    Projects that still have the engine's default remote executor and job
    class get the Deadline executor and job for this session. Projects that
    chose other classes keep them.
    """
    settings = unreal.get_default_object(unreal.MovieRenderPipelineProjectSettings)
    defaults = {
        "default_remote_executor": (
            "/Script/MovieRenderPipelineEditor.MoviePipelineNewProcessExecutor",
            remote_executor.MoviePipelineDeadlineRemoteExecutor,
        ),
        "default_executor_job": (
            "/Script/MovieRenderPipelineCore.MoviePipelineExecutorJob",
            unreal.MoviePipelineDeadlineExecutorJob,
        ),
    }
    for name, (engine_default, deadline_class) in defaults.items():
        current = settings.get_editor_property(name).export_text()
        if current in ("", "None", engine_default):
            path = deadline_class.static_class().get_path_name()
            settings.set_editor_property(name, unreal.SoftClassPath(path))
            unreal.log(f"Using `{path}` as the Movie Render Queue {name}")


use_deadline_by_default()

# The asset registry may not be fully loaded by the time this is called,
# warn the user that attempts to look assets up may fail
# unexpectedly.
# Look for a custom commandline start key `-waitonassetregistry`. This key
# is used to trigger a synchronous wait on the asset registry to complete.
# This is useful in commandline states where you explicitly want all assets
# loaded before continuing.
asset_registry = unreal.AssetRegistryHelpers.get_asset_registry()
if asset_registry.is_loading_assets() and ("-waitonassetregistry" in unreal.SystemLibrary.get_command_line().split()):
    unreal.log_warning(
        f"Asset Registry is still loading. The {plugin_name} plugin will "
        f"be loaded after the Asset Registry is complete."
    )

    asset_registry.wait_for_completion()
    unreal.log(f"Asset Registry is complete. Loading {plugin_name} plugin.")
