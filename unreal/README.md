# Deadline Unreal Engine Service plugin

For extensive documentation on this plugin, please refer to the `docs` directory 
in the repository.
> **_Note:_** 
> This plugin has a dependency on `urllib3` that is not packaged with this 
> repository. To resolve this, execute the `requirements.txt` file in the 
> `unreal/UnrealDeadlineService/Content/Python/Lib` directory and save the `urllib3` 
> site packages in the `Win64` directory of the above path. 
> The engine will automatically add this library to the Python path and make it 
> available to the Python interpreter.

# Unreal Movie Pipeline Deadline plugin

Although usage documentation for this plugin is a work in progress, 
it does not limit the use of other Deadline service features. 
This plugin serves as an example of how to use the aforementioned Deadline services.

# Building the plugins

Build both plugins once per engine version with `Build-DeadlinePlugins.ps1`
(PowerShell 7 on Linux and Mac, or Windows PowerShell), and put the output into
the engine, for example `Engine/Plugins/Marketplace/Deadline`, or into a
project's `Plugins` folder. Artists then don't need a compiler:

```powershell
.\Build-DeadlinePlugins.ps1 -EngineRoot D:\UnrealEngine -Output D:\Build\Deadline
```

See "Building the plugins" in `docs/source/unreal/01-setup.rst`.

# Local Testing

To test the functionality of the plugins, use the [Meerkat Demo](https://www.unrealengine.com/marketplace/en-US/product/meerkat-demo-02)
from the marketplace. This project is a self-contained cinematic project that 
allows you to test movie rendering with the latest version of the Engine binaries. 
This is the project we use for internal testing of the plugins.

> **_Note:_** 
> When you enable the plugins for this project, the Engine may need to 
> recompile the custom Editor for this project.
