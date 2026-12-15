# Copyright Epic Games, Inc. All Rights Reserved

"""
Makes OWL 360 stitch jobs wait for their tile jobs on Deadline

Off World Live's Livestreaming Toolkit renders a high resolution 360 camera as
one queue job per face and tile, which write intermediate files, and a stitch
job that reads them. It submits them all at once, so without dependencies
Deadline can start the stitch before the tiles are rendered.
"""

# External
import unreal

import remote_executor


def owl_job(job):
    """
    Says what part of an OWL 360 render a queue job is

    :param job: Queued job
    :return: tuple of `Stitch` or `Tile` and the stitch's key, which is the
        intermediate folder and frame range that its tile jobs share, or None
        for other jobs
    """
    camera_pass_class = getattr(unreal, "OWL360CameraMoviePipelinePass", None)
    if not camera_pass_class or job.is_using_graph_configuration():
        return None
    config = job.get_configuration()
    camera_pass = config.find_setting_by_class(camera_pass_class)
    if not camera_pass:
        return None
    if isinstance(camera_pass, unreal.OWL360StitchPass):
        stage = "Stitch"
    elif isinstance(camera_pass, unreal.OWL360SingleFacePass):
        stage = "Tile"
    else:
        # The job the artist submits, which makes the others on the farm
        stage = "Launcher"
    output = config.find_setting_by_class(unreal.MoviePipelineOutputSetting)
    folder = camera_pass.get_editor_property("launcher").get_editor_property("output_directory_root").path
    return stage, (folder, output.custom_start_frame, output.custom_end_frame)


def stitch_dependencies(job, earlier):
    """
    Makes a stitch job wait for the tile jobs it stitches

    :param job: Queued job
    :param list earlier: Queue jobs before it
    :return: list of queue jobs
    """
    owl = owl_job(job)
    if not owl or owl[0] != "Stitch":
        return []
    return [other for other in earlier if owl_job(other) == ("Tile", owl[1])]


def intermediate_folder_problems(job):
    """
    Says when tile jobs write intermediates where the stitch job can't read them

    :param job: Queued job
    :return: list of str
    """
    owl = owl_job(job)
    if not owl or remote_executor.renders_on_one_worker(job):
        return []
    folder = owl[1][0]
    problem = remote_executor.output_directory_problem(folder)
    if not problem:
        return []
    return [
        f"the OWL intermediate output directory `{folder}` {problem} The stitch job "
        "may run on another worker, so set it to a shared folder or turn on Render Dependent Jobs On One Worker in "
        "the Deadline job preset."
    ]


remote_executor.job_dependency_hooks.append(stitch_dependencies)
remote_executor.job_check_hooks.append(intermediate_folder_problems)
