# Copyright Epic Games, Inc. All Rights Reserved

import os
import re

import unreal

from getpass import getuser

# Get a render queue
pipeline_subsystem = unreal.get_editor_subsystem(
    unreal.MoviePipelineQueueSubsystem
)

# Get the project settings
project_settings = unreal.get_default_object(
    unreal.MovieRenderPipelineProjectSettings
)

# Get the pipeline queue
movie_pipeline_queue = pipeline_subsystem.get_queue()

pipeline_executor = None

# Batch name and job preset for jobs that are plain MoviePipelineExecutorJobs,
# keyed by the job's path name. Queue assets made before the project used the
# Deadline executor job hold such jobs, which have nowhere to store them.
remote_job_settings = {}


def get_executor_instance(is_remote):
    """
    Method to return an instance of a render executor

    :param bool is_remote: Flag to use the local or remote executor class
    :return: Executor instance
    """
    is_soft_class_object = True
    # Convert the SoftClassPath into a SoftClassReference.
    # local executor class from the project settings
    try:
        class_ref = unreal.SystemLibrary.conv_soft_class_path_to_soft_class_ref(
            project_settings.default_local_executor
        )
    # For Backwards compatibility. Older version returned a class object from
    # the project settings
    except TypeError:
        class_ref = project_settings.default_local_executor
        is_soft_class_object = False

    if is_remote:
        try:
            # Get the remote executor class
            class_ref = (
                unreal.SystemLibrary.conv_soft_class_path_to_soft_class_ref(
                    project_settings.default_remote_executor
                )
            )
        except TypeError:
            class_ref = project_settings.default_remote_executor
            is_soft_class_object = False

    if not class_ref:
        raise RuntimeError(
            "Failed to get a class reference to the default executor from the "
            "project settings. Check the logs for more details."
        )

    if is_soft_class_object:
        # Get the executor class as this is required to get an instance of
        # the executor
        executor_class = unreal.SystemLibrary.load_class_asset_blocking(
            class_ref
        )
    else:
        executor_class = class_ref

    global pipeline_executor
    pipeline_executor = unreal.new_object(executor_class)

    return pipeline_executor


def execute_render(is_remote=False, executor_instance=None, is_cmdline=False):
    """
    Starts a render

    :param bool is_remote: Flag to use the local or remote executor class
    :param executor_instance: Executor instance used for rendering
    :param bool is_cmdline: Flag to determine if the render was executed from a commandline.
    """

    if not executor_instance:
        executor_instance = get_executor_instance(is_remote)

    if is_cmdline:
        setup_editor_exit_callback(executor_instance)

    # Start the Render
    unreal.log("MRQ job started...")
    unreal.log(f"Is remote render: {is_remote}")

    pipeline_subsystem.render_queue_with_executor_instance(executor_instance)

    return executor_instance


def setup_editor_exit_callback(executor_instance):
    """
    Setup callbacks for when you need to close the editor after a render

    :param executor_instance: Movie Pipeline executor instance
    """

    unreal.log("Executed job from commandline, setting up shutdown callback..")

    # add a callable to the executor to be executed when the pipeline is done rendering
    executor_instance.on_executor_finished_delegate.add_callable(
        shutdown_editor
    )
    # add a callable to the executor to be executed when the pipeline fails to render
    executor_instance.on_executor_errored_delegate.add_callable(
        executor_failed_callback
    )


def shutdown_editor(movie_pipeline=None, results=None):
    """
    This method shutdown the editor
    """
    unreal.log("Rendering is complete! Exiting...")
    unreal.SystemLibrary.quit_editor()


def executor_failed_callback(executor, pipeline, is_fatal, error):
    """
    Callback executed when a job fails in the editor
    """
    unreal.log_error(
        f"An error occurred while executing a render.\n\tError: {error}"
    )

    unreal.SystemLibrary.quit_editor()


