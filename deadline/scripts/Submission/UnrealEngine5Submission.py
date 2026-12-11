#!/usr/bin/env python3
#  Copyright Epic Games, Inc. All Rights Reserved
import os
import sys
from System.IO import Path

from Deadline.Scripting import RepositoryUtils, ClientUtils, FrameUtils
from DeadlineUI.Controls.Scripting.DeadlineScriptDialog import DeadlineScriptDialog


########################################################################
## Globals
########################################################################
SCRIPT_DIALOG = None
SETTINGS = None

# The plugin's folder, from the repository's custom folder when it is
# installed there, like Deadline itself looks for plugins
plugin_path = RepositoryUtils.GetRepositoryPath("plugins/UnrealEngine5", True)

# Add the plugin's utilities and its Perforce helpers to the python path
for path in (os.path.join(plugin_path, "ue_utils"), plugin_path):
    if path not in sys.path:
        print("Adding `{path}` to python path".format(path=path))
        sys.path.insert(0, path)

# Deferred import to prevent script from breaking every job
import submit_deadline_job

def __main__(*args):
    global SCRIPT_DIALOG
    global SETTINGS

    SCRIPT_DIALOG = DeadlineScriptDialog()
    SCRIPT_DIALOG.SetTitle("Submit Unreal Engine Commandline Job to Deadline")
    SCRIPT_DIALOG.SetIcon(SCRIPT_DIALOG.GetIcon("Python"))

    SCRIPT_DIALOG.AddGrid()
    SCRIPT_DIALOG.AddControlToGrid(
        "Separator1", "SeparatorControl", "Job Description", 0, 0, colSpan=2
    )

    SCRIPT_DIALOG.AddControlToGrid(
        "NameLabel",
        "LabelControl",
        "Job Name",
        1,
        0,
        "The name of your job. This is optional, and if left blank, it will default to 'Untitled'.",
        False,
    )
    SCRIPT_DIALOG.AddControlToGrid("NameBox", "TextControl", "Untitled", 1, 1)

    SCRIPT_DIALOG.AddControlToGrid(
        "CommentLabel",
        "LabelControl",
        "Comment",
        2,
        0,
        "A simple description of your job. This is optional and can be left blank.",
        False,
    )
    SCRIPT_DIALOG.AddControlToGrid("CommentBox", "TextControl", "", 2, 1)

    SCRIPT_DIALOG.AddControlToGrid(
        "DepartmentLabel",
        "LabelControl",
        "Department",
        3,
        0,
        "The department you belong to. This is optional and can be left blank.",
        False,
    )
    SCRIPT_DIALOG.AddControlToGrid("DepartmentBox", "TextControl", "", 3, 1)
    SCRIPT_DIALOG.EndGrid()

    SCRIPT_DIALOG.AddGrid()
    SCRIPT_DIALOG.AddControlToGrid(
        "Separator2", "SeparatorControl", "Job Options", 0, 0, colSpan=3
    )

    SCRIPT_DIALOG.AddControlToGrid(
        "PoolLabel",
        "LabelControl",
        "Pool",
        1,
        0,
        "The pool that your job will be submitted to.",
        False,
    )
    SCRIPT_DIALOG.AddControlToGrid("PoolBox", "PoolComboControl", "none", 1, 1)

    SCRIPT_DIALOG.AddControlToGrid(
        "SecondaryPoolLabel",
        "LabelControl",
        "Secondary Pool",
        2,
        0,
        "The secondary pool lets you specify a Pool to use if the primary Pool does not have any available Slaves.",
        False,
    )
    SCRIPT_DIALOG.AddControlToGrid(
        "SecondaryPoolBox", "SecondaryPoolComboControl", "", 2, 1
    )

    SCRIPT_DIALOG.AddControlToGrid(
        "GroupLabel",
        "LabelControl",
        "Group",
        3,
        0,
        "The group that your job will be submitted to.",
        False,
    )
    SCRIPT_DIALOG.AddControlToGrid(
        "GroupBox", "GroupComboControl", "none", 3, 1
    )

    SCRIPT_DIALOG.AddControlToGrid(
        "PriorityLabel",
        "LabelControl",
        "Priority",
        4,
        0,
        "A job can have a numeric priority ranging from 0 to 100, where 0 is the lowest priority and 100 is the highest priority.",
        False,
    )
    SCRIPT_DIALOG.AddRangeControlToGrid(
        "PriorityBox",
        "RangeControl",
        RepositoryUtils.GetMaximumPriority() / 2,
        0,
        RepositoryUtils.GetMaximumPriority(),
        0,
        1,
        4,
        1,
    )

    SCRIPT_DIALOG.AddControlToGrid(
        "TaskTimeoutLabel",
        "LabelControl",
        "Task Timeout",
        5,
        0,
        "The number of minutes a slave has to render a task for this job before it requeues it. Specify 0 for no limit.",
        False,
    )
    SCRIPT_DIALOG.AddRangeControlToGrid(
        "TaskTimeoutBox", "RangeControl", 0, 0, 1000000, 0, 1, 5, 1
    )
    SCRIPT_DIALOG.AddSelectionControlToGrid(
        "AutoTimeoutBox",
        "CheckBoxControl",
        False,
        "Enable Auto Task Timeout",
        5,
        2,
        "If the Auto Task Timeout is properly configured in the Repository Options, then enabling this will allow a task timeout to be automatically calculated based on the render times of previous frames for the job. ",
    )

    SCRIPT_DIALOG.AddControlToGrid(
        "MachineLimitLabel", "LabelControl", "Machine Limit", 6, 0, "", False
    )
    SCRIPT_DIALOG.AddRangeControlToGrid(
        "MachineLimitBox", "RangeControl", 0, 0, 1000000, 0, 1, 6, 1
    )
    SCRIPT_DIALOG.AddSelectionControlToGrid(
        "IsBlacklistBox",
        "CheckBoxControl",
        False,
        "Machine List Is A Blacklist",
        6,
        2,
        "",
    )

    SCRIPT_DIALOG.AddControlToGrid(
        "MachineListLabel",
        "LabelControl",
        "Machine List",
        7,
        0,
        "Use the Machine Limit to specify the maximum number of machines that can render your job at one time. Specify 0 for no limit.",
        False,
    )
    SCRIPT_DIALOG.AddControlToGrid(
        "MachineListBox", "MachineListControl", "", 7, 1, colSpan=2
    )

    SCRIPT_DIALOG.AddControlToGrid(
        "LimitGroupLabel",
        "LabelControl",
        "Limits",
        8,
        0,
        "The Limits that your job requires.",
        False,
    )
    SCRIPT_DIALOG.AddControlToGrid(
        "LimitGroupBox", "LimitGroupControl", "", 8, 1, colSpan=2
    )

    SCRIPT_DIALOG.AddControlToGrid(
        "DependencyLabel",
        "LabelControl",
        "Dependencies",
        9,
        0,
        "Specify existing jobs that this job will be dependent on. This job will not start until the specified dependencies finish rendering. ",
        False,
    )
    SCRIPT_DIALOG.AddControlToGrid(
        "DependencyBox", "DependencyControl", "", 9, 1, colSpan=2
    )

    SCRIPT_DIALOG.AddControlToGrid( "FramesLabel", "LabelControl", "Frame List", 10, 0, "The list of frames to render.", False )
    SCRIPT_DIALOG.AddControlToGrid( "FramesBox", "TextControl", "", 10, 1 )
    SCRIPT_DIALOG.SetValue( "FramesBox", 0 )

    SCRIPT_DIALOG.AddControlToGrid( "ChunkSizeLabel", "LabelControl", "Frames Per Task", 11, 0, "This is the number of frames that will be rendered at a time for each job task.", False )
    SCRIPT_DIALOG.AddRangeControlToGrid( "ChunkSizeBox", "RangeControl", 1, 1, 1000000, 0, 1, 11, 1 )

    SCRIPT_DIALOG.AddControlToGrid(
        "OnJobCompleteLabel",
        "LabelControl",
        "On Job Complete",
        12,
        0,
        "If desired, you can automatically archive or delete the job when it completes. ",
        False,
    )
    SCRIPT_DIALOG.AddControlToGrid(
        "OnJobCompleteBox", "OnJobCompleteControl", "Nothing", 12, 1
    )
    SCRIPT_DIALOG.AddSelectionControlToGrid(
        "SubmitSuspendedBox",
        "CheckBoxControl",
        False,
        "Submit Job As Suspended",
        12,
        2,
        "If enabled, the job will submit in the suspended state. This is useful if you don't want the job to start rendering right away. Just resume it from the Monitor when you want it to render. ",
    )
    SCRIPT_DIALOG.EndGrid()

    SCRIPT_DIALOG.AddTabControl("Tabs", 0, 0)
    SCRIPT_DIALOG.AddTabPage("Unreal")

    SCRIPT_DIALOG.AddGrid()
    SCRIPT_DIALOG.AddControlToGrid(
        "Separator3", "SeparatorControl", "Editor", 0, 0, colSpan=2
    )
    SCRIPT_DIALOG.AddControlToGrid(
        "ExecutableLabel",
        "LabelControl",
        "Executable",
        1,
        0,
        "e.g c:/Root/Engine/Binaries/Win64/UnrealEditor-Cmd.exe",
        False,
    )
    SCRIPT_DIALOG.AddControlToGrid("ExecutableBox", "TextControl", "", 1, 1)
    SCRIPT_DIALOG.AddControlToGrid(
        "UProjectLabel",
        "LabelControl",
        "Project File",
        2,
        0,
        "Project File e.g c:/Root/MyUproject.uproject",
        False,
    )
    SCRIPT_DIALOG.AddControlToGrid("UProjectBox", "TextControl", "", 2, 1)
    SCRIPT_DIALOG.AddControlToGrid(
        "ArgsLabel",
        "LabelControl",
        "CommandLine Arguments",
        3,
        0,
        "Commandline arguments for unreal",
        False,
    )
    SCRIPT_DIALOG.AddControlToGrid("ArgsBox", "TextControl", "", 3, 1)

    SCRIPT_DIALOG.EndGrid()

    SCRIPT_DIALOG.EndTabPage()

    SCRIPT_DIALOG.AddTabPage("Perforce")

    SCRIPT_DIALOG.AddGrid()
    SCRIPT_DIALOG.AddControlToGrid(
        "Separator3", "SeparatorControl", "Workspace", 0, 0, colSpan=3
    )
    perforce_box = SCRIPT_DIALOG.AddSelectionControlToGrid(
        "PerforceBox",
        "CheckBoxControl",
        False,
        "Sync Perforce",
        1,
        0,
        "Workers sync a workspace of their own to the changelist before "
        "Unreal starts. Use {ProjectRoot} in the executable to run an engine "
        "from the workspace.",
    )
    perforce_box.ValueModified.connect(_enable_perforce)

    SCRIPT_DIALOG.AddControlToGrid(
        "ServerLabel", "LabelControl", "Server", 2, 0,
        "Perforce server (P4PORT), e.g. ssl:perforce:1666", False,
    )
    SCRIPT_DIALOG.AddControlToGrid("ServerBox", "TextControl", "", 2, 1)
    SCRIPT_DIALOG.AddControlToGrid(
        "StreamLabel", "LabelControl", "Stream", 3, 0,
        "Stream to sync, e.g. //Project/main", False,
    )
    SCRIPT_DIALOG.AddControlToGrid("StreamBox", "TextControl", "", 3, 1)
    SCRIPT_DIALOG.AddControlToGrid(
        "DepotPathLabel", "LabelControl", "Depot Path", 4, 0,
        "Depot path to sync when the project is not in a stream, e.g. //depot/project",
        False,
    )
    SCRIPT_DIALOG.AddControlToGrid("DepotPathBox", "TextControl", "", 4, 1)
    SCRIPT_DIALOG.AddControlToGrid(
        "ProjectLabel", "LabelControl", "Project File", 5, 0,
        "Project file inside the stream or depot path, e.g. MyProject/MyProject.uproject",
        False,
    )
    SCRIPT_DIALOG.AddControlToGrid("ProjectBox", "TextControl", "", 5, 1)
    SCRIPT_DIALOG.AddControlToGrid(
        "ChangelistLabel", "LabelControl", "Changelist", 6, 0,
        "Submitted changelist to sync to", False,
    )
    SCRIPT_DIALOG.AddControlToGrid("ChangelistBox", "TextControl", "", 6, 1)
    sync_latest_box = SCRIPT_DIALOG.AddSelectionControlToGrid(
        "SyncLatestBox",
        "CheckBoxControl",
        False,
        "Latest",
        6,
        2,
        "Sync to the latest submitted changelist. It is looked up when you "
        "submit, so every task renders the same files.",
    )
    sync_latest_box.ValueModified.connect(_enable_perforce)
    SCRIPT_DIALOG.AddControlToGrid(
        "ShelvedLabel", "LabelControl", "Shelved Changelist", 7, 0,
        "Optional shelved changelist that workers unshelve after syncing", False,
    )
    SCRIPT_DIALOG.AddControlToGrid("ShelvedBox", "TextControl", "", 7, 1)
    SCRIPT_DIALOG.AddSelectionControlToGrid(
        "ForceFullSyncBox",
        "CheckBoxControl",
        False,
        "Force Full Sync",
        8,
        0,
        "Sync every file again (p4 sync -f), to repair a broken workspace on the workers",
    )
    SCRIPT_DIALOG.EndGrid()
    SCRIPT_DIALOG.EndTabPage()
    SCRIPT_DIALOG.EndTabControl()

    SCRIPT_DIALOG.AddGrid()
    SCRIPT_DIALOG.AddHorizontalSpacerToGrid("HSpacer1", 0, 0)
    submit_button = SCRIPT_DIALOG.AddControlToGrid(
        "SubmitButton", "ButtonControl", "Submit", 0, 1, expand=False
    )
    submit_button.ValueModified.connect(submit_button_pressed)
    close_button = SCRIPT_DIALOG.AddControlToGrid(
        "CloseButton", "ButtonControl", "Close", 0, 2, expand=False
    )
    close_button.ValueModified.connect(SCRIPT_DIALOG.closeEvent)
    SCRIPT_DIALOG.EndGrid()

    SETTINGS = (
        "DepartmentBox",
        "CategoryBox",
        "PoolBox",
        "SecondaryPoolBox",
        "GroupBox",
        "PriorityBox",
        "MachineLimitBox",
        "IsBlacklistBox",
        "MachineListBox",
        "LimitGroupBox",
        "ServerBox",
        "StreamBox",
        "DepotPathBox",
        "ProjectBox",
        "ArgsBox",
        "ExecutableBox",
        "UProjectBox",
        "ChangelistBox",
        "SyncLatestBox",
        "ForceFullSyncBox",
    )
    SCRIPT_DIALOG.LoadSettings(GetSettingsFilename(), SETTINGS)
    SCRIPT_DIALOG.EnabledStickySaving(SETTINGS, GetSettingsFilename())

    # Make sure the dialogs are in the correct state
    _enable_perforce()

    SCRIPT_DIALOG.ShowDialog(False)


