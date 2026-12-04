// Copyright Epic Games, Inc. All Rights Reserved.

#include "DeadlineJobPresetFactory.h"

#include "DeadlineJobPreset.h"

#include "AssetTypeCategories.h"

UDeadlineJobPresetFactory::UDeadlineJobPresetFactory()
{
	bCreateNew = true;
	bEditAfterNew = false;
	bEditorImport = false;
	SupportedClass = UDeadlineJobPreset::StaticClass();
}
	
 UObject* UDeadlineJobPresetFactory::FactoryCreateNew(UClass* Class, UObject* InParent, FName Name, EObjectFlags Flags, UObject* Context, FFeedbackContext* Warn)
{
	UDeadlineJobPreset* Preset = NewObject<UDeadlineJobPreset>(InParent, Class, Name, Flags);

	// A new preset doesn't keep its creator's editor and project. Empty paths are filled with the submitting
	// editor's own, so the preset works for everyone who shares it.
	Preset->JobPresetStruct.PluginInfo.Add("Executable", FString());
	Preset->JobPresetStruct.PluginInfo.Add("ProjectFile", FString());
	return Preset;
}

FText UDeadlineJobPresetFactory::GetDisplayName() const
{
	return NSLOCTEXT("AssetTypeActions", "AssetTypeActions_DeadlineJobPreset", "Deadline Job Preset");
}

uint32 UDeadlineJobPresetFactory::GetMenuCategories() const
{
	return EAssetTypeCategories::Misc;
}