def get_asset_data(name_or_path, asset_class):
    """
    Get the asset data for the asset name or path based on its class.

    :param str name_or_path: asset name or package name
    :param str asset_class: Asset class filter to use when looking for assets in registry
    :raises RuntimeError
    :return: Asset package if it exists
    """
    # Get all the specified class assets in the project.
    # This is the only mechanism we can think of at the moment to allow
    # shorter path names in the commandline interface. This will allow users
    # to only provide the asset name or the package path in the commandline
    # interface based on the assumption that all assets are unique
    asset_registry = unreal.AssetRegistryHelpers.get_asset_registry()

    # If the asset registry is still loading, wait for it to finish
    if asset_registry.is_loading_assets():
        unreal.log_warning("Asset Registry is loading, waiting to complete...")
        asset_registry.wait_for_completion()

        unreal.log("Asset Registry load complete!")

    # None when Unreal doesn't know the class
    assets = asset_registry.get_assets(
        unreal.ARFilter(class_names=[asset_class])
    ) or []

    # This lookup could potentially be very slow
    for asset in assets:
        # If a package name is provided lookup the package path. If a
        # packages startwith a "/" this signifies a content package. Content
        # packages can either be Game or plugin. Game content paths start
        # with "/Game" and plugin contents startswith /<PluginName>
        if name_or_path.startswith("/"):
            # Reconstruct the package path into a package name. eg.
            # /my/package_name.package_name -> /my/package_name
            name_or_path = name_or_path.split(".")[0]
            if asset.package_name == name_or_path:
                return asset
        else:
            if asset.asset_name == name_or_path:
                return asset
    else:
        raise RuntimeError(f"`{name_or_path}` could not be found!")


def setup_remote_render_jobs(batch_name, job_preset, render_jobs):
    """
    This function sets up a render job with the options for a remote render.
    This is configured currently for deadline jobs.

    :param str batch_name: Remote render batch name
    :param str job_preset: Job Preset to use for job details
    :param list render_jobs: The list of render jobs to apply the ars to
    """

    unreal.log("Setting up Remote render executor.. ")

    # Update the settings on the render job.
    # Currently, this is designed to work with deadline

    # Make sure we have the relevant attribute on the jobs. This remote cli
    # setup can be used with out-of-process rendering and not just deadline.
    unset_job_properties = []
    for job in render_jobs:
        if hasattr(job, "batch_name") and not batch_name:
            unset_job_properties.append(job.name)

        if hasattr(job, "job_preset") and not job_preset:
            unset_job_properties.append(job.name)

    # If we find a deadline property on the job, and it's not set, raise an
    # error
    if unset_job_properties:
        raise RuntimeError(
            "These jobs did not have a batch name, preset name or preset "
            "library set. This is a requirement for deadline remote rendering. "
            "{jobs}".format(
                jobs="\n".join(unset_job_properties))
        )

    preset = get_asset_data(job_preset, "DeadlineJobPreset").get_asset() if job_preset else None
    for render_job in render_jobs:
        if hasattr(render_job, "batch_name"):
            render_job.batch_name = batch_name
            render_job.job_preset = preset
        else:
            unreal.log_warning(
                f"`{render_job.job_name}` is not a Deadline job, it is submitted "
                f"with the batch name and job preset of the command line."
            )
            remote_job_settings[render_job.get_path_name()] = (batch_name, preset)


def update_render_output(job, output_dir=None, output_filename=None):
    """
    Updates that output directory and filename on a render job

    Jobs using a Movie Render Graph get them in the graph, see
    update_graph_output, and jobs with a Basic configuration in that.

    :param job: MRQ job
    :param str output_dir: Output directory for renders
    :param str output_filename: Output filename
    """
    if output_dir:
        unreal.log_warning(
            f"Overriding output directory! New output directory is `{output_dir}`."
        )
    if output_filename:
        unreal.log_warning(
            f"Overriding filename format! New format is `{output_filename}`."
        )

    if job.is_using_graph_configuration():
        update_graph_output(job.get_graph_preset(), output_dir, output_filename)
        return

    if is_using_basic_configuration(job):
        basic_config = job.get_basic_config()
        if output_dir:
            basic_config.output_directory = unreal.DirectoryPath(output_dir)
        if output_filename:
            basic_config.file_name_format = output_filename
        return

    # Get the job output settings
    output_setting = job.get_configuration().find_setting_by_class(
        unreal.MoviePipelineOutputSetting
    )

    if output_dir:
        new_output_dir = unreal.DirectoryPath()
        new_output_dir.set_editor_property(
            "path",
            output_dir
        )
        output_setting.output_directory = new_output_dir

    if output_filename:
        output_setting.file_name_format = output_filename


