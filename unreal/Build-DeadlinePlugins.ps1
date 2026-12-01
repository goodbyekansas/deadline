# Copyright Epic Games, Inc. All Rights Reserved

<#
.SYNOPSIS
Builds the UnrealDeadlineService and MoviePipelineDeadline plugins for an engine.

.DESCRIPTION
Builds both plugins in a temporary host project and copies them, with their
Binaries and without Intermediate, to an output folder. Put that folder into
the engine, for example Engine/Plugins/Marketplace/Deadline, or into a project's
Plugins folder, so the editor doesn't have to compile the plugins.

Build on the engine the plugins are used with, and again after every engine
update, because Unreal only loads plugin binaries built for its own engine
build.

.PARAMETER EngineRoot
The folder that contains the engine's Engine folder.

.PARAMETER Output
Folder to copy the built plugins to. Existing copies of the two plugins in it
are replaced.

.PARAMETER Platforms
Platforms to build for. The default is the platform you build on. Windows can
also build Linux when the Linux cross-compile toolchain is installed.

.EXAMPLE
.\Build-DeadlinePlugins.ps1 -EngineRoot D:\UnrealEngine -Output D:\Build\Deadline
#>
param(
    [Parameter(Mandatory = $true)]
    [string] $EngineRoot,

    [string] $Output = (Join-Path $PSScriptRoot "Build"),

    [string[]] $Platforms = @($(if ($IsLinux) { "Linux" } elseif ($IsMacOS) { "Mac" } else { "Win64" })),

    [string] $Configuration = "Development"
)

$ErrorActionPreference = "Stop"
$PluginNames = "UnrealDeadlineService", "MoviePipelineDeadline"

function Stop-Build([string] $Message) {
    Write-Host $Message -ForegroundColor Red
    exit 1
}

# "-Platforms Win64,Linux" arrives as one string when run with -File
$Platforms = $Platforms -split "," | ForEach-Object { $_.Trim() } | Where-Object { $_ }

$EnginePlugins = Join-Path $EngineRoot "Engine/Plugins"
if (-not (Test-Path $EnginePlugins)) {
    Stop-Build "Could not find '$EnginePlugins'. EngineRoot is the folder that contains the Engine folder."
}

# Unreal compiles the rules of every plugin under Engine/Plugins/Marketplace
# into one assembly, so a plugin that is there twice breaks the build of
# every plugin, also ones that are not in Marketplace.
$Marketplace = Join-Path $EnginePlugins "Marketplace"
if (Test-Path $Marketplace) {
    $Duplicates = Get-ChildItem $Marketplace -Recurse -Filter *.Build.cs |
        Group-Object Name | Where-Object Count -gt 1
    if ($Duplicates) {
        $List = ($Duplicates | ForEach-Object { $_.Group.FullName }) -join "`n  "
        Stop-Build "These module rules are in the engine's Marketplace folder more than once. Remove the extra copies first:`n  $List"
    }
}

$BuildScript = if ($IsLinux) {
    Join-Path $EngineRoot "Engine/Build/BatchFiles/Linux/Build.sh"
} elseif ($IsMacOS) {
    Join-Path $EngineRoot "Engine/Build/BatchFiles/Mac/Build.sh"
} else {
    Join-Path $EngineRoot "Engine/Build/BatchFiles/Build.bat"
}

# A project that only enables the two plugins, which are copied into it
$HostProject = Join-Path ([System.IO.Path]::GetTempPath()) "DeadlinePluginsHost_$PID"
New-Item -ItemType Directory -Force -Path (Join-Path $HostProject "Plugins") | Out-Null
try {
    foreach ($Plugin in $PluginNames) {
        Copy-Item -Recurse (Join-Path $PSScriptRoot $Plugin) (Join-Path $HostProject "Plugins/$Plugin")
        foreach ($Folder in "Binaries", "Intermediate") {
            $Path = Join-Path $HostProject "Plugins/$Plugin/$Folder"
            if (Test-Path $Path) { Remove-Item -Recurse -Force $Path }
        }
    }
    $Project = Join-Path $HostProject "DeadlinePluginsHost.uproject"
    @{
        FileVersion = 3
        Plugins = @($PluginNames | ForEach-Object { @{ Name = $_; Enabled = $true } })
    } | ConvertTo-Json -Depth 3 | Set-Content -Encoding utf8 $Project

    foreach ($Platform in $Platforms) {
        Write-Host "Building the plugins for $Platform..."
        & $BuildScript UnrealEditor $Platform $Configuration "-Project=$Project" -NoHotReload
        if ($LASTEXITCODE -ne 0) {
            Stop-Build "Building the plugins for $Platform failed with exit code $LASTEXITCODE. See the log above."
        }
    }

    New-Item -ItemType Directory -Force -Path $Output | Out-Null
    foreach ($Plugin in $PluginNames) {
        $Target = Join-Path $Output $Plugin
        if (Test-Path $Target) { Remove-Item -Recurse -Force $Target }
        Copy-Item -Recurse (Join-Path $HostProject "Plugins/$Plugin") $Target
        $Intermediate = Join-Path $Target "Intermediate"
        if (Test-Path $Intermediate) { Remove-Item -Recurse -Force $Intermediate }
    }
    Write-Host "Built plugins are in '$Output'."
}
finally {
    Remove-Item -Recurse -Force $HostProject -ErrorAction SilentlyContinue
}
