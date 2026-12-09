#  Copyright Epic Games, Inc. All Rights Reserved

from DeadlineUI.Controls.Scripting.DeadlineScriptDialog import (
    DeadlineScriptDialog,
)
from Deadline.Scripting import MonitorUtils, RepositoryUtils


def earlier_jobs_in_batch(job, jobs):
    """
    Returns the ids of the jobs submitted before a job in the same batch

    :param job: Job
    :param list jobs: Every job in the repository
    :return: list of job ids
    """
    submitted = job.JobSubmitDateTime.Ticks
    return [
        other.JobId
        for other in jobs
        if other.JobBatchName == job.JobBatchName
        and other.JobId != job.JobId
        and other.JobSubmitDateTime.Ticks < submitted
    ]


def __main__(*args):
    """
    Makes the selected jobs wait for every job submitted before them in their
    batch

    A job that reads what the jobs before it wrote, like a stitch job that
    reads tiles, can then not start before they are done. A job that hasn't
    started yet is set to pending, so Deadline starts it when they are done.
    """
    dialog = DeadlineScriptDialog()
    jobs = list(RepositoryUtils.GetJobs(True))
    lines = []
    for job in MonitorUtils.GetSelectedJobs():
        if not job.JobBatchName:
            lines.append("{name}: not in a batch, left as it was".format(name=job.JobName))
            continue
        ids = earlier_jobs_in_batch(job, jobs)
        if not ids:
            lines.append("{name}: the first job of its batch, left as it was".format(name=job.JobName))
            continue
        dependencies = list(job.JobDependencyIDs)
        job.SetJobDependencyIDs(dependencies + [job_id for job_id in ids if job_id not in dependencies])
        job.JobResumeOnCompleteDependencies = True
        RepositoryUtils.SaveJob(job)
        # A job that started or finished keeps its state, so its work is not
        # thrown away
        started = job.JobStatus != "Active" or job.JobRenderingTasks or job.JobCompletedTasks
        if not started:
            RepositoryUtils.PendJob(job)
        lines.append(
            "{name}: waits for {count} jobs{state}".format(
                name=job.JobName,
                count=len(ids),
                state=", kept as {status} since it already started".format(status=job.JobStatus) if started else "",
            )
        )
    dialog.ShowMessageBox("\n".join(lines) or "No jobs selected.", "Wait For Earlier Jobs In Batch")