def is_using_basic_configuration(job):
    """
    Returns whether a job uses a Basic configuration, the default for new jobs
    since Unreal Engine 5.8. Older engines don't have it.

    :param job: unreal.MoviePipelineExecutorJob
    :return: bool
    """
    return hasattr(job, "is_using_basic_configuration") and job.is_using_basic_configuration()


def get_output_directory(job):
    """
    Returns the output directory a job renders to, before Unreal resolves its
    {tokens}: the Deadline output directory override, or else the one of the
    job's configuration

    :param job: unreal.MoviePipelineExecutorJob
    :return: str, empty when the job has none
    """
    override = getattr(job, "output_directory_override", None)
    if override and override.path:
        return override.path

    if is_using_basic_configuration(job):
        return job.get_basic_config().output_directory.path

    if job.is_using_graph_configuration():
        params = graph_resolve_params(job, job.get_graph_preset())
        output_settings = params and graph_output_settings(params.evaluated_config)
        return output_settings.output_directory.path if output_settings else ""

    output_setting = job.get_configuration().find_setting_by_class(unreal.MoviePipelineOutputSetting)
    return output_setting.output_directory.path if output_setting else ""


def get_frame_range(job):
    """
    Returns the frames a job renders, in the display rate of its sequence

    :param job: unreal.MoviePipelineExecutorJob
    :return: tuple of the first frame, the frame after the last and whether
        a task can render part of the range, or None when the sequence can't
        be loaded. A graph job's own frame range can't be split, since tasks
        only change the sequence's playback range of a graph job.
    """
    sequence = unreal.load_asset(str(job.sequence.export_text()))
    if not sequence:
        return None
    start, end = sequence.get_playback_start(), sequence.get_playback_end()
    if is_using_basic_configuration(job):
        config = job.get_basic_config()
        if config.get_editor_property("override_custom_start_frame"):
            start = config.custom_start_frame
        if config.get_editor_property("override_custom_end_frame"):
            end = config.custom_end_frame
        return start, end, True
    if job.is_using_graph_configuration():
        params = graph_resolve_params(job, job.get_graph_preset())
        output_settings = params and graph_output_settings(params.evaluated_config)
        custom = False
        for bound in ("start", "end"):
            value = output_settings and output_settings.get_editor_property(f"custom_playback_range_{bound}")
            if (
                value
                and output_settings.get_editor_property(f"override_custom_playback_range_{bound}")
                and value.type == unreal.MovieGraphSequenceRangeType.CUSTOM
            ):
                custom = True
                start, end = (value.value, end) if bound == "start" else (start, value.value)
        return start, end, not custom
    output_setting = job.get_configuration().find_setting_by_class(unreal.MoviePipelineOutputSetting)
    if output_setting and output_setting.use_custom_playback_range:
        start, end = output_setting.custom_start_frame, output_setting.custom_end_frame
    return start, end, True


def set_frame_range(job, start, end):
    """
    Makes a job render the frames from start up to end

    A graph job renders the playback range of its sequence, which is changed
    on the sequence this editor has loaded and never saved.

    :param job: unreal.MoviePipelineExecutorJob
    :param int start: First frame, in the display rate of the sequence
    :param int end: The frame after the last
    """
    if is_using_basic_configuration(job):
        config = job.get_basic_config()
        config.set_editor_property("override_custom_start_frame", True)
        config.set_editor_property("override_custom_end_frame", True)
        config.custom_start_frame = start
        config.custom_end_frame = end
    elif job.is_using_graph_configuration():
        sequence = unreal.load_asset(str(job.sequence.export_text()))
        # The start can't be after the end, not even between the two calls
        if start >= sequence.get_playback_end():
            sequence.set_playback_end(end)
            sequence.set_playback_start(start)
        else:
            sequence.set_playback_start(start)
            sequence.set_playback_end(end)
    else:
        output_setting = job.get_configuration().find_or_add_setting_by_class(unreal.MoviePipelineOutputSetting)
        output_setting.use_custom_playback_range = True
        output_setting.custom_start_frame = start
        output_setting.custom_end_frame = end


