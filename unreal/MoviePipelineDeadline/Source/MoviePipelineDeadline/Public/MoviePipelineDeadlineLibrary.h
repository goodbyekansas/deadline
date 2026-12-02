// Copyright Epic Games, Inc. All Rights Reserved.

#pragma once

#include "Kismet/BlueprintFunctionLibrary.h"

#include "MoviePipelineDeadlineLibrary.generated.h"

class UMoviePipelineExecutorJob;

/**
* Functions the Deadline remote executor needs that Movie Render Queue only offers in C++.
*/
UCLASS()
class UMoviePipelineDeadlineLibrary : public UBlueprintFunctionLibrary
{
	GENERATED_BODY()

public:
	/**
	* Collects the arguments a job's settings add to the command line of a new render process, like
	* Movie Render Queue's own new process executor. Works for jobs with a classic configuration, a
	* Movie Render Graph and a Basic configuration. For a graph, only the nodes on the Globals branch
	* add arguments.
	*
	* @param Job				The job to render
	* @param OutUrlParams		Parameters to add to the Unreal URL, like ?game=
	* @param OutCommandLineArgs	Command line arguments
	* @param OutDeviceProfileCVars	Console variables for -dpcvars
	* @param OutExecCmds		Console commands for -execcmds
	* @param OutError			Why the graph could not be evaluated, or empty
	*/
	UFUNCTION(BlueprintCallable, Category = "Movie Pipeline Deadline")
	static void GetNewProcessArguments(
		UMoviePipelineExecutorJob* Job,
		TArray<FString>& OutUrlParams,
		TArray<FString>& OutCommandLineArgs,
		TArray<FString>& OutDeviceProfileCVars,
		TArray<FString>& OutExecCmds,
		FString& OutError);
};
