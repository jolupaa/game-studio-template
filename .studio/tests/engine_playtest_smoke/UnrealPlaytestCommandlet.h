#pragma once

#include "Commandlets/Commandlet.h"
#include "PlaytestCommandlet.generated.h"

UCLASS()
class UPlaytestCommandlet : public UCommandlet
{
    GENERATED_BODY()

public:
    UPlaytestCommandlet();
    virtual int32 Main(const FString& Params) override;
};