# File extensions of Movie Render Queue's output settings, by class name. The
# command line encoder takes its extension from the project settings.
OUTPUT_EXTENSIONS = {
    "MoviePipelineImageSequenceOutput_EXR": "exr",
    "MoviePipelineImageSequenceOutput_PNG": "png",
    "MoviePipelineImageSequenceOutput_JPG": "jpg",
    "MoviePipelineImageSequenceOutput_BMP": "bmp",
    "MoviePipelineAppleProResOutput": "mov",
    "MoviePipelineAvidDNxOutput": "mxf",
    "MoviePipelineMP4EncoderOutput": "mp4",
}
VIDEO_EXTENSIONS = ("mov", "mxf", "mp4")
VERSION_TOKEN = re.compile(r"\{version\}", re.IGNORECASE)


def graph_output_settings(evaluated_graph):
    """
    Returns the Global Output Settings of an evaluated Movie Render Graph

    :param evaluated_graph: unreal.MovieGraphEvaluatedConfig
    :return: unreal.MovieGraphGlobalOutputSettingNode, or None
    """
    return evaluated_graph.get_setting_for_branch(unreal.MovieGraphGlobalOutputSettingNode, "Globals", True, True)


def graph_resolve_params(job, graph):
    """
    Returns the parameters Unreal resolves the file names of a Movie Render
    Graph job with

    :param job: Movie pipeline executor job using a graph
    :param graph: The graph the job renders with
    :return: unreal.MovieGraphFilenameResolveParams, or None when the graph
        can't be evaluated
    """
    context = unreal.MovieGraphTraversalContext()
    context.job = job
    evaluated_graph, error = graph.create_flattened_graph(context)
    if not evaluated_graph:
        unreal.log_warning(f"Could not evaluate the render graph: {error}")
        return None

    params = unreal.MovieGraphFilenameResolveParams()
    params.job = job
    params.evaluated_config = evaluated_graph
    params.initialization_time = unreal.MathLibrary.utc_now()
    identifier = params.render_data_identifier
    identifier.root_branch_name = "Globals"
    params.render_data_identifier = identifier
    return params


def resolve_graph_output_directory(job, graph, directory=None):
    """
    Resolves the output directory of a Movie Render Graph job

    Unreal's own resolve_output_directory_from_job fails for graph jobs
    in Unreal Engine 5.8, because it resolves the version number before
    it sets the evaluated graph. This does the same in working order.

    :param job: Movie pipeline executor job using a graph
    :param graph: The graph the job renders with
    :param str directory: Directory to resolve instead of the graph's own
    :return: Output directory with forward slashes, or an empty string
    """
    params = graph_resolve_params(job, graph)
    if not params:
        return ""

    if not directory:
        output_settings = graph_output_settings(params.evaluated_config)
        if not output_settings:
            return ""
        directory = output_settings.output_directory.path

    params.version = unreal.MovieGraphLibrary.resolve_version_number(params, False)

    directory, _ = unreal.MovieGraphLibrary.resolve_filename_format_arguments(directory, params)
    return os.path.normpath(directory).replace("\\", "/")


def classic_resolve_params(job, shot, initialization_time=None):
    """
    Returns the parameters Unreal resolves the file names of a shot of a
    classic job with

    :param job: unreal.MoviePipelineExecutorJob with a classic configuration
    :param shot: unreal.MoviePipelineExecutorShot
    :param initialization_time: unreal.DateTime of the render, or now
    :return: unreal.MoviePipelineFilenameResolveParams
    """
    params = unreal.MoviePipelineFilenameResolveParams()
    params.job = job
    params.shot_override = shot
    params.camera_name_override = shot.inner_name
    params.shot_name_override = shot.outer_name
    params.initialization_time = initialization_time or unreal.MathLibrary.utc_now()
    return params


