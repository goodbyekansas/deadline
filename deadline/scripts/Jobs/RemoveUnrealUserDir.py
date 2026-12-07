#  Copyright Epic Games, Inc. All Rights Reserved

import re

from DeadlineUI.Controls.Scripting.DeadlineScriptDialog import (
    DeadlineScriptDialog,
)
from Deadline.Scripting import MonitorUtils, RepositoryUtils


PLUGIN = "UnrealEngine5"
USER_DIR = re.compile(
    r"""-userdir=("[^"]*"|'[^']*'|\S+)"""
    r"""|"-ini:Engine:\[VirtualTextureChunkDDCCache\]:Path=[^"]*\""""
    r"""|-ini:Engine:\[VirtualTextureChunkDDCCache\]:Path=\S+""",
    re.IGNORECASE,
)


def remove_user_dir(arguments):
    """
    Removes -UserDir and the virtual texture cache path from Unreal arguments

    :param str arguments: Unreal command line arguments
    :return: The arguments without them
    """
    return " ".join(USER_DIR.sub("", arguments).split())


def jobs_and_their_batches(jobs):
    """
    Returns the jobs with every other job of their batches

    A queue submitted with remote rendering puts all its jobs in one batch.

    :param list jobs: Selected jobs
    :return: list of jobs
    """
    batches = {job.JobBatchName for job in jobs if job.JobBatchName}
    if not batches:
        return list(jobs)
    ids = {job.JobId for job in jobs}
    return list(jobs) + [
        job for job in RepositoryUtils.GetJobs(True) if job.JobBatchName in batches and job.JobId not in ids
    ]


def __main__(*args):
    """
    Removes -UserDir from the selected jobs and the other jobs of their
    batches, so every worker uses its own

    Jobs submitted by an editor that a worker started, such as the jobs of a
    queue submitted with remote rendering, got that worker's -UserDir. Other
    workers then can't create its folder and Unreal stops.
    """
    dialog = DeadlineScriptDialog()
    changed = []
    for job in jobs_and_their_batches(MonitorUtils.GetSelectedJobs()):
        if job.JobPlugin != PLUGIN:
            continue
        arguments = job.GetJobPluginInfoKeyValue("CommandLineArguments")
        fixed = remove_user_dir(arguments)
        if fixed != " ".join(arguments.split()):
            job.SetJobPluginInfoKeyValue("CommandLineArguments", fixed)
            RepositoryUtils.SaveJob(job)
            changed.append(job.JobName)

    if changed:
        message = (
            "Removed -UserDir from {count} jobs. Requeue their failed tasks to "
            "render them again:\n{jobs}".format(count=len(changed), jobs="\n".join(changed))
        )
    else:
        message = "None of the selected {plugin} jobs have a -UserDir.".format(plugin=PLUGIN)
    dialog.ShowMessageBox(message, "Remove Unreal UserDir")
