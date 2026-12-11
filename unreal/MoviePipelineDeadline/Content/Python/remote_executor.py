# Copyright Epic Games, Inc. All Rights Reserved

# Built-In
import fnmatch
import os
import re
import json
import time
import traceback
from collections import OrderedDict

# External
import unreal

from deadline_service import get_global_deadline_service_instance
from deadline_job import DeadlineJob
from deadline_utils import fill_empty_paths, get_deadline_info_from_preset
import perforce_job
from mrq_cli_modes import utils


def remove_local_arguments(arguments):
    """
    Removes arguments that only make sense for the submitting editor

    Editors are often started with -execcmds for local scripts, which should
    not run on the farm. Start commands for renders go through the MRQ
    settings instead. An editor that submits from a command prompt, with
    -run=pythonscript -script=..., would submit the job again on the worker,
    and its -nullrhi would leave the worker without a renderer. A -UserDir,
    with the virtual texture cache that goes with it, is a folder of the
    submitting machine, and workers choose their own.

    :param str arguments: Command line arguments
    :return: The arguments without -execcmds, -run, -script, -nullrhi,
        -UserDir and the virtual texture cache path
    """
    value = r"""=("[^"]*"|'[^']*'|\S+)"""
    texture_cache = r"""("-ini:Engine:\[VirtualTextureChunkDDCCache\]:Path=[^"]*"|-ini:Engine:\[VirtualTextureChunkDDCCache\]:Path=\S+)"""
    return re.sub(
        rf"-(execcmds|run|script|userdir){value}|-nullrhi\b|{texture_cache}", "", arguments, flags=re.IGNORECASE
    )


def leave_out_arguments(arguments, patterns):
    """
    Removes the arguments a Deadline Job Preset leaves out

    Movie Render Queue gives every job the submitting editor's command line,
    which can point at files only the submitter has, like ``-plugin`` for
    plugins installed for one user. Presets list those in Editor Arguments To
    Leave Out.

    :param list[str] arguments: Command line arguments, one per item
    :param patterns: Wildcard patterns for whole arguments, ignoring case,
        like ``-plugin=*pipeline-packages*``. A pattern without a value, like
        ``-plugin``, matches the argument with any value.
    :return: list[str], the arguments that match none of the patterns
    """
    patterns = [pattern.strip().lstrip("-").lower() for pattern in patterns if pattern.strip()]
    kept = []
    for argument in arguments:
        lowered = argument.lstrip("-").lower()
        if any(
            fnmatch.fnmatchcase(lowered, pattern + suffix)
            for pattern in patterns
            for suffix in ("", "=*", ":*")
        ):
            unreal.log(f"Leaving out `{argument}`, which the job's preset leaves out")
        else:
            kept.append(argument)
    return kept


def output_directory_problem(directory):
    """
    Says why workers can't write renders where everyone finds them

    :param str directory: Output directory, before Unreal resolves its {tokens}
    :return: str, or empty when the directory looks shared
    """
    if not directory:
        return ""
    if "{project_dir}" in directory:
        return "is in the project, so every worker renders into its own copy of the project."
    if not (os.path.isabs(directory) or re.match(r"^([A-Za-z]:)?[\\/]", directory)):
        return "is relative, so every worker renders into a folder of its own."
    drive = re.match(r"^([A-Za-z]:)[\\/]?", directory)
    if drive and os.name == "nt":
        import ctypes

        # 2 is a removable and 3 a fixed drive. Mapped network drives are 4.
        if ctypes.windll.kernel32.GetDriveTypeW(f"{drive.group(1)}\\") in (2, 3):
            return f"is on this computer's own drive {drive.group(1)}, which workers don't have."
    return ""


# Other plugins append functions to these lists, from their init_unreal.py, to
# take part in submissions without changes to this plugin.
#
# job_dependency_hooks: f(job, submitted) -> list of Deadline job ids that the
# queue job `job` waits for. `submitted` holds a (queue job, Deadline job id)
# tuple for each job submitted before it from the same queue.
job_dependency_hooks = []
# job_check_hooks: f(job) -> list of problems with the queue job, shown to the
# artist before submitting like the checks below.
job_check_hooks = []