def resolve_next_version(job, path):
    """
    Resolves the version a job renders as next, the way Unreal does when a
    render starts: one higher than the highest vNNN next to the folder of the
    {version} token, or the job's own version when auto versioning is off

    :param job: unreal.MoviePipelineExecutorJob
    :param str path: Output path with a {version} token
    :return: int, -1 when it can't be resolved
    """
    version = -1
    graph = unreal.MoviePipelineDeadlineLibrary.get_graph_config(job)
    if graph:
        params = graph_resolve_params(job, graph)
        if not params:
            return version
        params.file_name_override = path
        # Unreal takes the highest version of all branches
        for branch in params.evaluated_config.get_branch_names():
            identifier = params.render_data_identifier
            identifier.root_branch_name = branch
            params.render_data_identifier = identifier
            version = max(version, unreal.MovieGraphLibrary.resolve_version_number(params, True))
        return version

    for shot in job.shot_info:
        if not shot.enabled:
            continue
        params = classic_resolve_params(job, shot)
        params.file_name_override = path
        version = max(version, unreal.MoviePipelineLibrary.resolve_version_number(params, True))
    return version


def get_file_name_format(job):
    """
    Returns the file name format a classic job renders with, before Unreal
    resolves its {tokens}

    :param job: unreal.MoviePipelineExecutorJob with a classic configuration
    :return: str
    """
    override = getattr(job, "filename_format_override", "")
    if override:
        return override
    return job.get_configuration().find_or_add_setting_by_class(unreal.MoviePipelineOutputSetting).file_name_format


def pin_output_version(job, directory, file_name_format=""):
    """
    Puts the version a job renders as into its output directory and file
    name format

    Unreal resolves {version} when a render starts, so each task of a job on
    the farm would pick a version of its own. With the version resolved once
    when submitting, all tasks write to the same folder, which Deadline then
    knows from the start.

    :param job: unreal.MoviePipelineExecutorJob
    :param str directory: Output directory, before Unreal resolves its {tokens}
    :param str file_name_format: File name format, before Unreal resolves its
        {tokens}
    :return: tuple of the directory and file name format with the version, or
        as they were when they have no {version} token
    """
    path = unreal.Paths.combine([directory, file_name_format]) if file_name_format else directory
    if not path or not VERSION_TOKEN.search(path):
        return directory, file_name_format
    version = resolve_next_version(job, path)
    if version < 0:
        unreal.log_warning(f"Could not resolve the version of `{job.job_name}`, each task picks its own.")
        return directory, file_name_format
    # The format Unreal gives {version}
    version_name = f"v{version:03d}"
    return VERSION_TOKEN.sub(version_name, directory), VERSION_TOKEN.sub(version_name, file_name_format)


def resolve_output_file(job, shot, extension, directory, file_name_format, initialization_time=None):
    """
    Resolves the files a classic job writes for a shot, with # for the frame
    number like Deadline shows image sequences

    :param job: unreal.MoviePipelineExecutorJob with a classic configuration
    :param shot: unreal.MoviePipelineExecutorShot to resolve the names for
    :param str extension: File extension, without the dot
    :param str directory: Output directory, with its {tokens}
    :param str file_name_format: File name format, with its {tokens}
    :param initialization_time: unreal.DateTime of the render, or now
    :return: list[str] of paths with forward slashes
    """
    output_settings = job.get_configuration().find_or_add_setting_by_class(unreal.MoviePipelineOutputSetting)

    resolve_params = classic_resolve_params(job, shot, initialization_time)
    resolve_params.zero_pad_frame_number_count = output_settings.zero_pad_frame_numbers
    # A video is one file per shot, without frame numbers
    frame_number = "" if extension in VIDEO_EXTENSIONS else "#" * int(output_settings.zero_pad_frame_numbers)
    resolve_params.file_name_format_overrides["frame_number"] = frame_number
    resolve_params.file_name_format_overrides["ext"] = extension

    path, _ = unreal.MoviePipelineLibrary.resolve_filename_format_arguments(
        unreal.Paths.combine([directory, file_name_format]), resolve_params
    )
    paths = [path] if isinstance(path, str) else list(path)
    return [os.path.normpath(p).replace("\\", "/") for p in paths]