def GetSettingsFilename():
    return Path.Combine(
        ClientUtils.GetUsersSettingsDirectory(), "UnrealEngineSettings.ini"
    )


def _enable_perforce(*args):
    """Enable Perforce Sync"""
    global SCRIPT_DIALOG

    perforce = bool(SCRIPT_DIALOG.GetValue("PerforceBox")) 

    for control in ("ServerBox", "StreamBox", "DepotPathBox", "ProjectBox",
                    "SyncLatestBox", "ShelvedBox", "ForceFullSyncBox"):
        SCRIPT_DIALOG.SetEnabled(control, perforce)
    SCRIPT_DIALOG.SetEnabled(
        "ChangelistBox", perforce and not bool(SCRIPT_DIALOG.GetValue("SyncLatestBox"))
    )


def _perforce_plugin_info():
    """
    Returns the plugin info entries that make workers sync Perforce

    "Latest" is looked up here, so every task of the job syncs the same
    changelist.

    :return: dict of plugin info entries
    """
    # Imported here, so the submitter still opens when the plugin is older
    import perforce_sync

    server = SCRIPT_DIALOG.GetValue("ServerBox").strip()
    stream = SCRIPT_DIALOG.GetValue("StreamBox").strip()
    depot_path = SCRIPT_DIALOG.GetValue("DepotPathBox").strip()
    if not server or not (stream or depot_path):
        raise ValueError("Perforce jobs need a server and a stream or depot path.")

    if bool(SCRIPT_DIALOG.GetValue("SyncLatestBox")):
        source = stream or depot_path
        changelist = perforce_sync.latest_changelist("p4", server, "", f"{source.rstrip('/')}/...")
        if not changelist:
            raise RuntimeError(f"`{source}` has no submitted changelists.")
    else:
        changelist = SCRIPT_DIALOG.GetValue("ChangelistBox").strip()
    if not changelist.isdigit():
        raise ValueError(f"`{changelist}` is not a changelist number.")

    plugin_info = {
        "PerforcePort": server,
        "PerforceStream": stream,
        "PerforceDepotPath": "" if stream else depot_path,
        "PerforceChangelist": changelist,
        "PerforceShelvedChangelist": SCRIPT_DIALOG.GetValue("ShelvedBox").strip(),
        "PerforceForceSync": str(bool(SCRIPT_DIALOG.GetValue("ForceFullSyncBox"))).lower(),
    }
    project = SCRIPT_DIALOG.GetValue("ProjectBox").strip().replace("\\", "/").lstrip("/")
    if project:
        plugin_info["ProjectFile"] = f"{{ProjectRoot}}/{project}"
    return plugin_info


