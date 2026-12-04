# Copyright Epic Games, Inc. All Rights Reserved

# Built-In
import os
import subprocess
import logging
import tempfile

# Best-effort import for type annotations
try:
    from typing import Any, List, Optional, Tuple, Union
except ImportError:
    pass

logger = logging.getLogger("DeadlineCommand")

class DeadlineCommand:
    """
    Class to manage use of DeadlineCommand
    """
    def __init__(self):
        self.deadlineCommand = self._get_DeadlineCommand()

    def _get_DeadlineCommand(self):
        # type: () -> str
        deadlineBin = "" # type: str
        try:
            deadlineBin = os.environ['DEADLINE_PATH']
        except KeyError:
            #if the error is a key error it means that DEADLINE_PATH is not set. however Deadline command may be in the PATH or on OSX it could be in the file /Users/Shared/Thinkbox/DEADLINE_PATH
            pass
            
        # On OSX, we look for the DEADLINE_PATH file if the environment variable does not exist.
        if deadlineBin == "" and  os.path.exists( "/Users/Shared/Thinkbox/DEADLINE_PATH" ):
            with open( "/Users/Shared/Thinkbox/DEADLINE_PATH" ) as f:
                deadlineBin = f.read().strip()

        deadlineCommand = os.path.join(deadlineBin, "deadlinecommand") # type: str
        
        return deadlineCommand

    def _run(self, args):
        """
        Runs deadlinecommand and returns its output

        :param list args: Arguments after deadlinecommand
        :return: str, the standard output
        """
        args = [self.deadlineCommand] + args
        logger.debug(f"Running deadlinecommand with subprocess args: {args}")
        try:
            # A minute is plenty, while an unreachable repository would
            # otherwise freeze the editor
            result = subprocess.run(
                args, stdin=subprocess.DEVNULL, capture_output=True, timeout=60, encoding="utf-8", errors="replace"
            )
        except FileNotFoundError:
            raise RuntimeError(
                f"Could not find `{self.deadlineCommand}`. Install the Deadline client, or set DEADLINE_PATH to its "
                f"bin folder."
            )
        except subprocess.TimeoutExpired:
            raise RuntimeError("deadlinecommand did not answer within a minute. Can this machine reach the repository?")
        if result.returncode:
            raise RuntimeError(f"deadlinecommand failed: {(result.stdout + result.stderr).strip()}")
        return result.stdout

    def get_repository_path(self, subdir = None):
        args = ["-GetRepositoryPath"]
        if subdir:
            args.append(subdir)
        return self._run(args).replace("\r", "").replace("\n", "").replace("\\", "/")

    def get_pools(self):
        return [line.strip() for line in self._run(["-GetPoolNames"]).splitlines() if line.strip()]

    def get_groups(self):
        return [line.strip() for line in self._run(["-GetGroupNames"]).splitlines() if line.strip()]

    def submit_job(self, job_data):
        # cast dict to list of strings equivilent to job file and plugin file
        job_info = [k+'='+v.replace("\n","").replace("\r","").replace("\t","")+'\n' for k, v in job_data["JobInfo"].items()]
        plugin_info = [k+'='+v.replace("\n","").replace("\r","").replace("\t","")+'\n' for k, v in job_data["PluginInfo"].items()]

        with tempfile.NamedTemporaryFile(mode = "w", delete=False) as f_job, tempfile.NamedTemporaryFile(mode = "w", delete=False) as f_plugin:
            logger.debug(f"Creating temporary job file {f_job.name}")
            logger.debug(f"Creating temporary plugin file {f_plugin.name}")
            f_job.writelines(job_info)
            f_plugin.writelines(plugin_info)

            f_job.close()
            f_plugin.close()

        # On windows machines Temproary files cannot be opened by multiple processes so we cann use the delete=True flag and must clean up the tmp files ourselves.
        # https://docs.python.org/3/library/tempfile.html#tempfile.NamedTemporaryFile
        try:
            output = self._run(["-SubmitJob", f_job.name, f_plugin.name] + job_data.get("aux_files", []))
        finally:
            os.remove(f_job.name)
            os.remove(f_plugin.name)

        job_ids = [line.split("=", 1)[1].strip() for line in output.splitlines() if line.startswith("JobID=")]
        if not job_ids:
            # deadlinecommand says why the repository refused the job
            raise RuntimeError(f"Deadline did not accept the job: {output.strip()}")
        return job_ids[0]
