# Copyright Epic Games, Inc. All Rights Reserved

"""
This script handles processing manifest files for rendering in MRQ
"""

import unreal
from getpass import getuser
from pathlib import Path

from .render_queue_jobs import render_jobs
from .utils import enable_shots, movie_pipeline_queue, set_frame_range


def setup_manifest_parser(subparser):
    """
    This method adds a custom execution function and args to a subparser

    :param subparser: Subparser for processing manifest files
    """
    # Movie pipeline manifest file from disk
    subparser.add_argument(
        "manifest", type=Path, help="Full local path to a MRQ manifest file."
    )

    # Add option to only load the contents of the manifest file. By default,
    # this will render after loading the manifest file
    subparser.add_argument(
        "--load",
        action="store_true",
        help="Only load the contents of the manifest file. "
        "By default the manifest will be loaded and rendered.",
    )

    # Function to process arguments
    subparser.set_defaults(func=_process_args)


def render_queue_manifest(
    manifest,
    load_only=False,
    shots=None,
    user=None,
    is_remote=False,
    is_cmdline=False,
    remote_batch_name=None,
    remote_job_preset=None,
    executor_instance=None,
    output_dir_override=None,
    output_filename_override=None,
    job_index=0,
    frames=None
):
    """
    Function to execute a render using a manifest file

    :param str manifest: Manifest file to render
    :param bool load_only: Only load the manifest file
    :param list shots: Shots to render from the queue
    :param str user: Render user
    :param bool is_remote: Flag to determine if the jobs should be rendered remote
    :param bool is_cmdline: Flag to determine if the job is a commandline job
    :param str remote_batch_name: Batch name for remote renders
    :param str remote_job_preset: Remote render preset library
    :param executor_instance: Movie Pipeline executor instance
    :param str output_dir_override: Movie Pipeline output directory override
    :param str output_filename_override: Movie Pipeline filename format override
    :param int job_index: The job of the manifest to render. The manifest of
        a Deadline job holds every queue job that its tasks render.
    :param list frames: First frame and the frame after the last to render,
        or None for the job's own frames
    :return: MRQ Executor
    """
    # The queue subsystem behaves like a singleton so
    # clear all the jobs in the current queue.
    movie_pipeline_queue.delete_all_jobs()

    # Manifest args returns a Pathlib object, get the results as a string and
    # load the manifest
    movie_pipeline_queue.copy_from(
        unreal.MoviePipelineLibrary.load_manifest_file_from_string(manifest)
    )

    # If we only want to load the manifest file, then exit after loading
    # the manifest.
    # If we want to shut down the editor as well, then do so
    if load_only:

        if is_cmdline:
            unreal.SystemLibrary.quit_editor()

        return None

    jobs = movie_pipeline_queue.get_jobs()
    if job_index >= len(jobs):
        raise RuntimeError(f"The manifest has {len(jobs)} jobs, so it has no job {job_index}.")
    render_job = jobs[job_index]
    for job in jobs:
        if job != render_job:
            movie_pipeline_queue.delete_job(job)

    # Render the job even when it was unchecked in the queue
    render_job.set_is_enabled(True)

    # Set the author on the job
    render_job.author = user or getuser()

    # Without a shot list, render all the shots in the sequence
    if shots:
        enable_shots(render_job, shots)

    if frames:
        set_frame_range(render_job, *frames)

    try:
        # Execute the render.
        # This will execute the render based on whether its remote or local
        executor = render_jobs(
            is_remote,
            remote_batch_name=remote_batch_name,
            remote_job_preset=remote_job_preset,
            executor_instance=executor_instance,
            is_cmdline=is_cmdline,
            output_dir_override=output_dir_override,
            output_filename_override=output_filename_override
        )

    except Exception as err:
        unreal.log_error(
            f"An error occurred executing the render.\n\tError: {err}"
        )
        raise

    return executor


def _process_args(args):
    """
    Function to process the arguments for the manifest subcommand
    :param args: Parsed Arguments from parser
    """
    # This is a Path object
    # Convert to string representation
    manifest = args.manifest.as_posix()

    return render_queue_manifest(
        manifest,
        load_only=args.load,
        shots=args.shots,
        user=args.user,
        is_remote=args.remote,
        is_cmdline=args.cmdline,
        remote_batch_name=args.batch_name,
        remote_job_preset=args.deadline_job_preset,
        output_dir_override=args.output_override,
        output_filename_override=args.filename_override
    )