def submit_button_pressed(*args):
    frames = SCRIPT_DIALOG.GetValue("FramesBox")
    if not FrameUtils.FrameRangeValid(frames):
        SCRIPT_DIALOG.ShowMessageBox(f"Frame range `{frames}` is not valid" "Error")
        return

    # Create job dictionary
    job_info = {
        "Plugin": "UnrealEngine5",
        "Name": SCRIPT_DIALOG.GetValue("NameBox"),
        "Comment": SCRIPT_DIALOG.GetValue("CommentBox"),
        "Department": SCRIPT_DIALOG.GetValue("DepartmentBox"),
        "Pool": SCRIPT_DIALOG.GetValue("PoolBox"),
        "SecondaryPool": SCRIPT_DIALOG.GetValue("SecondaryPoolBox"),
        "Group": SCRIPT_DIALOG.GetValue("GroupBox"),
        "Priority": SCRIPT_DIALOG.GetValue("PriorityBox"),
        "TaskTimeoutMinutes": SCRIPT_DIALOG.GetValue("TaskTimeoutBox"),
        "EnableAutoTimeout": SCRIPT_DIALOG.GetValue("AutoTimeoutBox"),
        "MachineLimit": SCRIPT_DIALOG.GetValue("MachineLimitBox"),
        "LimitGroups": SCRIPT_DIALOG.GetValue("LimitGroupBox"),
        "JobDependencies": SCRIPT_DIALOG.GetValue("DependencyBox"),
        "OnJobComplete": SCRIPT_DIALOG.GetValue("OnJobCompleteBox"),
        "Frames": frames,
        "ChunkSize": SCRIPT_DIALOG.GetValue("ChunkSizeBox"),
    }

    if bool(SCRIPT_DIALOG.GetValue("IsBlacklistBox")):
        job_info.update({"Blacklist": SCRIPT_DIALOG.GetValue("MachineListBox")})
    else:
        job_info.update({"Whitelist": SCRIPT_DIALOG.GetValue("MachineListBox")})

    if bool(SCRIPT_DIALOG.GetValue("SubmitSuspendedBox")):
        job_info.update({"InitialStatus": "Suspended"})

    # Create Plugin dictionary
    plugin_info = {
        "Executable": SCRIPT_DIALOG.GetValue("ExecutableBox"),
        "ProjectFile": SCRIPT_DIALOG.GetValue("UProjectBox"),
        "CommandLineArguments": SCRIPT_DIALOG.GetValue("ArgsBox"),
        "CommandLineMode": "true"
    }

    if bool(SCRIPT_DIALOG.GetValue("PerforceBox")):
        try:
            plugin_info.update(_perforce_plugin_info())
        except Exception as err:
            SCRIPT_DIALOG.ShowMessageBox(str(err), "Error")
            return
    print("Submitting job")
    results = submit_deadline_job.submit_job("UnrealEngine5", job_info,plugin_info)

    SCRIPT_DIALOG.ShowMessageBox(results, "Submission Results")
