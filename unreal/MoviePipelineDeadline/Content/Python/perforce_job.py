# Copyright Epic Games, Inc. All Rights Reserved

"""
Records the Perforce state of the submitting editor for Deadline jobs.

Workers sync their own workspace to the changelist the artist has, so they
render the same files. See perforce_sync.py in the Deadline plugin.
"""

import configparser
import os
import shlex
import subprocess
import sys

import unreal

SETTINGS_SECTION = "PerforceSourceControl.PerforceSourceControlSettings"
PLATFORM_EDITOR = {"win32": "WindowsEditor", "darwin": "MacEditor"}.get(
    sys.platform, "LinuxEditor"
)


def read_editor_settings():
    """
    Reads the Perforce connection the editor's source control uses

    :return: dict with the port, user and workspace that are set
    """
    paths = (
        os.path.join(unreal.Paths.generated_config_dir(), PLATFORM_EDITOR, "SourceControlSettings.ini"),
        os.path.join(unreal.Paths.engine_saved_dir(), "Config", PLATFORM_EDITOR, "SourceControlSettings.ini"),
    )
    for path in paths:
        parser = configparser.ConfigParser(strict=False, interpolation=None)
        parser.optionxform = str
        try:
            parser.read(path, encoding="utf-8-sig")
        except configparser.Error:
            continue
        if parser.has_section(SETTINGS_SECTION):
            section = parser[SETTINGS_SECTION]
            return {
                "port": section.get("Port", ""),
                "user": section.get("UserName", ""),
                "client": section.get("Workspace", ""),
            }
    return {}


def parse_tagged(output):
    """
    Parses `p4 -ztag` output into one dict per record

    :param str output: Output of a p4 command run with -ztag
    :return: list of dicts
    """
    # Values such as descriptions can contain blank lines, so a record ends
    # when a key comes again rather than at a blank line.
    records = [{}]
    for line in output.splitlines():
        if not line.startswith("... ") or line.startswith("... ... "):
            continue
        key, _, value = line[4:].partition(" ")
        if key in records[-1]:
            records.append({})
        records[-1][key] = value
    return [record for record in records if record]


class PerforceState:
    """
    The Perforce workspace of the submitting editor
    """

    def __init__(self, port, user, client):
        self.port = port
        self.user = user
        self.client = client
        spec = self.tagged("client", "-o")[0]
        self.stream = spec.get("Stream", "")
        # Workers map the stream, or the depot path of the first mapping, to
        # their workspace root. Paths sent to them are relative to the local
        # folder that this mapping uses here, such as <root>/game for
        # //depot/game/... //client/game/...
        depot_side, client_side = shlex.split(spec.get("View0", "")) or ("", "")
        self.depot_path = "" if self.stream else depot_side.rstrip(".").rstrip("/")
        local = client_side[len(f"//{spec['Client']}/"):].rstrip(".").rstrip("/")
        self.root = os.path.normpath(os.path.join(spec["Root"], local))
        changes = self.tagged("changes", "-m1", "-s", "submitted", f"//{self.client}/...#have")
        self.changelist = changes[0]["change"] if changes else ""
        self.opened_files = self.tagged("opened", "-C", self.client)

    def run(self, *args, input_text=None):
        """
        Runs a p4 command in the editor's workspace

        :param args: p4 command and its arguments
        :param str input_text: Text to send to the command's input
        :return: The command's output
        """
        command = ["p4"]
        for flag, value in (("-p", self.port), ("-u", self.user), ("-c", self.client)):
            if value:
                command += [flag, value]
        command += list(args)
        result = subprocess.run(
            command, input=input_text, capture_output=True, text=True,
            cwd=unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_dir()),
        )
        if result.returncode != 0:
            raise RuntimeError(f"`{' '.join(command)}` failed: {(result.stderr or result.stdout).strip()}")
        return result.stdout

    def tagged(self, *args):
        """
        Runs a p4 command with tagged output

        :param args: p4 command and its arguments
        :return: list of dicts, one per record
        """
        return parse_tagged(self.run("-ztag", *args))

    def workspace_path(self, path):
        """
        Turns a path inside the workspace into one a worker can resolve

        :param str path: Local path
        :return: `{ProjectRoot}/...` for paths that workers sync, else the path
        """
        full_path = os.path.normpath(os.path.abspath(path))
        if os.path.normcase(full_path).startswith(os.path.normcase(self.root) + os.sep):
            relative = os.path.relpath(full_path, self.root).replace("\\", "/")
            return f"{{ProjectRoot}}/{relative}"
        return path

    def shelve_opened_files(self, description):
        """
        Shelves the opened files so workers can unshelve them

        The files go into a new changelist to be shelved and then back into
        the changelists they were in, so the artist's work is unchanged.

        :param str description: Description of the shelved changelist
        :return: The shelved changelist number
        """
        spec = self.run("change", "-o").split("\nFiles:")[0]
        spec = spec.replace("<enter description here>", description)
        changelist = self.run("change", "-i", input_text=spec).split()[1]

        files_by_change = {}
        for opened in self.opened_files:
            files_by_change.setdefault(opened.get("change", "default"), []).append(opened["depotFile"])
        all_files = [path for paths in files_by_change.values() for path in paths]

        self.run("reopen", "-c", changelist, *all_files)
        try:
            self.run("shelve", "-c", changelist)
        finally:
            for change, paths in files_by_change.items():
                self.run("reopen", "-c", change, *paths)
        return changelist

    def plugin_info(self, plugin_info, shelved_changelist=""):
        """
        Returns plugin info entries that let workers sync this workspace

        :param dict plugin_info: The job's plugin info
        :param str shelved_changelist: Shelved changelist to unshelve, or empty
        :return: dict of plugin info entries to add to the job
        """
        return {
            "PerforcePort": self.port,
            "PerforceStream": self.stream,
            "PerforceDepotPath": self.depot_path,
            "PerforceChangelist": self.changelist,
            "PerforceShelvedChangelist": shelved_changelist,
            "Executable": self.workspace_path(plugin_info["Executable"]),
            "ProjectFile": self.workspace_path(plugin_info["ProjectFile"]),
        }


def get_perforce_state():
    """
    Returns the Perforce workspace of the editor when it uses Perforce

    :return: PerforceState, or None when the editor doesn't use Perforce
    """
    if unreal.SourceControl.current_provider() != "Perforce":
        return None

    settings = read_editor_settings()
    try:
        state = PerforceState(settings.get("port", ""), settings.get("user", ""), settings.get("client", ""))
    except Exception as err:
        unreal.log_warning(f"Could not read the Perforce workspace, submitting without it: {err}")
        return None

    if not state.changelist:
        unreal.log_warning("The Perforce workspace has no submitted files synced, submitting without it.")
        return None
    return state