def resolve_output_paths(job, directory=None, file_name_format=None):
    """
    Resolves where a job will write, before it renders, with its output
    overrides. Graph and Basic jobs only give their directory.

    Version and time tokens can resolve differently on the worker, which
    reports the paths it really wrote while it renders.

    :param job: unreal.MoviePipelineExecutorJob
    :param str directory: Output directory to resolve instead of the job's
    :param str file_name_format: File name format to resolve instead of the
        job's
    :return: list of (directory, file name) tuples, the file name empty for
        a directory only
    """
    directory = directory or get_output_directory(job)
    graph = unreal.MoviePipelineDeadlineLibrary.get_graph_config(job)
    if graph:
        resolved = resolve_graph_output_directory(job, graph, directory)
        return [(resolved, "")] if resolved else []

    configuration = job.get_configuration()
    file_name_format = file_name_format or get_file_name_format(job)
    extensions = []
    for setting in configuration.get_all_settings():
        if not setting.is_enabled():
            continue
        name = setting.get_class().get_name()
        if name == "MoviePipelineCommandLineEncoder":
            encoder = unreal.get_default_object(unreal.MoviePipelineCommandLineEncoderSettings)
            extensions.append(encoder.output_file_extension)
        elif name in OUTPUT_EXTENSIONS:
            extensions.append(OUTPUT_EXTENSIONS[name])

    paths = []
    for shot in job.shot_info:
        if not shot.enabled:
            continue
        for extension in extensions:
            for path in resolve_output_file(job, shot, extension, directory, file_name_format):
                if os.path.split(path) not in paths:
                    paths.append(os.path.split(path))
    return paths


# Global Output Settings nodes added by update_graph_output, by graph path
_graph_output_nodes = {}


def update_graph_output(graph, output_dir=None, output_filename=None):
    """
    Overrides the output directory and filename format of a Movie Render Graph

    The graph is changed in memory only, it is never saved. The output
    directory goes on a Global Output Settings node in front of the graph's
    output, which wins over the graph's own. The filename format is set on
    every file output node of the graph and its subgraphs, as the graph has
    no single setting for it.

    :param graph: unreal.MovieGraphConfig of the job
    :param str output_dir: Output directory for renders
    :param str output_filename: Output filename format
    """
    # insert_before is new in Unreal Engine 5.8
    if not hasattr(graph, "insert_before"):
        unreal.log_warning(
            "The output overrides of Movie Render Graph jobs need Unreal Engine 5.8 or newer. "
            "The job renders to the output of its graph."
        )
        return

    if output_dir:
        # Reuse the node added for an earlier task of this job, unless the
        # graph was reloaded or the node removed since
        node = _graph_output_nodes.get(graph.get_path_name())
        if not (
            node
            and unreal.SystemLibrary.is_valid(node)
            and node in graph.get_nodes_for_branch(unreal.MovieGraphGlobalOutputSettingNode, "Globals", False)
        ):
            node = graph.insert_before(
                graph.get_output_node(), unreal.MovieGraphGlobalOutputSettingNode, "Globals"
            )
            if not node:
                raise RuntimeError(f"Could not add the output directory to the render graph `{graph.get_name()}`.")
            _graph_output_nodes[graph.get_path_name()] = node
        directory = unreal.DirectoryPath()
        directory.set_editor_property("path", output_dir)
        node.set_editor_property("override_output_directory", True)
        node.set_editor_property("output_directory", directory)

    if output_filename:
        for node in _graph_file_output_nodes(graph, set()):
            node.set_editor_property("override_file_name_format", True)
            node.set_editor_property("file_name_format", output_filename)


