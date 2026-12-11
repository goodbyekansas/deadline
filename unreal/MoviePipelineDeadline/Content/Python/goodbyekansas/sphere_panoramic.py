"""
Makes Sphere Panoramic's dome stitch jobs wait for their tile jobs on Deadline

Prepare Dome Render Jobs splits a job into tile jobs, which write tiles to a
tile folder, and stitch jobs, which read them, for each range of frames. The
last stitch job publishes the shot.
"""

import os

import unreal

import remote_executor


def dome_render_job(job):
    """
    Reads what Prepare Dome Render Jobs set on a queue job

    :param job: Queued job
    :return: tuple of the stage (`RenderTile` or `Stitch`) and the tile folder,
        or None for other jobs
    """
    graph = job.get_graph_preset() if job.is_using_graph_configuration() else None
    if not graph:
        return None
    variables = {variable.get_member_name(): variable for variable in graph.get_variables()}
    if "DomeStage" not in variables or "DomeRenderFolder" not in variables:
        return None
    overrides = job.get_or_create_variable_overrides(graph)
    folder = overrides.get_value_serialized_string(variables["DomeRenderFolder"])
    if not folder:
        return None
    stage = overrides.get_value_serialized_string(variables["DomeStage"]).split("::")[-1]
    return stage, folder


def stitch_dependencies(job, submitted):
    """
    Makes a stitch job wait for every job before it with the same tile folder

    Those are its own tile jobs and the earlier ranges, so the last stitch job
    only publishes once every frame is stitched.

    :param job: Queued job
    :param list[tuple] submitted: Queue jobs submitted before it, with their
        Deadline job ids
    :return: list of Deadline job ids
    """
    dome = dome_render_job(job)
    if not dome or dome[0] != "Stitch":
        return []
    return [job_id for other, job_id in submitted if (other_dome := dome_render_job(other)) and other_dome[1] == dome[1]]


def tile_folder_problems(job):
    """
    Says when tile jobs write where a stitch job on another worker can't read

    :param job: Queued job
    :return: list of str
    """
    dome = dome_render_job(job)
    if not dome:
        return []
    folder = dome[1]
    problem = remote_executor.output_directory_problem(folder)
    project = os.path.normcase(os.path.normpath(unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_dir())))
    if not problem and os.path.normcase(os.path.normpath(folder)).startswith(project):
        problem = "is in the project, so every worker writes its tiles into its own copy of the project."
    if not problem:
        return []
    return [
        f"the dome tile folder `{folder}` {problem} Set Tile Folder on the Dome Latlong "
        "Panoramic node to a shared folder and prepare the jobs again."
    ]


remote_executor.job_dependency_hooks.append(stitch_dependencies)
remote_executor.job_check_hooks.append(tile_folder_problems)
