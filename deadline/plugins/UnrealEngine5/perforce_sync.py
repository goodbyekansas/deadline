#  Copyright Epic Games, Inc. All Rights Reserved

"""
Syncs a Perforce workspace on a Deadline worker before Unreal starts.

Each worker keeps one workspace per stream or depot path, so later jobs only
sync the files that changed since the last one.
"""

import os
import re
import subprocess


def safe_name(text):
    """
    Turns text into something Perforce accepts in a workspace name

    :param str text: Text such as a stream path or a worker name
    :return: Text with only letters, digits, dots, dashes and underscores
    """
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", text).strip("_")


def run_p4(executable, port, user, *args, input_text=None, log=print):
    """
    Runs a p4 command

    :param str executable: The p4 command line client
    :param str port: Perforce server, P4PORT, or empty to use the environment
    :param str user: Perforce user, or empty to use P4USER
    :param args: p4 global options, command and arguments
    :param str input_text: Text to send to the command's input
    :param log: Function that logs a message
    :return: The command's output
    """
    command = [executable]
    if port:
        command += ["-p", port]
    if user:
        command += ["-u", user]
    command += list(args)
    log(f"Running `{' '.join(command)}`")
    result = subprocess.run(command, input=input_text, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(
            f"`{' '.join(command)}` failed: {(result.stderr or result.stdout).strip()}"
        )
    return result.stdout


def latest_changelist(executable, port, user, source, log=print):
    """
    Returns the latest submitted changelist of a stream or depot path

    :param str executable: The p4 command line client
    :param str port: Perforce server, P4PORT
    :param str user: Perforce user, or empty to use P4USER
    :param str source: Stream or depot path, such as //Project/main
    :param log: Function that logs a message
    :return: Changelist number
    """
    output = run_p4(
        executable, port, user, "-ztag", "changes", "-m1", "-s", "submitted",
        f"{source.rstrip('/')}/...", log=log,
    )
    for line in output.splitlines():
        if line.startswith("... change "):
            return line.split()[2]
    raise RuntimeError(f"`{source}` has no submitted changelists.")


class PerforceWorkspace:
    """
    A Perforce workspace that belongs to one Deadline worker
    """

    def __init__(self, executable, port, user, name, root, log=print):
        """
        Constructor

        :param str executable: The p4 command line client
        :param str port: Perforce server, P4PORT
        :param str user: Perforce user, or empty to use P4USER
        :param str name: Workspace name
        :param str root: Workspace root directory
        :param log: Function that logs a message
        """
        self.executable = executable
        self.port = port
        self.user = user
        self.name = name
        self.root = root
        self.log = log

    def run(self, *args, input_text=None):
        """
        Runs a p4 command in this workspace

        :param args: p4 command and its arguments
        :param str input_text: Text to send to the command's input
        :return: The command's output
        """
        return run_p4(
            self.executable, self.port, self.user, "-c", self.name, *args,
            input_text=input_text, log=self.log,
        )

    def create(self, stream="", depot_path=""):
        """
        Creates the workspace, or updates it if it already exists

        :param str stream: Stream to map, such as //Project/main
        :param str depot_path: Depot path to map when there is no stream
        """
        if stream:
            spec = self.run("client", "-o", "-S", stream, self.name)
        else:
            spec = self.run("client", "-o", self.name)
            spec = spec.split("\nView:")[0] + (
                f"\nView:\n\t{depot_path.rstrip('/')}/... //{self.name}/...\n"
            )

        spec = re.sub(r"(?m)^Root:.*$", f"Root:\t{self.root}", spec)
        # Workers own their files, so syncs may overwrite whatever Unreal
        # wrote into the workspace.
        spec = re.sub(
            r"(?m)^Options:.*$",
            "Options:\tallwrite clobber nocompress unlocked nomodtime rmdir",
            spec,
        )
        self.run("client", "-i", input_text=spec)

    def revert(self):
        """
        Reverts every file open in the workspace, such as unshelved files
        """
        self.run("revert", f"//{self.name}/...")

    def sync(self, changelist, force=False):
        """
        Syncs the workspace to a changelist

        :param str changelist: Submitted changelist number
        :param bool force: Sync every file again, to repair a broken workspace
        """
        self.run("sync", "-q", *(["-f"] if force else []), f"//{self.name}/...@{changelist}")

    def unshelve(self, changelist):
        """
        Unshelves files from a shelved changelist into the workspace

        :param str changelist: Shelved changelist number
        """
        self.run("unshelve", "-f", "-s", changelist)


def sync_workspace(
    executable,
    port,
    user,
    name_template,
    root_template,
    worker,
    changelist,
    stream="",
    depot_path="",
    shelved_changelist="",
    force=False,
    log=print,
):
    """
    Sets up a worker's workspace and syncs it to a job's changelist

    The templates can use `{worker}`, `{source}` (the stream or depot path)
    and, for the root, `{workspace}` (the workspace name).

    :param str executable: The p4 command line client
    :param str port: Perforce server, P4PORT
    :param str user: Perforce user, or empty to use P4USER
    :param str name_template: Template for the workspace name
    :param str root_template: Template for the workspace root
    :param str worker: Deadline worker name
    :param str changelist: Submitted changelist to sync to
    :param str stream: Stream to sync
    :param str depot_path: Depot path to sync when there is no stream
    :param str shelved_changelist: Shelved changelist to unshelve, or empty
    :param bool force: Sync every file again, to repair a broken workspace
    :param log: Function that logs a message
    :return: The synced workspace
    """
    if not (stream or depot_path):
        raise ValueError("A Perforce job needs a stream or a depot path.")

    tokens = {"worker": safe_name(worker), "source": safe_name(stream or depot_path)}
    name = safe_name(name_template.format(**tokens))
    root = os.path.expanduser(root_template.format(workspace=name, **tokens))

    workspace = PerforceWorkspace(executable, port, user, name, root, log)
    workspace.create(stream=stream, depot_path=depot_path)
    workspace.revert()
    workspace.sync(changelist, force=force)
    if shelved_changelist:
        workspace.unshelve(shelved_changelist)
    return workspace


def use_shared_copy(
    executable,
    port,
    user,
    root_template,
    workspace_template,
    worker,
    changelist,
    stream="",
    depot_path="",
    shelved_changelist="",
    log=print,
):
    """
    Checks a shared copy of the project that something else keeps synced

    The copy is used as it is, so a job fails when the copy has another
    changelist than the one the job was submitted from. The changelist of
    the copy comes from the workspace that syncs it.

    The templates can use `{worker}` and `{source}` (the stream or depot
    path).

    :param str executable: The p4 command line client
    :param str port: Perforce server, P4PORT
    :param str user: Perforce user, or empty to use P4USER
    :param str root_template: Template for the shared copy's directory
    :param str workspace_template: Template for the name of the workspace
        that syncs the shared copy
    :param str worker: Deadline worker name
    :param str changelist: Changelist the job was submitted from
    :param str stream: Stream of the job
    :param str depot_path: Depot path of the job when there is no stream
    :param str shelved_changelist: Shelved changelist of the job, or empty
    :param log: Function that logs a message
    :return: Directory of the shared copy
    """
    source = stream or depot_path
    if not source:
        raise ValueError("A Perforce job needs a stream or a depot path.")
    if shelved_changelist:
        raise ValueError(
            f"The job has shelved files in changelist {shelved_changelist}, which "
            f"can't be unshelved into a shared copy. Submit them, or submit the "
            f"job without shelving."
        )

    tokens = {"worker": safe_name(worker), "source": safe_name(source)}
    root = os.path.expanduser(root_template.format(**tokens))
    workspace = workspace_template.format(**tokens)
    if not workspace:
        raise ValueError(
            "Set the workspace that syncs the shared copy in the plugin "
            "settings, so workers can check its changelist."
        )

    output = run_p4(
        executable, port, user, "-ztag", "changes", "-m1", "-s", "submitted",
        f"{source.rstrip('/')}/...@{workspace}", log=log,
    )
    have = next(
        (line.split()[2] for line in output.splitlines() if line.startswith("... change ")),
        "",
    )
    if have != changelist:
        raise RuntimeError(
            f"The shared copy `{root}` is at changelist {have or 'none'}, but the "
            f"job was submitted from changelist {changelist}. Sync workspace "
            f"`{workspace}` to {changelist}, or submit the job again from {have}."
        )
    if not os.path.isdir(root):
        raise RuntimeError(f"Could not find the shared copy `{root}`.")
    return root