def _graph_file_output_nodes(graph, visited):
    """
    Returns the file output nodes of a graph and its subgraphs

    :param graph: unreal.MovieGraphConfig
    :param set visited: Paths of the graphs already searched
    :return: list of unreal.MovieGraphFileOutputNode
    """
    if not graph or graph.get_path_name() in visited:
        return []
    visited.add(graph.get_path_name())
    nodes = []
    branches = {"Globals"} | {output.get_member_name() for output in graph.get_outputs()}
    for branch in branches:
        for node in graph.get_nodes_for_branch(unreal.MovieGraphFileOutputNode, branch, False):
            if node not in nodes:
                nodes.append(node)
        for subgraph in graph.get_nodes_for_branch(unreal.MovieGraphSubgraphNode, branch, False):
            nodes.extend(
                node for node in _graph_file_output_nodes(subgraph.get_subgraph_asset(), visited)
                if node not in nodes
            )
    return nodes


def enable_shots(job, shots):
    """
    Enables the given shots of a job and disables the others

    A shot is found by its name or the name of its camera. Fails when one of
    the shots isn't in the job, so a task doesn't finish without rendering
    them, for example after the sequence changed since it was submitted.

    :param job: unreal.MoviePipelineExecutorJob
    :param list shots: Names of the shots to render
    """
    found = set()
    for shot in job.shot_info:
        names = {shot.inner_name, shot.outer_name} & set(shots)
        shot.enabled = bool(names)
        found |= names
        if not names:
            unreal.log_warning(f"Disabling shot `{shot.outer_name}` from current render job `{job.job_name}`")

    missing = [shot for shot in shots if shot not in found]
    if missing:
        raise RuntimeError(
            f"The shots {missing} are not in the job `{job.job_name}`. Was the sequence changed after the job was "
            f"submitted? The job's shots are {[shot.outer_name for shot in job.shot_info]}."
        )


def update_queue(
    jobs=None,
    shots=None,
    all_shots=False,
    user=None,
):
    """
    This function configures and renders a job based on the arguments

    :param list jobs: MRQ jobs to render
    :param list shots: Shots to render from jobs
    :param bool all_shots: Flag for rendering all shots
    :param str user: Render user
    """

    # Fail instead of finishing without rendering a shot that isn't in the
    # queue, for example after its sequence changed since it was submitted
    if shots:
        names = {
            name
            for job in movie_pipeline_queue.get_jobs()
            for shot in job.shot_info
            for name in (shot.inner_name, shot.outer_name)
        }
        missing = [shot for shot in shots if shot not in names]
        if missing:
            raise RuntimeError(f"The shots {missing} are not in the queue. Was it changed after the job was submitted?")

    # Iterate over all the jobs and make sure the jobs we want to
    # render are enabled.
    # All jobs that are not going to be rendered will be disabled if the
    # job enabled attribute is not set or their shots disabled.
    # The expectation is, If a job name is specified, we want to render the
    # current state of that job.
    # If a shot list is specified, we want to only render that shot alongside
    # any other whole jobs (job states) that are explicitly specified,
    # else other jobs or shots that are not
    # needed are disabled
    for job in movie_pipeline_queue.get_jobs():
        enable_job = False

        # Get a list of jobs to enable.
        # This will enable jobs in their current queue state awaiting other
        # modifications if shots are provided, if only the job name is
        # specified, the job will be rendered in its current state
        if jobs and (job.job_name in jobs):
            enable_job = True

        # If we are told to render all shots. Enable all shots for all jobs
        if all_shots:
            for shot in job.shot_info:
                shot.enabled = True

            # set the user for the current job
            job.author = user or getuser()

            # Set the job to enabled and move on to the next job
            job.set_is_enabled(True)

            continue

        # If we have a list of shots, go through the shots associated
        # with this job, enable the shots that need to be rendered and
        # disable the others
        if shots and (not enable_job):
            for shot in job.shot_info:
                if shot.inner_name in shots or (shot.outer_name in shots):
                    shot.enabled = True
                    enable_job = True
                else:
                    unreal.log_warning(
                        f"Disabling shot `{shot.inner_name}` from current render job `{job.job_name}`"
                    )
                    shot.enabled = False

        if enable_job:
            # Set the author on the job
            job.author = user or getuser()

        # Set the state of the job by enabling or disabling it.
        job.set_is_enabled(enable_job)
