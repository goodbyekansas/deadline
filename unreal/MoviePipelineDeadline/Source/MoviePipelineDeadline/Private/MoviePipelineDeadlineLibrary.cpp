// Copyright Epic Games, Inc. All Rights Reserved.

#include "MoviePipelineDeadlineLibrary.h"

#include "Graph/MovieGraphConfig.h"
#include "Graph/MovieGraphNode.h"
#include "Misc/EngineVersionComparison.h"
#if !UE_VERSION_OLDER_THAN(5, 8, 0)
#include "MoviePipelineBasicConfig.h"
#endif
#include "MoviePipelinePrimaryConfig.h"
#include "MoviePipelineQueue.h"
#include "MoviePipelineSetting.h"
#include "MoviePipelineUtils.h"
#include "UObject/Package.h"

#include UE_INLINE_GENERATED_CPP_BY_NAME(MoviePipelineDeadlineLibrary)

UMovieGraphConfig* UMoviePipelineDeadlineLibrary::GetGraphConfig(UMoviePipelineExecutorJob* Job)
{
	if (!Job)
	{
		return nullptr;
	}
	if (Job->IsUsingGraphConfiguration())
	{
		return Job->GetGraphPreset();
	}
#if !UE_VERSION_OLDER_THAN(5, 8, 0)
	if (Job->IsUsingBasicConfiguration() && Job->GetBasicConfig())
	{
		return UMoviePipelineBasicConfig::GenerateGraph(Job->GetBasicConfig(), GetTransientPackage());
	}
#endif
	return nullptr;
}

void UMoviePipelineDeadlineLibrary::GetNewProcessArguments(
	UMoviePipelineExecutorJob* Job,
	TArray<FString>& OutUrlParams,
	TArray<FString>& OutCommandLineArgs,
	TArray<FString>& OutDeviceProfileCVars,
	TArray<FString>& OutExecCmds,
	FString& OutError)
{
	if (!Job)
	{
		OutError = TEXT("No job given.");
		return;
	}

	// The same as UMoviePipelineNewProcessExecutor::LaunchSubprocess, which isn't exposed
	UMovieGraphConfig* GraphConfig = GetGraphConfig(Job);
	if (GraphConfig)
	{
		FMovieGraphTraversalContext TraversalContext;
		TraversalContext.Job = Job;

		UMovieGraphEvaluatedConfig* EvaluatedGraph = GraphConfig->CreateFlattenedGraph(TraversalContext, OutError);
		if (!OutError.IsEmpty() || !EvaluatedGraph)
		{
			return;
		}

		// Graph nodes can add arguments since Unreal Engine 5.6
#if !UE_VERSION_OLDER_THAN(5, 6, 0)
		// Only nodes on the Globals branch add arguments. CDOs are included, so nodes that add
		// arguments by default count even when the graph doesn't have them.
		TArray<UClass*> SettingNodeClasses = UE::MovieRenderPipeline::FindMoviePipelineSettingClasses(UMovieGraphSettingNode::StaticClass(), false);
		for (UClass* NodeClass : SettingNodeClasses)
		{
			constexpr bool bIncludeCDOs = true;
			constexpr bool bExactMatch = true;
			UMovieGraphSettingNode* GlobalsNode = EvaluatedGraph->GetSettingForBranch(NodeClass, UMovieGraphNode::GlobalsPinName, bIncludeCDOs, bExactMatch);
			if (!GlobalsNode || GlobalsNode->GetBranchRestriction() != EMovieGraphBranchRestriction::Globals)
			{
				continue;
			}

			GlobalsNode->BuildNewProcessCommandLineArgsImpl(OutUrlParams, OutCommandLineArgs, OutDeviceProfileCVars, OutExecCmds);
		}
#endif
		return;
	}

	Job->GetConfiguration()->InitializeTransientSettings();
	for (const UMoviePipelineSetting* Setting : Job->GetConfiguration()->GetAllSettings())
	{
		Setting->BuildNewProcessCommandLineArgs(OutUrlParams, OutCommandLineArgs, OutDeviceProfileCVars, OutExecCmds);
	}
}
