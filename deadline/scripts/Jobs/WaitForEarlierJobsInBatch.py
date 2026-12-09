#  Copyright Epic Games, Inc. All Rights Reserved

from DeadlineUI.Controls.Scripting.DeadlineScriptDialog import (
    DeadlineScriptDialog,
)
from Deadline.Scripting import MonitorUtils, RepositoryUtils


def jobs_to_wait_for(job, batch, selected):
    """
    Returns the ids of the jobs a job waits for

    Those are the jobs submitted before it in its batch, after the selected
    job before it. With several stitch jobs selected, each then waits for its
    own tiles.

    :param job: Job
    :param list batch: Every job in the job's batch
    :param list selected: The selected jobs
    :return: list of job ids
    """
    submitted = job.JobSubmitDateTime.Ticks
    since = max(
        (
            other.JobSubmitDateTime.Ticks
            for other in selected
            if other.JobBatchName == job.JobBatchName and other.JobSubmitDateTime.Ticks < submitted
        ),
        default=-1,
    )
    return [other.JobId for other in batch if since < other.JobSubmitDateTime.Ticks < submitted]


def __main__(*args):
    """
    Makes each selected job wait for the jobs submitted before it in its
    batch, back to the selected job before it

    A job that reads what the jobs before it wrote, like a stitch job that
    reads tiles, can then not start before they are done. Dependencies on
    other jobs of the batch are replaced, so the script can be run again. A
    job that hasn't started yet is set to pending, so Deadline starts it when
    they are done.
    """
    dialog = DeadlineScriptDialog()
    jobs = list(RepositoryUtils.GetJobs(True))
    selected = list(MonitorUtils.GetSelectedJobs())
    lines = []
    for job in sorted(selected, key=lambda job: job.JobSubmitDateTime.Ticks):
        if not job.JobBatchName:
            lines.append("{name}: not in a batch, left as it was".format(name=job.JobName))
            continue
        batch = [other for other in jobs if other.JobBatchName == job.JobBatchName]
        ids = jobs_to_wait_for(job, batch, selected)
        if not ids:
            lines.append("{name}: no jobs before it, left as it was".format(name=job.JobName))
            continue
        batch_ids = {other.JobId for other in batch}
        job.SetJobDependencyIDs([job_id for job_id in job.JobDependencyIDs if job_id not in batch_ids] + ids)
        job.JobResumeOnCompleteDependencies = True
        RepositoryUtils.SaveJob(job)
        # A job that started or finished keeps its state, so its work is not
        # thrown away
        state = ""
        if job.JobStatus == "Active" and not job.JobRenderingTasks and not job.JobCompletedTasks:
            RepositoryUtils.PendJob(job)
        elif job.JobStatus != "Pending":
            state = ", kept as {status} since it already started".format(status=job.JobStatus)
        lines.append("{name}: waits for {count} jobs{state}".format(name=job.JobName, count=len(ids), state=state))
    dialog.ShowMessageBox("\n".join(lines) or "No jobs selected.", "Wait For Earlier Jobs In Batch")