@unreal.uclass()
class MoviePipelineDeadlineRemoteExecutor(unreal.MoviePipelineExecutorBase):
    """
    This class defines the editor implementation for Deadline (what happens when you
    press 'Render (Remote)', which is in charge of taking a movie queue from the UI
    and processing it into something Deadline can handle.
    """

    # The queue we are working on, null if no queue has been provided.
    pipeline_queue = unreal.uproperty(unreal.MoviePipelineQueue)
    job_ids = unreal.uproperty(unreal.Array(str))

    # A MoviePipelineExecutor implementation must override this.
    @unreal.ufunction(override=True)
    def execute(self, pipeline_queue):
        """
        This is called when the user presses Render (Remote) in the UI. We will
        split the queue up into multiple jobs. Each job will be submitted to
        deadline separately, with each shot within the job split into one Deadline
        task per shot.
        """

        unreal.log(f"Asked to execute Queue: {pipeline_queue}")
        unreal.log(f"Queue has {len(pipeline_queue.get_jobs())} jobs")

        # Don't try to process empty/null Queues, no need to send them to
        # Deadline.
        if not pipeline_queue or (not pipeline_queue.get_jobs()):
            self.on_executor_finished_impl()
            return

        # The user must save their work and check it in so that Deadline
        # can sync it.
        dirty_packages = []
        dirty_packages.extend(
            unreal.EditorLoadingAndSavingUtils.get_dirty_content_packages()
        )
        dirty_packages.extend(
            unreal.EditorLoadingAndSavingUtils.get_dirty_map_packages()
        )

        # Sometimes the dialog will return `False`
        # even when there are no packages to save. so we are
        # being explict about the packages we need to save
        if dirty_packages:
            if not unreal.EditorLoadingAndSavingUtils.save_dirty_packages_with_dialog(
                True, True
            ):
                message = (
                    "One or more jobs in the queue have an unsaved map/content. "
                    "{packages} "
                    "Please save and check-in all work before submission.".format(
                        packages="\n".join(dirty_packages)
                    )
                )

                unreal.log_error(message)
                unreal.EditorDialog.show_message(
                    "Unsaved Maps/Content", message, unreal.AppMsgType.OK
                )
                self.on_executor_finished_impl()
                return

        # Make sure all the maps in the queue exist on disk somewhere,
        # unsaved maps can't be loaded on the remote machine, and it's common
        # to have the wrong map name if you submit without loading the map.
        has_valid_map = (
            unreal.MoviePipelineEditorLibrary.is_map_valid_for_remote_render(
                pipeline_queue.get_jobs()
            )
        )
        if not has_valid_map:
            message = (
                "One or more jobs in the queue have an unsaved map as "
                "their target map. "
                "These unsaved maps cannot be loaded by an external process, "
                "and the render has been aborted."
            )
            unreal.log_error(message)
            unreal.EditorDialog.show_message(
                "Unsaved Maps", message, unreal.AppMsgType.OK
            )
            self.on_executor_finished_impl()
            return

        problems = self._check_jobs(pipeline_queue)
        if problems:
            listed = "\n\n".join(problems)
            unreal.log_warning(f"Before submitting:\n{listed}")
            # Unattended submissions go ahead, with the problems in the log
            answer = unreal.EditorDialog.show_message(
                "Check before submitting",
                f"{listed}\n\nSubmit anyway?",
                unreal.AppMsgType.YES_NO,
                unreal.AppReturnType.YES,
            )
            if answer != unreal.AppReturnType.YES:
                self.on_executor_finished_impl()
                return

        self.pipeline_queue = pipeline_queue

        deadline_settings = unreal.get_default_object(
            unreal.MoviePipelineDeadlineSettings
        )

        # Arguments to pass to the executable. This can be modified by settings
        # in the event a setting needs to be applied early.
        # In the format of -foo -bar
        # commandLineArgs = ""
        command_args = []

        # Append all of our inherited command line arguments from the editor.
        in_process_executor_settings = unreal.get_default_object(
            unreal.MoviePipelineInProcessExecutorSettings
        )
        inherited_cmds = in_process_executor_settings.inherited_command_line_arguments

        # Leave out what only the submitting editor needs, like its own scripts
        inherited_cmds = remove_local_arguments(inherited_cmds)

        command_args.extend(inherited_cmds.split(" "))
        command_args.extend(
            in_process_executor_settings.additional_command_line_arguments.split(
                " "
            )
        )

        command_args.extend(
            ["-nohmd", "-windowed", f"-ResX=1280", f"-ResY=720"]
        )

        # Get the project level preset
        project_preset = deadline_settings.default_job_preset

        # Get the job and plugin info string.
        # Note:
        #   Sometimes a project level default may not be set,
        #   so if this returns an empty dictionary, that is okay
        #   as we primarily care about the job level preset.
        #   Catch any exceptions here and continue
        try:
            project_job_info, project_plugin_info = get_deadline_info_from_preset(job_preset=project_preset)

        except Exception:
            pass

        deadline_service = get_global_deadline_service_instance()

        try:
            perforce, shelved_changelist = self._get_perforce_state()
        except Exception as err:
            message = f"Could not shelve the opened files in Perforce: {err}"
            unreal.log_error(message)
            unreal.EditorDialog.show_message("Submission Result", message, unreal.AppMsgType.OK)
            self.on_executor_finished_impl()
            return
        if perforce is False:
            self.on_executor_finished_impl()
            return

        skipped = []
        submitted = []
        for job in self.pipeline_queue.get_jobs():
            # Unchecked jobs are left out, like Movie Render Queue's own executor does
            if not job.is_enabled():
                unreal.log(f"Skipping `{job.job_name}`, which is disabled")
                continue

            unreal.log(f"Submitting Job `{job.job_name}` to Deadline...")

            try:
                # Create a Deadline job object with the default project level
                # job info and plugin info
                deadline_job = DeadlineJob(project_job_info, project_plugin_info)

                dependencies = [
                    job_id for hook in job_dependency_hooks for job_id in hook(job, list(submitted))
                ]

                deadline_job_id = self.submit_job(
                    job, deadline_job, command_args, deadline_service,
                    perforce=perforce, shelved_changelist=shelved_changelist,
                    dependencies=dependencies,
                )

            except Exception as err:
                unreal.log_error(
                    f"Failed to submit job `{job.job_name}` to Deadline, aborting render. \n\tError: {str(err)}"
                )
                unreal.log_error(traceback.format_exc())
                self.on_executor_errored_impl(None, True, str(err))
                # Submitting again would render the jobs that are already on
                # the farm twice
                submitted = (
                    f"\n\nThese jobs were submitted before it and are on the farm: {', '.join(self.job_ids)}."
                    if self.job_ids else ""
                )
                unreal.EditorDialog.show_message(
                    "Submission Result",
                    f"Failed to submit job `{job.job_name}` to Deadline with error: {str(err)}{submitted}\n\n"
                    f"See log for more details.",
                    unreal.AppMsgType.OK,
                )
                self._warn_unused_shelf(shelved_changelist)
                self.on_executor_finished_impl()
                return

            if not deadline_job_id:
                # A job without enabled shots. The other jobs are still submitted.
                unreal.log_warning(f"`{job.job_name}` has no enabled shots and was not submitted")
                skipped.append(job.job_name)
                continue

            unreal.log(f"Deadline JobId: {deadline_job_id}")
            self.job_ids.append(deadline_job_id)
            submitted.append((job, deadline_job_id))

            # Store the Deadline JobId in our job (the one that exists in
            # the queue, not the duplicate) so we can match up Movie
            # Pipeline jobs with status updates from Deadline.
            job.user_data = deadline_job_id

        # Now that we've sent a job to Deadline, we're going to request a status
        # update on them so that they transition from "Ready" to "Queued" or
        # their actual status in Deadline. self.request_job_status_update(
        # deadline_service)

        message = (
            f"Successfully submitted {len(self.job_ids)} jobs to Deadline. JobIds: {', '.join(self.job_ids)}. "
            f"\nPlease use Deadline Monitor to track render job statuses"
        )
        if skipped:
            message += f"\nNot submitted, since no shots are enabled: {', '.join(skipped)}"
        unreal.log(message)
        self._warn_unused_shelf(shelved_changelist)

        unreal.EditorDialog.show_message(
            "Submission Result", message, unreal.AppMsgType.OK
        )

        # Set the executor to finished
        self.on_executor_finished_impl()

    @unreal.ufunction(override=True)
    def is_rendering(self):
        # Because we forward unfinished jobs onto another service when the
        # button is pressed, they can always submit what is in the queue and
        # there's no need to block the queue.
        # A MoviePipelineExecutor implementation must override this. If you
        # override a ufunction from a base class you don't specify the return
        # type or parameter types.
        return False

    def _warn_unused_shelf(self, shelved_changelist):
        """
        Says how to delete the shelved changelist when no job uses it

        :param str shelved_changelist: Shelved changelist, or empty
        """
        if shelved_changelist and not self.job_ids:
            unreal.log_warning(
                f"No job was submitted with the files shelved in changelist {shelved_changelist}. "
                f"Delete it with `p4 shelve -d -c {shelved_changelist}` and `p4 change -d {shelved_changelist}`."
            )

    @staticmethod
    def _check_jobs(pipeline_queue):
        """
        Finds mistakes in the jobs that would waste a render on the farm

        :param pipeline_queue: The queue to submit
        :return: list of str, one for each problem, for the artist to read
        """
        problems = []
        dirty = {
            package.get_name()
            for package in unreal.EditorLoadingAndSavingUtils.get_dirty_content_packages()
            + unreal.EditorLoadingAndSavingUtils.get_dirty_map_packages()
        }
        pools = groups = None
        # A hook's problem is often the same for many jobs, like all the jobs
        # of one render, so each is listed once with the jobs it is about
        hook_problems = OrderedDict()
        for job in pipeline_queue.get_jobs():
            if not job.is_enabled():
                continue
            name = job.job_name

            # Saving was declined in the save dialog
            for asset in (job.sequence, job.map):
                package = str(asset.export_text()).split(".")[0]
                if package in dirty:
                    problems.append(f"`{name}`: {package} has unsaved changes, which the farm doesn't render.")

            directory = utils.get_output_directory(job)
            problem = output_directory_problem(directory)
            if problem:
                problems.append(f"`{name}`: the output folder `{directory}` {problem}")

            for hook in job_check_hooks:
                for problem in hook(job):
                    hook_problems.setdefault(problem, []).append(name)

            if not hasattr(job, "get_deadline_job_preset_struct_with_overrides"):
                continue
            preset = job.get_deadline_job_preset_struct_with_overrides()
            try:
                if pools is None:
                    deadline_service = get_global_deadline_service_instance()
                    pools, groups = deadline_service.pools, deadline_service.groups
            except Exception as err:
                # The submission reports the problem with the repository
                unreal.log_warning(f"Could not get the pools and groups from Deadline: {err}")
                pools, groups = [], []
            if pools and preset.pool and preset.pool not in pools:
                problems.append(f"`{name}`: the pool `{preset.pool}` doesn't exist. Pools: {', '.join(pools)}.")
            if groups and preset.group and preset.group not in groups:
                problems.append(f"`{name}`: the group `{preset.group}` doesn't exist. Groups: {', '.join(groups)}.")
        for problem, names in hook_problems.items():
            others = f" and {len(names) - 1} other jobs" if len(names) > 1 else ""
            problems.append(f"`{names[0]}`{others}: {problem}")
        return problems

    def _get_perforce_state(self):
        """
        Gets the editor's Perforce workspace and asks about opened files

        Workers sync to the changelist the editor has, so files that are open
        but not submitted are missing on the farm unless they are shelved.

        Unattended editors, such as the farm job of Submit Movie Render
        Queue Asset, have no one to ask, so they submit without Perforce
        when it fails and without the open files.

        :return: (PerforceState or None, shelved changelist), or (False, "")
            when the user cancels
        """
        unattended = unreal.SystemLibrary.is_unattended()
        try:
            perforce = perforce_job.get_perforce_state()
        except RuntimeError as err:
            unreal.log_warning(f"Submitting without Perforce: {err}")
            if unattended:
                return None, ""
            answer = unreal.EditorDialog.show_message(
                "Perforce not available",
                f"{err}\n\nSubmit without Perforce? Workers then render the files at "
                f"the job's paths, not the changelist your workspace has.",
                unreal.AppMsgType.YES_NO,
                unreal.AppReturnType.NO,
            )
            return (None, "") if answer == unreal.AppReturnType.YES else (False, "")
        if not perforce or not (perforce.opened_files or perforce.unopened_files):
            return perforce, ""
        names = [opened["depotFile"] for opened in perforce.opened_files] + [
            f"{unopened['depotFile']} (not opened)" for unopened in perforce.unopened_files
        ]
        if unattended:
            unreal.log_warning(f"Submitting without {len(names)} files that are not submitted to Perforce.")
            return perforce, ""

        listed = "\n".join(names[:10]) + ("\n..." if len(names) > 10 else "")
        not_opened = (
            f" Files that are not opened, because they were made writable or are new, are opened "
            f"for edit or add first."
            if perforce.unopened_files else ""
        )
        answer = unreal.EditorDialog.show_message(
            "Files not submitted to Perforce",
            f"{len(names)} files are changed but not submitted to Perforce. The farm "
            f"renders changelist {perforce.changelist}, which doesn't have these "
            f"changes:\n\n{listed}\n\nShelve the files so the farm renders them "
            f"too?{not_opened} Your files stay open as they are.",
            unreal.AppMsgType.YES_NO_CANCEL,
            unreal.AppReturnType.NO,
        )
        if answer == unreal.AppReturnType.CANCEL:
            return False, ""
        if answer != unreal.AppReturnType.YES:
            unreal.log_warning(f"Submitting without {len(names)} files that are not submitted to Perforce.")
            return perforce, ""

        perforce.open_unopened_files()
        shelved_changelist = perforce.shelve_opened_files(
            f"Shelved for a Deadline render of changelist {perforce.changelist}"
        )
        unreal.log(f"Shelved {len(names)} open files in changelist {shelved_changelist}")
        return perforce, shelved_changelist

    def submit_job(self, job, deadline_job, command_args, deadline_service,
                   perforce=None, shelved_changelist="", dependencies=()):
        """
        Submit a new Job to Deadline
        :param job: Queued job to submit
        :param deadline_job: Deadline job object
        :param list[str] command_args: Commandline arguments to configure for the Deadline Job
        :param deadline_service: An instance of the deadline service object
        :param perforce: The editor's Perforce workspace, or None
        :param str shelved_changelist: Shelved changelist for the workers
        :param list[str] dependencies: Deadline jobs this job waits for, on top
            of the preset's
        :returns: Deadline Job ID
        :rtype: str
        """
        # Each job adds its own arguments, so the list shared by all jobs in
        # the queue is copied
        command_args = list(command_args)

        # Get the Job Info and plugin Info
        try:
            if hasattr(job, "batch_name"):
                batch_name = job.batch_name
                preset_struct = job.get_deadline_job_preset_struct_with_overrides()
            else:
                # Plain jobs take the preset the command line gave them once,
                # else the project's, else an empty one that uses the
                # submitter's editor and project
                batch_name, job_preset = utils.remote_job_settings.pop(job.get_path_name(), ("", None))
                job_preset = (
                    job_preset
                    or unreal.get_default_object(unreal.MoviePipelineDeadlineSettings).default_job_preset
                    or unreal.get_default_object(unreal.DeadlineJobPreset)
                )
                preset_name = "an empty preset" if job_preset.get_name().startswith("Default__") else f"`{job_preset.get_name()}`"
                unreal.log_warning(f"`{job.job_name}` is not a Deadline job, it is submitted with {preset_name}.")
                preset_struct = job_preset.job_preset_struct
            job_info, plugin_info = get_deadline_info_from_preset(job_preset_struct=preset_struct)

        # Fail the submission if any errors occur
        except Exception as err:
            raise RuntimeError(
                f"An error occurred getting the deadline job and plugin "
                f"details. \n\tError: {err} "
            )

        # Plugin binaries older than the Python don't have the property
        command_args = leave_out_arguments(
            command_args, getattr(preset_struct, "editor_arguments_to_leave_out", [])
        )

        fill_empty_paths(plugin_info)

        # Workers sync their own workspace to the editor's changelist
        if perforce:
            plugin_info.update(perforce.plugin_info(plugin_info, shelved_changelist))

        # Update the job info with overrides from the UI
        if batch_name:
            job_info["BatchName"] = batch_name

        if hasattr(job, "comment") and not job_info.get("Comment"):
            job_info["Comment"] = job.comment

        # A queue job keeps its own name after the preset's job name, so jobs
        # that share a preset, such as the tiles of a panorama, can be told apart
        preset_name = job_info.get("Name", "")
        if not preset_name or preset_name == "Untitled" or job.job_name.startswith(preset_name):
            job_info["Name"] = job.job_name
        elif job.job_name:
            job_info["Name"] = f"{preset_name} - {job.job_name}"

        if job.author:
            job_info["UserName"] = job.author

        if dependencies:
            job_info["JobDependencies"] = ",".join(
                filter(None, [job_info.get("JobDependencies", ""), *dependencies])
            )

        # Create a new queue with only this job in it and save it to disk,
        # then load it, so we can send it with the REST API
        new_queue = unreal.MoviePipelineQueue()
        new_job = new_queue.duplicate_job(job)

        saved_at = time.time()
        duplicated_queue, manifest_path = unreal.MoviePipelineEditorLibrary.save_queue_to_manifest_file(
            new_queue
        )

        # Convert the queue to text (load the serialized json from disk) so we
        # can send it via deadline, and deadline will write the queue to the
        # local machines on job startup.
        serialized_pipeline = unreal.MoviePipelineEditorLibrary.convert_manifest_file_to_string(
            manifest_path
        )
        # Unreal doesn't say when it couldn't write the file. It then reads
        # nothing, or the file of an earlier submission, and workers would
        # render nothing or another job.
        full_manifest_path = unreal.Paths.convert_relative_path_to_full(manifest_path)
        if (
            not serialized_pipeline
            or not os.path.isfile(full_manifest_path)
            or os.path.getmtime(full_manifest_path) < saved_at - 2
        ):
            raise RuntimeError(
                f"Could not save `{job.job_name}` to `{full_manifest_path}`. Unreal's Saved folder must be writable: "
                f"when the project is read-only, start Unreal with -UserDir=<a writable folder>."
            )

        # Let the job's settings add to the command line, like Movie Render
        # Queue's own new process executor. The plugin's C++ library also
        # covers graph and Basic jobs, whose Globals nodes add the arguments.
        # Without it (plugin binaries older than the Python), only classic
        # settings add them.
        library = getattr(unreal, "MoviePipelineDeadlineLibrary", None)
        if library:
            (
                out_url_params,
                out_command_line_args,
                out_device_profile_cvars,
                out_exec_cmds,
                error,
            ) = library.get_new_process_arguments(new_job)
            if error:
                raise RuntimeError(f"Could not evaluate the settings of `{job.job_name}`: {error}")
        else:
            out_url_params = []
            out_command_line_args = []
            out_device_profile_cvars = []
            out_exec_cmds = []
            new_job.get_configuration().initialize_transient_settings()
            for setting in new_job.get_configuration().get_all_settings():
                out_url_params, out_command_line_args, out_device_profile_cvars, out_exec_cmds = setting.build_new_process_command_line_args(
                    out_url_params,
                    out_command_line_args,
                    out_device_profile_cvars,
                    out_exec_cmds,
                )
        out_url_params = list(out_url_params)
        out_command_line_args = list(out_command_line_args)
        out_device_profile_cvars = list(out_device_profile_cvars)
        out_exec_cmds = list(out_exec_cmds)

        # Look for our Game Override setting to pull the game mode to start
        # with. We start with this game mode even on a blank map to override
        # the project default from kicking in. Graph and Basic jobs boot the
        # movie pipeline game mode like Unreal's own executor does, and get
        # their graph's game mode when the render loads the map.
        game_override_class = None
        if not (new_job.is_using_graph_configuration() or utils.is_using_basic_configuration(new_job)):
            for setting in new_job.get_configuration().get_all_settings():
                if setting.get_class() == unreal.MoviePipelineGameOverrideSetting.static_class():
                    # Unreal Engine 5.5 deprecated game_mode_override, which is
                    # always None since then, in favour of soft_game_mode_override.
                    game_override_class = (
                        setting.soft_game_mode_override
                        if hasattr(setting, "soft_game_mode_override")
                        else setting.game_mode_override
                    )

        # Jobs without a game override setting, or with its game mode cleared,
        # boot into the movie pipeline game mode like Unreal's own executor.
        if not game_override_class:
            game_override_class = unreal.MoviePipelineGameMode.static_class()

        # This triggers the editor to start looking for render jobs when it
        # finishes loading.
        out_exec_cmds.append("py mrq_rpc.py")

        # Convert the arrays of command line args, device profile cvars,
        # and exec cmds into actual commands for our command line.
        command_args.extend(out_command_line_args)

        if out_device_profile_cvars:
            # -dpcvars="arg0,arg1,..."
            command_args.append(
                '-dpcvars="{dpcvars}"'.format(
                    dpcvars=",".join(out_device_profile_cvars)
                )
            )

        if out_exec_cmds:
            # -execcmds="cmd0,cmd1,..."
            command_args.append(
                '-execcmds="{cmds}"'.format(cmds=",".join(out_exec_cmds))
            )

        # Add support for telling the remote process to wait for the
        # asset registry to complete synchronously
        command_args.append("-waitonassetregistry")

        # Build a shot-mask from this sequence, to split into the appropriate
        # number of tasks. Remove any already-disabled shots before we
        # generate a list, otherwise we make unneeded tasks which get sent to
        # machines
        shots_to_render = []
        for shot_index, shot in enumerate(new_job.shot_info):
            if not shot.enabled:
                unreal.log(
                    f"Skipped submitting shot {shot_index} in {job.job_name} "
                    f"to server due to being already disabled!"
                )
            else:
                shots_to_render.append(shot.outer_name)

        # If there are no shots enabled,
        # "these are not the droids we are looking for", move along ;)
        # We will catch this later and deal with it
        if not shots_to_render:
            unreal.log_warning("No shots enabled in shot mask, not submitting.")
            return

        # Each task renders Chunk Size shots, keyed by task id, i.e
        # {"0": "shot_1,shot_2", "1": "shot_3"}. Deadline makes one task per
        # "frame", so the chunking is done here and Deadline's is turned off.
        chunk_size = int(job_info.get("ChunkSize", 1))
        shots = {}
        for index in range(0, len(shots_to_render), chunk_size):
            shots[str(len(shots))] = ",".join(shots_to_render[index : index + chunk_size])

        job_info["Frames"] = f"0-{len(shots) - 1}"
        job_info["ChunkSize"] = "1"

        # Get the current index of the ExtraInfoKeyValue pair, we will
        # increment the index, so we do not stomp other settings
        extra_info_key_indexs = set()
        for key in job_info.keys():
            if key.startswith("ExtraInfoKeyValue"):
                _, index = key.split("ExtraInfoKeyValue")
                extra_info_key_indexs.add(int(index))

        # Get the highest number in the index list and increment the number
        # by one
        current_index = max(extra_info_key_indexs) + 1 if extra_info_key_indexs else 0

        # Put the serialized Queue into the Job data but hidden from
        # Deadline UI
        job_info[f"ExtraInfoKeyValue{current_index}"] = f"serialized_pipeline={serialized_pipeline}"

        # Increment the index
        current_index += 1

        # Put the shot info in the job extra info keys
        job_info[f"ExtraInfoKeyValue{current_index}"] = f"shot_info={json.dumps(shots)}"
        current_index += 1

        # The worker applies Deadline's path mapping to the output directory
        # override, so the job's own output directory is sent as one too
        output_directory = utils.get_output_directory(new_job)
        # Graph jobs set their file name format per output node
        file_name_format = "" if utils.get_graph_config(new_job) else utils.get_file_name_format(new_job)
        try:
            pinned_output = utils.pin_output_version(new_job, output_directory, file_name_format)
        except Exception as err:
            unreal.log_warning(f"Could not resolve the version of `{job.job_name}`, each task picks its own: {err}")
            pinned_output = (output_directory, file_name_format)
        pinned = pinned_output != (output_directory, file_name_format)
        if pinned:
            unreal.log(f"`{job.job_name}` renders to `{unreal.Paths.combine(list(pinned_output))}`")
        output_directory, pinned_format = pinned_output
        if output_directory:
            job_info[f"ExtraInfoKeyValue{current_index}"] = f"output_directory_override={output_directory}"
            current_index += 1

        # A pinned file name format is sent as an override too
        format_override = pinned_format if pinned_format != file_name_format else getattr(new_job, "filename_format_override", "")
        if format_override:
            job_info[f"ExtraInfoKeyValue{current_index}"] = f"filename_format_override={format_override}"
            current_index += 1

        # The Monitor's View Output and Explore Output work from the start.
        # Workers update them with the files they really write.
        try:
            output_paths = utils.resolve_output_paths(new_job, output_directory, pinned_format)
        except Exception as err:
            unreal.log_warning(f"Could not resolve the output files of `{job.job_name}`: {err}")
            output_paths = []
        for index, (directory, file_name) in enumerate(output_paths):
            job_info[f"OutputDirectory{index}"] = directory
            if file_name:
                job_info[f"OutputFilename{index}"] = file_name
            # The folder of a resolved version is made now, so the next
            # submission of the same output gets the version after it
            if pinned:
                try:
                    os.makedirs(directory, exist_ok=True)
                except OSError as err:
                    unreal.log_warning(f"Could not create `{directory}`: {err}")

        # Build the command line arguments the remote machine will use.
        # The Deadline plugin will provide the executable since it is local to
        # the machine. It will also write out queue manifest to the correct
        # location relative to the Saved folder

        # Get the current commandline args from the plugin info
        plugin_info_cmd_args = [plugin_info.get("CommandLineArguments", "")]

        # This is the map included in the plugin to boot up to.
        project_cmd_args = [
            f"MoviePipelineEntryMap?game={game_override_class.get_path_name()}"
        ]

        # Combine all the compiled arguments
        full_cmd_args = project_cmd_args + command_args + plugin_info_cmd_args

        # Remove any duplicates in the commandline args and convert to a string
        full_cmd_args = " ".join(list(OrderedDict.fromkeys(full_cmd_args))).strip()

        unreal.log(f"Deadline job command line args: {full_cmd_args}")

        # Update the plugin info with the commandline arguments
        plugin_info.update(
            {
                "CommandLineArguments": full_cmd_args,
                "CommandLineMode": "false",
            }
        )

        deadline_job.job_info = job_info
        deadline_job.plugin_info = plugin_info

        # Submit the deadline job
        return deadline_service.submit_job(deadline_job)

    # TODO: For performance reasons, we will skip updating the UI and request
    #  that users use a different mechanism for checking on job statuses.
    #  This will be updated once we have a performant solution.
